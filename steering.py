"""Calibre la direction : cherche les deux butées, puis vise le centre."""

import asyncio
import sys

from hub import LWP3_CHAR, PORT_OUTPUT, connect, message
from motors import ERROR, INPUT_FORMAT, MODE_POS, PORT_VALUE, set_power

STEERING = 0x34
POWER = 25  # puissance de recherche des butées, en %
STALL, MAX_TIME = 0.25, 2.0  # secondes
MIN_RANGE = 20  # en degrés : en dessous, la mesure n'est pas crédible


def go_to(port: int, angle: int, speed: int = 30, max_power: int = 40) -> bytes:
    # 0x0D : aller à une position absolue ; 127 : freiner à l'arrivée
    target = angle.to_bytes(4, "little", signed=True)
    return message(PORT_OUTPUT, port, 0x11, 0x0D, *target, speed, max_power, 127, 0)


class Steering:
    """Direction du modèle ; center et half (demi-course) après calibrate()."""

    def __init__(self, client):
        self.client = client
        self.position: int | None = None
        self.center = self.half = 0

    async def send(self, data: bytes) -> None:
        await self.client.write_gatt_char(LWP3_CHAR, data, response=False)

    def on_notify(self, _, data: bytearray) -> None:
        if data[2] == PORT_VALUE and data[3] == STEERING:
            self.position = int.from_bytes(data[4:8], "little", signed=True)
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
        await self.client.start_notify(LWP3_CHAR, self.on_notify)
        await asyncio.sleep(1)
        # position notifiée à chaque degré
        await self.send(message(INPUT_FORMAT, STEERING, MODE_POS, 1, 0, 0, 0, 1))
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


async def main() -> int:
    async with connect() as client:
        if client is None:
            return 1
        steering = Steering(client)
        try:
            if not await steering.calibrate():
                return 1
            for ratio in (0, 0.5, -0.5, 0):
                await steering.turn(ratio)
                await asyncio.sleep(1.2)
                target = steering.center + round(ratio * steering.half)
                print(f"{ratio:+.1f} : visé {target}, atteint {steering.position} deg")
        finally:
            if client.is_connected:
                await steering.release()
                await asyncio.sleep(0.5)
    print("Direction relâchée, déconnecté.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
