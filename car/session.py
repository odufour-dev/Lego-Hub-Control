"""Conduite de la voiture depuis sa page, en plus du tableau de bord."""

import asyncio
from dataclasses import asdict

from bleak import BleakClient

from car.lighting import Lighting
from car.profiles import LIGHTS, SPEED_STEP, Garage
from car.steering import POWER as STEERING_POWER
from car.steering import Steering
from dashboard.session import CONNECTED, ORDER_LIFETIME, Session
from lego_hub.connection import send
from lego_hub.protocol import set_power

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

    def __init__(self, on_change, garage: Garage | None = None):
        super().__init__(on_change)
        self.garage = garage or Garage()
        # réponse à la dernière demande sur les profils : son numéro, et l'erreur
        self.reply: dict = {"id": None, "error": None}
        self.driving = False  # vrai si la page de la voiture a la main
        self.lighting = Lighting()
        self._lit: dict[int, int] | None = None  # éclairage demandé par la voiture
        self._stopping = False  # moteurs à arrêter : changement de page ou de profil
        self._held: set[int] = set()  # moteurs tenus à une position, sans puissance fixe
        self._reset()

    def _reset(self) -> None:
        # le zéro de la direction peut changer quand le hub s'éteint : recalibrer
        # à chaque liaison
        self._lit = None
        self.lighting.halt()
        self._held = set()
        self.steering = Steering(self.garage.active)
        self.calibration = NEEDED
        self.steer: float | None = 0  # dernier braquage transmis, None si inconnu
        self._wanted = (0, 0, 0.0)  # puissance, braquage, échéance
        self._nudge_wanted = (0, 0.0)  # puissance, échéance

    def snapshot(self) -> dict:
        profile = self.garage.active
        rear = [self.lights.get(led, 0) for led in profile.lights_rear]
        return super().snapshot() | {
            "car": {
                "present": self._present(),
                "calibration": self.calibration,
                "power": self._forward_power(),
                "lighting": self.lighting.settings,
                "rear_now": max(rear, default=0),
                "speed_step": SPEED_STEP,
                "lights": LIGHTS,
                "active": profile.name,
                "profiles": [asdict(item) for item in self.garage.profiles.values()],
                "reply": self.reply,
            },
        }

    def _forward_power(self) -> int:
        """Puissance envoyée par la page voiture, positive en marche avant."""
        profile = self.garage.active
        port = profile.propulsion[0]
        return self.powers.get(port, 0) * profile.propulsion_power(1)[port] if self.driving else 0

    def _present(self) -> bool:
        """Vrai si le hub a bien les moteurs de la voiture."""
        return all(map(self._is_motor, (*self.garage.active.propulsion, self.garage.active.steering)))

    def handle(self, order: dict) -> None:
        action = order.get("action")
        if action == "control":
            self._take_control(order.get("page"))
        elif not self.driving:
            if self.calibration not in BUSY or action in ("led", "lights"):
                super().handle(order)
        elif action == "lighting":
            if self.lighting.change(order.get("settings")):
                self._ordered.set()
                self._on_change()
        elif action == "calibrate":
            self.order_calibration(RUNNING)
        elif action == "manual":
            self.order_calibration(PREPARING)
        elif action == "nudge":
            self.order_nudge(order.get("steer"))
        elif action == "center":
            self.order_center()
        elif action in ("select_profile", "save_profile", "delete_profile"):
            self._change_profiles(action, order)
        elif action == "drive":
            self.order_drive(order.get("direction"), order.get("steer"), order.get("speed"))

    def _take_control(self, page: object) -> None:
        """Donne la main à une page ; si elle change, les moteurs s'arrêtent d'abord."""
        if page not in ("/", PAGE) or self.driving == (page == PAGE):
            return
        self.driving = page == PAGE
        if self.driving:
            self._lit = None  # le tableau de bord a pu changer les LED : tout renvoyer
        else:
            self.lighting.halt()
        self._stop_all()

    def _stop_all(self) -> None:
        """Annule tous les ordres, et arrête ce qui bouge encore."""
        self._orders.clear()
        self._wanted = (0, 0, 0.0)
        self._nudge_wanted = (0, 0.0)
        # le tableau de bord a pu tourner les roues : le prochain ordre les replacera
        self.steer = None
        self._stopping = True
        self._ordered.set()

    def _change_profiles(self, action: str, order: dict) -> None:
        """Choisit, enregistre ou supprime un profil. La voiture s'arrête d'abord."""
        before, error = self.garage.active, None
        name = order.get("name")
        try:
            if self.calibration in BUSY:
                raise ValueError("Attends la fin de la calibration.")
            if action == "select_profile":
                self.garage.select(name)
            elif action == "save_profile":
                self.garage.save(name, order.get("profile"))
            else:
                self.garage.delete(name)
        except ValueError as problem:
            error = str(problem)
        self.reply = {"id": order.get("id"), "error": error}
        after = self.garage.active
        if after != before:
            self._stop_all()
            edited = action == "save_profile" and name == before.name
            same_steering = (after.steering, after.steer_half) == (before.steering, before.steer_half)
            if not (edited and same_steering):  # autre voiture, ou autre direction
                self.calibration = NEEDED
                self.steering = Steering(after)
        self._on_change()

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
            self._nudge_wanted = (steer * self.garage.active.right_sign * STEERING_POWER, deadline)
            self._ordered.set()

    def order_center(self) -> None:
        """Les roues sont droites : en faire le centre de la direction."""
        if self.calibration == MANUAL:
            self.calibration = CENTERED
            self._nudge_wanted = (0, 0.0)
            self._ordered.set()

    def order_drive(self, direction: object, steer: object, speed: object) -> None:
        """Avance (1), recule (-1) ou s'arrête (0), en braquant à droite (1) ou à gauche (-1).

        Le braquage peut être partiel, comme 0.5 pour la moitié de l'amplitude. La propulsion s'arrête si l'ordre n'est pas renouvelé dans ORDER_LIFETIME.
        """
        if type(direction) is not int or type(speed) is not int or type(steer) not in (int, float):
            return
        profile = self.garage.active
        # `not <=` écarte aussi NaN
        if abs(direction) > 1 or not abs(steer) <= 1 or not profile.speed_min <= speed <= profile.speed_max:
            return
        if self.status == CONNECTED and self.calibration == READY:
            deadline = asyncio.get_running_loop().time() + ORDER_LIFETIME
            self._wanted = (direction * speed, steer, deadline)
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
        profile = self.garage.active
        if self._stopping:
            self._stopping = False
            for port in list(self.powers):
                await self._set_power(client, port, 0)
            while self._held:  # peut être en train de braquer
                await send(client, set_power(self._held.pop(), 0))
        if self.calibration in BUSY:  # à finir même si la page a changé
            for port in (*profile.propulsion, profile.steering):
                await self._set_power(client, port, 0)
            await self._calibrate(client)
            self._on_change()
        elif not self.driving:
            await super()._apply_motors(client)
        elif self.calibration == MANUAL:
            power, deadline = self._nudge_wanted
            await self._set_power(client, profile.steering, power if now < deadline else 0)
        elif self.calibration == READY:
            power, steer, deadline = self._wanted
            power = power if now < deadline else 0
            for port, value in profile.propulsion_power(power).items():
                await self._set_power(client, port, value)
            if deadline and steer != self.steer:
                self.steer = steer
                await self._turn(steer * profile.steer_limit / 100 * profile.right_sign)

    async def _apply_lights(self, client: BleakClient) -> None:
        # après un passage au tableau de bord, seulement éteindre un signal d'arrêt
        if self.driving or self._lit is not None:
            now = asyncio.get_running_loop().time()
            wanted = self.lighting.wanted(self.garage.active, self._forward_power(), now)
            if wanted != self._lit:
                before, self._lit = self._lit or {}, wanted
                self._lights_order |= {
                    led: value for led, value in wanted.items() if before.get(led) != value
                }
        await super()._apply_lights(client)

    async def _calibrate(self, client: BleakClient) -> None:
        """Exécute l'étape de calibration en cours."""
        self.steering.client = client
        self.powers.setdefault(self.steering.port, 0)  # à relâcher en fin de liaison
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
        await self._turn(0)
        self.calibration = READY

    async def _turn(self, ratio: float) -> None:
        self._held.add(self.steering.port)
        await self.steering.turn(ratio)
