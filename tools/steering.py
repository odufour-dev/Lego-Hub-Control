"""Essai de la direction : calibration, puis quelques positions."""

import asyncio
import sys

from car.profiles import Garage
from car.steering import Steering
from lego_hub.connection import connect


async def main() -> int:
    steering = Steering(Garage().active)
    async with connect(steering.on_notify) as client:
        if client is None:
            return 1
        steering.client = client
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
