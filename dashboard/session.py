"""Connexion au hub pilotée depuis le tableau de bord."""

import asyncio
from collections.abc import Callable
from contextlib import suppress

from bleak import BleakClient

from lego_hub.connection import connect, send
from lego_hub.protocol import (
    ACCELEROMETER,
    DEVICES,
    GYROSCOPE,
    HUB_ATTACHED_IO,
    PORT_VALUE,
    PROP_BATTERY,
    TEMPERATURE,
    attached_device,
    battery_level,
    request_property,
    request_value,
    select_mode,
    sensor_values,
    tilt,
)

# États de la liaison, tels qu'envoyés à la page
DISCONNECTED, SEARCHING, CONNECTED = "disconnected", "searching", "connected"
NOT_FOUND, LOST, FAILED = "not_found", "lost", "failed"

# Les capteurs sont lus à la demande : le débit reste fixé ici, alors que le hub
# peut envoyer 200 mesures par seconde si on le laisse faire.
MEASURED = {ACCELEROMETER, GYROSCOPE, TEMPERATURE}
PERIOD = 0.1  # secondes entre deux lectures
BATTERY_PERIOD = 30  # secondes entre deux lectures de la batterie


class Session:
    """Une seule liaison avec le hub, partagée par toutes les pages ouvertes."""

    def __init__(self, on_change: Callable[[], None]):
        self.status = DISCONNECTED
        self.ports: dict[int, int] = {}  # port -> type d'appareil
        self.battery: int | None = None
        self.values: dict[int, tuple[int, ...]] = {}  # type d'appareil -> mesures
        self._on_change = on_change
        self._task: asyncio.Task | None = None

    def snapshot(self) -> dict:
        return {
            "status": self.status,
            "ports": [
                {"port": port, "type": device, "name": DEVICES.get(device)}
                for port, device in sorted(self.ports.items())
            ],
            "telemetry": self._telemetry(),
        }

    def _telemetry(self) -> dict:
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

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        self._set(DISCONNECTED)

    def _set(self, status: str) -> None:
        self.status = status
        if status != CONNECTED:
            self.ports.clear()
            self.values.clear()
            self.battery = None
        self._on_change()

    def _on_notify(self, _, data: bytearray) -> None:
        if attached := attached_device(data):
            port, device = attached
            self.ports[port] = device
        elif data[2] == HUB_ATTACHED_IO:
            self.values.pop(self.ports.pop(data[3], None), None)
        else:
            # mesures : _measure() prévient les pages, une fois par lecture
            if data[2] == PORT_VALUE and self.ports.get(data[3]) in MEASURED:
                self.values[self.ports[data[3]]] = sensor_values(data)
            elif (level := battery_level(data)) is not None:
                self.battery = level
            return
        self._on_change()

    async def _measure(self, client: BleakClient) -> None:
        """Lit les capteurs jusqu'à la perte de la liaison."""
        clock = asyncio.get_running_loop().time
        ready: set[int] = set()
        battery_due = clock()
        while client.is_connected:
            try:
                if clock() >= battery_due:
                    battery_due = clock() + BATTERY_PERIOD
                    await send(client, request_property(PROP_BATTERY))
                sensors = {p for p, device in self.ports.items() if device in MEASURED}
                for port in sensors - ready:
                    await send(client, select_mode(port, mode=0))
                ready = sensors
                for port in sensors:
                    await send(client, request_value(port))
            except Exception:
                if client.is_connected:
                    raise
                return  # liaison coupée pendant un envoi
            await asyncio.sleep(PERIOD)
            self._on_change()

    async def _run(self) -> None:
        self._set(SEARCHING)
        try:
            async with connect(self._on_notify) as client:
                if client is None:
                    self._set(NOT_FOUND)
                    return
                self._set(CONNECTED)
                await self._measure(client)
            self._set(LOST)
        except Exception as error:  # la page doit l'afficher, pas rester figée
            print(f"Erreur de liaison : {error!r}")
            self._set(FAILED)
