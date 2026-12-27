"""Conduite de la voiture depuis sa page, en plus du tableau de bord."""

import asyncio

from bleak import BleakClient

from car.model import (
    FORWARD_SIGN,
    PROPULSION,
    RIGHT_SIGN,
    SPEED,
    SPEED_MAX,
    SPEED_MIN,
    SPEED_STEP,
    STEER_LIMIT,
    STEERING,
)
from car.steering import POWER as STEERING_POWER
from car.steering import Steering
from dashboard.session import CONNECTED, ORDER_LIFETIME, Session

PAGE = "/voiture"  # adresse de la page

# États de la direction : la conduite n'est possible qu'une fois « ready »
NEEDED, RUNNING, READY, FAILED = "needed", "running", "ready", "failed"
# Calibration à la main : lecture de la position, réglage, puis validation
PREPARING, MANUAL, CENTERED = "preparing", "manual", "centered"
BUSY = {RUNNING, PREPARING, CENTERED}  # le programme agit seul, pour un court moment


class CarSession(Session):
    """Ajoute la conduite de la voiture à la commande moteur par moteur.

    Une seule page à la fois commande les moteurs : la dernière utilisée.
    """

    def __init__(self, on_change):
        super().__init__(on_change)
        self.driving = False  # vrai si la page de la voiture a la main
        self._stopping = False  # moteurs à arrêter, après un changement de page
        self._reset()

    def _reset(self) -> None:
        # le zéro de la direction peut changer quand le hub s'éteint : recalibrer
        # à chaque liaison
        self.steering = Steering()
        self.calibration = NEEDED
        self.steer: int | None = 0  # dernier braquage transmis, None si inconnu
        self._wanted = (0, 0, 0.0)  # puissance, braquage, échéance
        self._nudge_wanted = (0, 0.0)  # puissance, échéance

    def snapshot(self) -> dict:
        power = self.powers.get(PROPULSION[0], 0) if self.driving else 0
        return super().snapshot() | {
            "car": {
                "present": self._present(),
                "calibration": self.calibration,
                "power": power * FORWARD_SIGN,
                "speed": {
                    "start": SPEED, "min": SPEED_MIN, "max": SPEED_MAX, "step": SPEED_STEP
                },  # fmt: skip
            },
        }

    def _present(self) -> bool:
        """Vrai si le hub a bien les moteurs de la voiture."""
        return all(map(self._is_motor, (*PROPULSION, STEERING)))

    def handle(self, order: dict) -> None:
        action = order.get("action")
        if action == "control":
            self._take_control(order.get("page"))
        elif action in ("led", "lights"):
            super().handle(order)
        elif not self.driving:
            if self.calibration not in BUSY:
                super().handle(order)
        elif action == "calibrate":
            self.order_calibration(RUNNING)
        elif action == "manual":
            self.order_calibration(PREPARING)
        elif action == "nudge":
            self.order_nudge(order.get("steer"))
        elif action == "center":
            self.order_center()
        elif action == "drive":
            self.order_drive(order.get("direction"), order.get("steer"), order.get("speed"))

    def _take_control(self, page: object) -> None:
        """Donne la main à une page ; si elle change, les moteurs s'arrêtent d'abord."""
        if page not in ("/", PAGE) or self.driving == (page == PAGE):
            return
        self.driving = page == PAGE
        self._orders.clear()
        self._wanted = (0, 0, 0.0)
        self._nudge_wanted = (0, 0.0)
        # le tableau de bord a pu tourner les roues : le prochain ordre les replacera
        self.steer = None
        self._stopping = True
        self._ordered.set()

    def order_calibration(self, state: str) -> None:
        """Commence une calibration, automatique (RUNNING) ou à la main (PREPARING)."""
        if self.status == CONNECTED and self._present() and self.calibration not in BUSY:
            self.calibration = state  # bloque la conduite tout de suite
            self._wanted = (0, 0, 0.0)
            self._nudge_wanted = (0, 0.0)
            self._ordered.set()
            self._on_change()

    def order_nudge(self, steer: object) -> None:
        """Tourne la direction à droite (1) ou à gauche (-1), pour un court délai."""
        if type(steer) is int and abs(steer) <= 1 and self.calibration == MANUAL:
            deadline = asyncio.get_running_loop().time() + ORDER_LIFETIME
            self._nudge_wanted = (steer * RIGHT_SIGN * STEERING_POWER, deadline)
            self._ordered.set()

    def order_center(self) -> None:
        """Les roues sont droites : en faire le centre de la direction."""
        if self.calibration == MANUAL:
            self.calibration = CENTERED
            self._nudge_wanted = (0, 0.0)
            self._ordered.set()

    def order_drive(self, direction: object, steer: object, speed: object) -> None:
        """Avance (1), recule (-1) ou s'arrête (0), en braquant à droite (1) ou à gauche (-1).

        La propulsion s'arrête si l'ordre n'est pas renouvelé dans ORDER_LIFETIME.
        """
        if any(type(value) is not int for value in (direction, steer, speed)):
            return
        if abs(direction) > 1 or abs(steer) > 1 or not SPEED_MIN <= speed <= SPEED_MAX:
            return
        if self.status == CONNECTED and self.calibration == READY:
            deadline = asyncio.get_running_loop().time() + ORDER_LIFETIME
            self._wanted = (direction * speed * FORWARD_SIGN, steer, deadline)
            self._ordered.set()

    def _set(self, status: str) -> None:
        if status != CONNECTED:
            self._reset()
        super()._set(status)

    def _on_notify(self, sender, data: bytearray) -> None:
        self.steering.on_notify(sender, data)
        super()._on_notify(sender, data)

    async def _apply_motors(self, client: BleakClient) -> None:
        now = asyncio.get_running_loop().time()
        if self._stopping:
            self._stopping = False
            for port in list(self.powers):
                await self._set_power(client, port, 0)
            if self.steering.client and not self.driving:
                await self.steering.release()  # peut être en train de braquer
        if self.calibration in BUSY:  # à finir même si la page a changé
            for port in PROPULSION:
                await self._set_power(client, port, 0)
            await self._set_power(client, STEERING, 0)
            await self._calibrate(client)
            self._on_change()
        elif not self.driving:
            await super()._apply_motors(client)
        elif self.calibration == MANUAL:
            power, deadline = self._nudge_wanted
            await self._set_power(client, STEERING, power if now < deadline else 0)
        elif self.calibration == READY:
            power, steer, deadline = self._wanted
            for port in PROPULSION:  # liés mécaniquement : toujours la même consigne
                await self._set_power(client, port, power if now < deadline else 0)
            if deadline and steer != self.steer:
                self.steer = steer
                self.powers.setdefault(STEERING, 0)  # à relâcher en fin de liaison
                await self.steering.turn(steer * STEER_LIMIT * RIGHT_SIGN)

    async def _calibrate(self, client: BleakClient) -> None:
        """Exécute l'étape de calibration en cours."""
        self.steering.client = client
        self.powers.setdefault(STEERING, 0)  # à relâcher en fin de liaison
        self.steer = 0
        if self.calibration == PREPARING:
            await self.steering.release()  # pour pouvoir aussi tourner les roues à la main
            self.calibration = MANUAL if await self.steering.prepare() else FAILED
            return
        if self.calibration == CENTERED:
            await asyncio.sleep(0.3)  # laisse la direction s'immobiliser
            self.steering.set_center()
        elif not await self.steering.calibrate():
            self.calibration = FAILED
            return
        await self.steering.turn(0)
        self.calibration = READY
