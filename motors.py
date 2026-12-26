"""Essai des moteurs un par un : brève impulsion à faible puissance."""

import asyncio
import sys

from hub import LWP3_CHAR, PORT_OUTPUT, connect, message

MOTORS = (0x32, 0x33, 0x34)
POWER, DURATION, PAUSE = 25, 0.5, 2
INPUT_FORMAT, PORT_VALUE, ERROR = 0x41, 0x45, 0x05
MODE_POWER, MODE_POS = 0, 2


def set_power(port: int, power: int) -> bytes:
    return message(PORT_OUTPUT, port, 0x11, 0x51, MODE_POWER, power & 0xFF)


async def main() -> int:
    positions: dict[int, int] = {}

    def on_notify(_, data: bytearray) -> None:
        if data[2] == PORT_VALUE:
            positions[data[3]] = int.from_bytes(data[4:8], "little", signed=True)
        elif data[2] == ERROR:
            print("  Erreur du hub :", data.hex(" "))

    async with connect() as client:
        if client is None:
            return 1
        await client.start_notify(LWP3_CHAR, on_notify)

        async def send(data: bytes) -> None:
            await client.write_gatt_char(LWP3_CHAR, data, response=False)

        await asyncio.sleep(1)
        for port in MOTORS:  # position notifiée à chaque degré
            await send(message(INPUT_FORMAT, port, MODE_POS, 1, 0, 0, 0, 1))
        await asyncio.sleep(1)

        try:
            for port in MOTORS:
                before = dict(positions)
                print(f"Port 0x{port:02x} : {POWER} % pendant {DURATION} s")
                try:
                    await send(set_power(port, POWER))
                    await asyncio.sleep(DURATION)
                finally:
                    await send(set_power(port, 0))
                await asyncio.sleep(PAUSE)
                for p in MOTORS:
                    print(f"  0x{p:02x} : {before.get(p)} -> {positions.get(p)} deg")
        finally:
            for port in MOTORS:
                await send(set_power(port, 0))
            await asyncio.sleep(0.5)
    print("Moteurs arrêtés, déconnecté.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
