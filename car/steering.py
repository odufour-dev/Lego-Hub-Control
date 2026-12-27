"""Direction : cherche les deux butées, puis se place par rapport au centre."""

import asyncio

from car.model import STEERING
from lego_hub import connection
from lego_hub.protocol import ERROR, go_to, position, request_value, set_power, watch_position

POWER = 25  # puissance de recherche des butées, en %
STALL, MAX_TIME = 0.25, 2.0  # secondes
MIN_RANGE = 20  # en degrés : en dessous, la mesure n'est pas crédible


class Steering:
    """Direction du modèle ; center et half (demi-course) après calibrate()."""

    def __init__(self):
        self.client = None  # à renseigner une fois connecté
        self.position: int | None = None
        self.center = self.half = 0

    async def send(self, data: bytes) -> None:
        await connection.send(self.client, data)

    def on_notify(self, _, data: bytearray) -> None:
        measure = position(data)
        if measure and measure[0] == STEERING:
            self.position = measure[1]
        elif data[2] == ERROR:
            print("  Erreur du hub :", data.hex(" "))

    async def find_stop(self, power: int) -> int | None:
        """Avance jusqu'au blocage ; None si aucune butée avant MAX_TIME."""
        clock = asyncio.get_running_loop().time
        start = moved = clock()
        last = self.position
        try:
            await self.send(set_power(STEERING, power))
            while clock() - start < MAX_TIME:
                await asyncio.sleep(0.02)
                if self.position != last:
                    last, moved = self.position, clock()
                elif clock() - moved > STALL:
                    return self.position
            return None
        finally:
            await self.release()

    async def calibrate(self) -> bool:
        await asyncio.sleep(1)
        await self.send(watch_position(STEERING))
        await self.send(request_value(STEERING))
        await asyncio.sleep(0.5)
        if self.position is None:
            print("Le hub ne donne pas la position de la direction.")
            return False

        stops = []
        for power in (POWER, -POWER):
            stop = await self.find_stop(power)
            if stop is None:
                print(f"Pas de butée trouvée à {power} %, arrêt.")
                return False
            stops.append(stop)
            await asyncio.sleep(0.5)
        high, low = stops
        if high - low < MIN_RANGE:
            print(f"Course de {high - low} deg, trop faible : arrêt.")
            return False
        self.center, self.half = (high + low) // 2, (high - low) // 2
        print(f"Direction : butées {low} et {high} deg, centre {self.center} deg")
        return True

    async def turn(self, ratio: float) -> None:
        """Braque de -1 (butée basse) à +1 (butée haute), 0 = tout droit."""
        await self.send(go_to(STEERING, self.center + round(ratio * self.half)))

    async def release(self) -> None:
        await self.send(set_power(STEERING, 0))
