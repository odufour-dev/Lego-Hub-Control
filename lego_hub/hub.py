"""Liaison suivie avec le hub : son état, ses appareils, ses mesures et l'envoi des ordres.

Hub ne décide de rien : il appelle `work` toutes les ORDER_CHECK secondes, et c'est
là que celui qui l'utilise transmet ses ordres, avec set_power(), set_led() et
set_lights(). Un seul ordre part ainsi à la fois, toujours depuis la même boucle.
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress

from bleak import BleakClient

from lego_hub import commands
from lego_hub.connection import connect, send
from lego_hub.devices import DEVICES, LED_DEVICE, LIGHTS_DEVICE, MOTORS
from lego_hub.measures import Measures
from lego_hub.messages import attached_device
from lego_hub.protocol import HUB_ATTACHED_IO

# États de la liaison, tels qu'envoyés à la page
DISCONNECTED, SEARCHING, CONNECTED = "disconnected", "searching", "connected"
NOT_FOUND, LOST, FAILED = "not_found", "lost", "failed"

ORDER_CHECK = 0.05  # secondes entre deux appels de `work`, sauf si wake() le hâte


class Hub:
    """Une seule liaison avec le hub, et ce que l'on sait de lui."""

    def __init__(
        self,
        on_change: Callable[[], None],
        work: Callable[[], Awaitable[None]],
        on_message: Callable[[bytes], None],
        on_reset: Callable[[], None],
    ):
        """`on_change` : l'état a changé, les pages sont à prévenir.
        `work` : transmet les ordres en attente, tant que la liaison tient.
        `on_message` : reçoit chaque trame du hub.
        `on_reset` : pas de liaison ; ce que l'on savait du hub ne vaut plus.
        """
        self.status = DISCONNECTED
        self.client: BleakClient | None = None
        self.ports: dict[int, int] = {}  # port -> type d'appareil
        self.measures = Measures(self.ports)
        # port -> dernière puissance envoyée ; tous ces ports sont arrêtés à la fin
        self.powers: dict[int, int] = {}
        self.led: int | None = None  # dernière couleur envoyée
        self.lights: dict[int, int] = {}  # LED -> dernière intensité envoyée
        self.changed = on_change
        self._work = work
        self._on_message = on_message
        self._on_reset = on_reset
        self._awake = asyncio.Event()
        self._task: asyncio.Task | None = None

    def snapshot(self) -> dict:
        return {
            "status": self.status,
            "ports": [
                {"port": port, "type": device, "name": DEVICES.get(device)}
                for port, device in sorted(self.ports.items())
            ],
            "telemetry": self.measures.telemetry(),
        }

    def is_motor(self, port: int) -> bool:
        return self.ports.get(port) in MOTORS

    def port_of(self, wanted: int) -> int | None:
        """Port d'un type d'appareil, ou None s'il n'est pas (encore) annoncé."""
        return next((port for port, device in self.ports.items() if device == wanted), None)

    # Liaison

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
            self.client = self.led = None
            self.ports.clear()
            self.measures.clear()
            self.powers.clear()
            self.lights.clear()
            self._on_reset()
        self.changed()

    async def _run(self) -> None:
        self._set(SEARCHING)
        try:
            async with connect(self._on_notify) as client:
                if client is None:
                    self._set(NOT_FOUND)
                    return
                self.client = client
                self._set(CONNECTED)
                try:
                    async with asyncio.TaskGroup() as tasks:
                        tasks.create_task(self._obey(client))
                        tasks.create_task(self.measures.read(client, self.changed))
                except Exception:
                    if client.is_connected:
                        raise
                    # sinon la liaison s'est coupée pendant un envoi
            self._set(LOST)
        except Exception as error:  # la page doit l'afficher, pas rester figée
            print(f"Erreur de liaison : {error!r}")
            self._set(FAILED)

    def _on_notify(self, _, data: bytearray) -> None:
        self._on_message(data)
        if attached := attached_device(data):
            port, device = attached
            self.ports[port] = device
        elif data[2] == HUB_ATTACHED_IO:  # débranché
            self.measures.values.pop(self.ports.pop(data[3], None), None)
        else:
            self.measures.receive(data)  # préviendra les pages, une fois par lecture
            return
        self.changed()

    # Ordres

    def wake(self) -> None:
        """Un ordre attend : le transmettre sans attendre ORDER_CHECK."""
        self._awake.set()

    async def _obey(self, client: BleakClient) -> None:
        """Fait transmettre les ordres jusqu'à la perte de la liaison."""
        try:
            while client.is_connected:
                self._awake.clear()  # avant : un ordre reçu pendant l'envoi compte
                await self._work()
                with suppress(TimeoutError):
                    async with asyncio.timeout(ORDER_CHECK):
                        await self._awake.wait()
        finally:  # quoi qu'il arrive, ne rien laisser tourner
            for port in list(self.powers):
                if client.is_connected:
                    with suppress(Exception):  # tenter d'arrêter aussi les autres
                        await send(client, commands.set_power(port, 0))

    async def send(self, data: bytes) -> None:
        await send(self.client, data)

    async def set_power(self, port: int, power: int) -> None:
        """Change la puissance d'un moteur ; n'envoie rien si elle est déjà la bonne."""
        if power != self.powers.get(port, 0):
            self.powers[port] = power  # avant l'envoi : s'il échoue, _obey() l'arrêtera
            await self.send(commands.set_power(port, power))
            self.changed()

    async def stop_motors(self) -> None:
        """Arrête tous les moteurs lancés par set_power()."""
        for port in list(self.powers):
            await self.set_power(port, 0)

    async def set_led(self, color: int) -> None:
        """Change la couleur de la LED du hub, s'il l'a annoncée."""
        port = self.port_of(LED_DEVICE)
        if port is not None:
            self.led = color
            await self.send(commands.set_led(port, color))
            self.changed()

    async def set_lights(self, wanted: dict[int, int]) -> None:
        """Règle l'intensité de certaines des 6 LED, si le hub les a annoncées."""
        port = self.port_of(LIGHTS_DEVICE)
        if port is not None and wanted:
            self.lights.update(wanted)
            for intensity in set(wanted.values()):  # une trame par intensité
                leds = [led for led, value in wanted.items() if value == intensity]
                await self.send(commands.set_lights(port, leds, intensity))
            self.changed()
