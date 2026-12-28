"""Sortie de portée : combien de temps les roues tournent-elles sans liaison ?

Une fois la liaison perdue, le PC ne voit plus rien, mais le hub garde la position
de ses moteurs. La relire après reconnexion donne l'angle parcouru entre-temps.
"""

import asyncio
import sys

from bleak.exc import BleakError

from car.profiles import Garage
from lego_hub.connection import connect, send
from lego_hub.protocol import MODE_POS, position, request_value, select_mode, set_power

POWER = 25
PERIOD = 0.1  # secondes entre deux lectures : c'est aussi la précision de la mesure
SPIN_UP = 1.0  # secondes laissées aux moteurs pour atteindre leur vitesse
MAX_TIME = 180  # secondes, le temps de s'éloigner à pied
RETURNS = 4  # recherches du hub, de 30 s chacune, pour le retour

Samples = list[tuple[float, int]]  # (instant, degrés)


async def run_away(samples: Samples, powers: dict[int, int]) -> bool:
    """Fait tourner les roues jusqu'à la perte de la liaison ; faux si elle a tenu."""
    clock = asyncio.get_running_loop().time
    port = min(powers)

    def on_notify(_, data: bytearray) -> None:
        if (measure := position(data)) and measure[0] == port:
            samples.append((clock(), measure[1]))

    async with connect(on_notify) as client:
        if client is None:
            return False
        await asyncio.sleep(1)
        try:
            await send(client, select_mode(port, MODE_POS))
            for motor, power in powers.items():
                await send(client, set_power(motor, power))
            print("Les roues tournent. Éloigne-toi avec la voiture jusqu'à ce qu'elles s'arrêtent.")
            await asyncio.sleep(SPIN_UP)
            samples.clear()
            end = clock() + MAX_TIME
            while client.is_connected and clock() < end:
                await send(client, request_value(port))
                await asyncio.sleep(PERIOD)
        except BleakError as error:
            if client.is_connected:
                raise
            print(f"Envoi interrompu : {error!r}")
        finally:
            lost = not client.is_connected
            if not lost:
                for motor in powers:
                    await send(client, set_power(motor, 0))
                await asyncio.sleep(0.5)
        if lost and samples:
            print(f"Liaison perdue, constaté {clock() - samples[-1][0]:.1f} s après la dernière position reçue.")
        return lost


async def come_back(powers: dict[int, int]) -> list[int]:
    """Deux positions lues à une seconde d'écart après reconnexion ; vide si échec."""
    port = min(powers)
    found: list[int] = []

    def on_notify(_, data: bytearray) -> None:
        if (measure := position(data)) and measure[0] == port:
            found.append(measure[1])

    print("Reviens près du PC, sans éteindre le hub.")
    for _ in range(RETURNS):
        async with connect(on_notify) as client:
            if client is None:
                continue
            try:
                await send(client, select_mode(port, MODE_POS))
                for _ in range(2):
                    await send(client, request_value(port))
                    await asyncio.sleep(1)
            finally:
                if client.is_connected:
                    for motor in powers:
                        await send(client, set_power(motor, 0))
                    await asyncio.sleep(0.5)
            break
    return found


def report(samples: Samples, found: list[int]) -> bool:
    """Affiche le délai d'arrêt ; faux si la mesure n'est pas exploitable."""
    if len(samples) < 2 or len(found) < 2:
        print("Pas assez de positions reçues pour conclure.")
        return False
    (start, first), (end, last) = samples[0], samples[-1]
    if last == first:
        print("Les roues n'ont pas tourné : pas de mesure.")
        return False
    speed = (last - first) / (end - start)
    print(f"Dernière position reçue : {last} deg, à {speed:.0f} deg/s")
    print(f"Position au retour : {found[0]} deg, puis {found[-1]} deg")
    if abs(found[-1] - found[0]) > abs(speed) / 10:
        print("ATTENTION : les roues tournaient encore au retour.")
        return False
    delay = (found[0] - last) / speed
    if delay < -PERIOD:
        print("Le hub a perdu sa position, sans doute en s'éteignant : pas de mesure.")
        return False
    print(f"Les roues ont tourné environ {max(delay, 0):.1f} s après la dernière position reçue.")
    return True


async def main() -> int:
    powers = Garage().active.propulsion_power(POWER)
    samples: Samples = []
    if not await run_away(samples, powers):
        print("Pas de perte de liaison : rien à mesurer.")
        return 1
    return 0 if report(samples, await come_back(powers)) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
