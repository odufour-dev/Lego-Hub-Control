"""Conduite de la voiture depuis sa page web."""

import asyncio
from contextlib import suppress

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
from dashboard.session import CONNECTED, ORDER_CHECK, ORDER_LIFETIME, Session
from lego_hub.connection import send
from lego_hub.protocol import set_power

# États de la direction : la conduite n'est possible qu'une fois « ready »
NEEDED, RUNNING, READY, FAILED = "needed", "running", "ready", "failed"
# Calibration à la main : lecture de la position, réglage, puis validation
PREPARING, MANUAL, CENTERED = "preparing", "manual", "centered"
BUSY = {RUNNING, PREPARING, CENTERED}  # le programme agit seul, pour un court moment


class CarSession(Session):
    """Remplace la commande moteur par moteur par celle de la voiture entière."""

    def __init__(self, on_change):
        super().__init__(on_change)
        self._reset()

    def _reset(self) -> None:
        # le zéro de la direction peut changer quand le hub s'éteint : recalibrer
        # à chaque liaison
        self.steering = Steering()
        self.calibration = NEEDED
        self.power = self.steer = 0  # derniers ordres transmis
        self.nudge = 0  # puissance envoyée à la direction, réglage à la main
        self._wanted = (0, 0, 0.0)  # puissance, braquage, échéance
        self._nudge_wanted = (0, 0.0)  # puissance, échéance

    def snapshot(self) -> dict:
        state = super().snapshot()
        return {
            "status": state["status"],
            "telemetry": state["telemetry"],
            "car": {
                "present": self._present(),
                "calibration": self.calibration,
                "power": self.power * FORWARD_SIGN,
                "steer": self.steer,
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
        if action == "calibrate":
            self.order_calibration(RUNNING)
        elif action == "manual":
            self.order_calibration(PREPARING)
        elif action == "nudge":
            self.order_nudge(order.get("steer"))
        elif action == "center":
            self.order_center()
        elif action == "drive":
            self.order_drive(order.get("direction"), order.get("steer"), order.get("speed"))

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

    async def _obey(self, client: BleakClient) -> None:
        clock = asyncio.get_running_loop().time
        steering = self.steering
        steering.client = client
        try:
            while client.is_connected:
                self._ordered.clear()
                power, steer, deadline = self._wanted
                await self._propel(client, power if clock() < deadline else 0)
                nudge, nudge_deadline = self._nudge_wanted
                await self._nudge(client, nudge if clock() < nudge_deadline else 0)
                if self.calibration in BUSY:
                    await self._calibrate()
                    self._on_change()
                elif steer != self.steer:
                    self.steer = steer
                    await steering.turn(steer * STEER_LIMIT * RIGHT_SIGN)
                    self._on_change()
                with suppress(TimeoutError):
                    async with asyncio.timeout(ORDER_CHECK):
                        await self._ordered.wait()
        finally:
            for port in (*PROPULSION, STEERING):
                if client.is_connected and self._is_motor(port):
                    with suppress(Exception):  # tenter d'arrêter aussi les autres
                        await send(client, set_power(port, 0))

    async def _calibrate(self) -> None:
        """Exécute l'étape de calibration en cours."""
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

    async def _nudge(self, client: BleakClient, power: int) -> None:
        if power != self.nudge:
            self.nudge = power
            await send(client, set_power(STEERING, power))

    async def _propel(self, client: BleakClient, power: int) -> None:
        """Même consigne aux moteurs de propulsion, liés mécaniquement."""
        if power != self.power:
            self.power = power
            for port in PROPULSION:
                await send(client, set_power(port, power))
            self._on_change()
