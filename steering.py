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


async def main() -> int:
    position: int | None = None

    def on_notify(_, data: bytearray) -> None:
        nonlocal position
        if data[2] == PORT_VALUE and data[3] == STEERING:
            position = int.from_bytes(data[4:8], "little", signed=True)
        elif data[2] == ERROR:
            print("  Erreur du hub :", data.hex(" "))

    async with connect() as client:
        if client is None:
            return 1
        await client.start_notify(LWP3_CHAR, on_notify)

        async def send(data: bytes) -> None:
            await client.write_gatt_char(LWP3_CHAR, data, response=False)

        async def find_stop(power: int) -> int | None:
            """Avance jusqu'au blocage ; None si aucune butée avant MAX_TIME."""
            clock = asyncio.get_running_loop().time
            start = moved = clock()
            last = position
            try:
                await send(set_power(STEERING, power))
                while clock() - start < MAX_TIME:
                    await asyncio.sleep(0.02)
                    if position != last:
                        last, moved = position, clock()
                    elif clock() - moved > STALL:
                        return position
                return None
            finally:
                await send(set_power(STEERING, 0))

        await asyncio.sleep(1)
        await send(message(INPUT_FORMAT, STEERING, MODE_POS, 1, 0, 0, 0, 1))
        await asyncio.sleep(0.5)
        if position is None:
            print("Le hub ne donne pas la position de la direction.")
            return 1
        print(f"Départ : {position} deg")

        try:
            stops = []
            for power in (POWER, -POWER):
                stop = await find_stop(power)
                if stop is None:
                    print(f"Pas de butée trouvée à {power} %, arrêt.")
                    return 1
                print(f"Butée à {power:+d} % : {stop} deg")
                stops.append(stop)
                await asyncio.sleep(0.5)

            high, low = stops
            if high - low < MIN_RANGE:
                print(f"Course de {high - low} deg, trop faible : arrêt.")
                return 1
            center, quarter = (high + low) // 2, (high - low) // 4
            print(f"Course : {high - low} deg, centre : {center} deg")

            for name, target in (
                ("centre", center),
                ("moitié +", center + quarter),
                ("moitié -", center - quarter),
                ("centre", center),
            ):
                await send(go_to(STEERING, target))
                await asyncio.sleep(1.2)
                print(f"{name:8} : visé {target}, atteint {position} deg")
        finally:
            await send(set_power(STEERING, 0))
            await asyncio.sleep(0.5)
    print("Direction relâchée, déconnecté.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
