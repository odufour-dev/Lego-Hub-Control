"""Mesures du hub : lit les capteurs et la batterie, et les convertit en unités usuelles."""

import asyncio
from collections.abc import Callable

from bleak import BleakClient

from lego_hub.commands import request_property, request_value, select_mode
from lego_hub.connection import send
from lego_hub.devices import ACCELEROMETER, GYROSCOPE, TEMPERATURE
from lego_hub.messages import battery_level, sensor_values, tilt
from lego_hub.protocol import PORT_VALUE, PROP_BATTERY

# Les capteurs sont lus à la demande : le débit reste fixé ici, alors que le hub
# peut envoyer 200 mesures par seconde si on le laisse faire.
MEASURED = {ACCELEROMETER, GYROSCOPE, TEMPERATURE}
PERIOD = 0.1  # secondes entre deux lectures
BATTERY_PERIOD = 30  # secondes entre deux lectures de la batterie


class Measures:
    """Dernières mesures reçues. `ports` est celui du hub, qui le tient à jour."""

    def __init__(self, ports: dict[int, int]):
        self._ports = ports  # port -> type d'appareil
        self.battery: int | None = None
        self.values: dict[int, tuple[int, ...]] = {}  # type d'appareil -> mesures

    def clear(self) -> None:
        self.battery = None
        self.values.clear()

    def receive(self, data: bytes) -> None:
        """Retient la mesure si la trame en contient une."""
        if data[2] == PORT_VALUE and self._ports.get(data[3]) in MEASURED:
            self.values[self._ports[data[3]]] = sensor_values(data)
        elif (level := battery_level(data)) is not None:
            self.battery = level

    def telemetry(self) -> dict:
        """Mesures en unités usuelles ; None tant qu'une valeur n'est pas reçue."""
        temperature = self.values.get(TEMPERATURE)
        acceleration = self.values.get(ACCELEROMETER)
        return {
            "battery": self.battery,
            "temperature": temperature and temperature[0] / 10,
            "acceleration": acceleration and [value / 1000 for value in acceleration],
            "tilt": acceleration and tilt(*acceleration),
            "gyroscope": self.values.get(GYROSCOPE),
        }

    async def read(self, client: BleakClient, on_change: Callable[[], None]) -> None:
        """Interroge les capteurs jusqu'à la perte de la liaison.

        Les réponses arrivent par receive() ; `on_change` est appelé une fois par
        lecture, et non une fois par mesure.
        """
        clock = asyncio.get_running_loop().time
        ready: set[int] = set()  # ports dont le mode est déjà choisi
        battery_due = clock()
        while client.is_connected:
            if clock() >= battery_due:
                battery_due = clock() + BATTERY_PERIOD
                await send(client, request_property(PROP_BATTERY))
            sensors = {port for port, device in self._ports.items() if device in MEASURED}
            for port in sensors - ready:
                await send(client, select_mode(port, mode=0))
            ready = sensors
            for port in sensors:
                await send(client, request_value(port))
            await asyncio.sleep(PERIOD)
            on_change()
