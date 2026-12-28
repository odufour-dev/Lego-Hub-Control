"""Perte de liaison : fait tourner les roues jusqu'à la coupure, pour observer leur arrêt.

Le PC ne voit plus rien une fois la liaison perdue, et le hub ne garde pas la
position de ses moteurs jusqu'à la reconnexion : l'arrêt se constate à l'œil.
Le README explique comment couper la radio du PC.
"""

import asyncio
import sys
from contextlib import suppress

from bleak.exc import BleakError

from car.profiles import Garage
from lego_hub.commands import request_value, set_power
from lego_hub.connection import connect, send

POWER = 25
PERIOD = 0.1  # secondes entre deux lectures, comme le tableau de bord
MAX_TIME = 180  # secondes, le temps de s'éloigner à pied si besoin


async def main() -> int:
    clock = asyncio.get_running_loop().time
    powers = Garage().active.propulsion_power(POWER)
    lost = False
    try:
        async with connect(lambda *_: None) as client:
            if client is None:
                return 1
            await asyncio.sleep(1)
            try:
                for motor, power in powers.items():
                    await send(client, set_power(motor, power))
                print("Les roues tournent. Coupe maintenant la liaison, et regarde-les.")
                end = clock() + MAX_TIME
                while client.is_connected and clock() < end:
                    await send(client, request_value(min(powers)))
                    await asyncio.sleep(PERIOD)
                lost = not client.is_connected
            except BleakError as error:
                lost = True
                print(f"Envoi impossible : {error!r}")
            finally:
                if client.is_connected:
                    for motor in powers:
                        with suppress(BleakError):  # tenter d'arrêter aussi l'autre
                            await send(client, set_power(motor, 0))
                    await asyncio.sleep(0.5)
    except BleakError as error:  # Bluetooth du PC coupé : la fermeture peut échouer
        if not lost:
            raise
        print(f"Fermeture de la liaison : {error!r}")
    print("Liaison perdue." if lost else "La liaison a tenu : roues arrêtées par l'outil.")
    return 0 if lost else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
