"""Roues directrices : étapes de la calibration, puis braquage demandé.

Les mouvements eux-mêmes (recherche des butées, position) sont dans steering.py.
"""

import asyncio

from car.profiles import Garage
from car.steering import POWER, Steering
from dashboard.app import clock, deadline
from lego_hub.commands import set_power
from lego_hub.hub import Hub

# États de la direction : la conduite n'est possible qu'une fois « ready »
NEEDED, RUNNING, READY, FAILED = "needed", "running", "ready", "failed"
# Calibration à la main : lecture de la position, réglage, puis validation
PREPARING, MANUAL, CENTERED = "preparing", "manual", "centered"
BUSY = {RUNNING, PREPARING, CENTERED}  # le programme agit seul, pour un court moment


class Wheels:
    def __init__(self, hub: Hub, garage: Garage):
        self._hub = hub
        self._garage = garage
        self._held: set[int] = set()  # moteurs tenus à une position, sans puissance fixe
        self.recalibrate()

    @property
    def busy(self) -> bool:
        return self.state in BUSY

    def recalibrate(self) -> None:
        """Le centre n'est plus connu : nouvelle liaison, ou autre direction."""
        self.steering = Steering(self._garage.active)
        self.state = NEEDED
        self.forget_orders()

    def reset(self) -> None:
        # le zéro de la direction peut changer quand le hub s'éteint : recalibrer
        # à chaque liaison
        self._held.clear()
        self.recalibrate()

    def forget_orders(self) -> None:
        """Le prochain ordre replacera les roues : elles ont pu être tournées entre-temps."""
        self._steer: float | None = None  # dernier braquage transmis, None si inconnu
        self._forget_nudge()

    def _forget_nudge(self) -> None:
        self._nudge = (0, 0.0)  # puissance, échéance

    def start(self, state: str) -> None:
        """Commence une calibration, automatique (RUNNING) ou à la main (PREPARING)."""
        self.state = state  # bloque la conduite tout de suite
        self._forget_nudge()

    def order_nudge(self, steer: object) -> None:
        """Tourne la direction à droite (1) ou à gauche (-1), pour un court délai."""
        if type(steer) is int and abs(steer) <= 1 and self.state == MANUAL:
            self._nudge = (steer * self._garage.active.right_sign * POWER, deadline())
            self._hub.wake()

    def order_center(self) -> None:
        """Les roues sont droites : en faire le centre de la direction."""
        if self.state == MANUAL:
            self.state = CENTERED
            self._forget_nudge()
            self._hub.wake()

    async def calibrate(self) -> None:
        """Exécute l'étape de calibration en cours, jusqu'au bout."""
        self.steering.client = self._hub.client
        # steering.py envoie ses ordres lui-même : signaler son moteur au hub, pour
        # qu'il soit relâché en fin de liaison
        self._hub.powers.setdefault(self.steering.port, 0)
        self._steer = 0
        if self.state == PREPARING:
            await self.steering.release()  # pour pouvoir aussi tourner les roues à la main
            self.state = MANUAL if await self.steering.prepare() else FAILED
            return
        if self.state == CENTERED:
            await asyncio.sleep(0.3)  # laisse la direction s'immobiliser
            self.steering.set_center()
        elif not await self.steering.calibrate():
            self.state = FAILED
            return
        await self._turn(0)
        self.state = READY

    async def apply_nudge(self) -> None:
        power, end = self._nudge
        await self._hub.set_power(self._garage.active.steering, power if clock() < end else 0)

    async def steer(self, steer: float) -> None:
        """Braque de -1 (à gauche) à 1 (à droite), si ce n'est pas déjà fait."""
        if steer != self._steer:
            self._steer = steer
            profile = self._garage.active
            await self._turn(steer * profile.steer_limit / 100 * profile.right_sign)

    async def _turn(self, ratio: float) -> None:
        self._held.add(self.steering.port)
        await self.steering.turn(ratio)

    async def release(self) -> None:
        """Relâche la direction, qui peut être en train de braquer."""
        while self._held:
            await self._hub.send(set_power(self._held.pop(), 0))
