"""Essai des moteurs un par un : brève impulsion à faible puissance."""

import asyncio
import sys

from lego_hub.commands import request_value, set_power, watch_position
from lego_hub.connection import connect, send
from lego_hub.messages import position
from lego_hub.protocol import ERROR

MOTORS = (0x32, 0x33, 0x34)
POWER, DURATION, PAUSE = 25, 0.5, 2


async def main() -> int:
    positions: dict[int, int] = {}

    def on_notify(_, data: bytearray) -> None:
        if measure := position(data):
            port, degrees = measure
            positions[port] = degrees
        elif data[2] == ERROR:
            print("  Erreur du hub :", data.hex(" "))

    async with connect(on_notify) as client:
        if client is None:
            return 1

        await asyncio.sleep(1)
        for port in MOTORS:
            await send(client, watch_position(port))
            await send(client, request_value(port))
        await asyncio.sleep(1)

        try:
            for port in MOTORS:
                before = dict(positions)
                print(f"Port 0x{port:02x} : {POWER} % pendant {DURATION} s")
                try:
                    await send(client, set_power(port, POWER))
                    await asyncio.sleep(DURATION)
                finally:
                    await send(client, set_power(port, 0))
                await asyncio.sleep(PAUSE)
                for p in MOTORS:
                    print(f"  0x{p:02x} : {before.get(p)} -> {positions.get(p)} deg")
        finally:
            for port in MOTORS:
                await send(client, set_power(port, 0))
            await asyncio.sleep(0.5)
    print("Moteurs arrêtés, déconnecté.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
