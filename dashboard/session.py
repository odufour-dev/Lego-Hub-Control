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
    LED_COLORS,
    LED_DEVICE,
    LIGHTS_DEVICE,
    LIGHTS_MAP,
    MOTORS,
    PORT_VALUE,
    PROP_BATTERY,
    TEMPERATURE,
    attached_device,
    battery_level,
    request_property,
    request_value,
    select_mode,
    sensor_values,
    set_led,
    set_lights,
    set_power,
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

LIGHTS = {led for row in LIGHTS_MAP.values() for led in row}
MAX_POWER = 100  # %
# Un moteur s'arrête si la page ne renouvelle pas son ordre dans ce délai : elle
# peut se fermer ou se figer pendant qu'il tourne.
ORDER_LIFETIME = 0.5  # secondes
ORDER_CHECK = 0.05  # secondes


class Session:
    """Une seule liaison avec le hub, partagée par toutes les pages ouvertes."""

    def __init__(self, on_change: Callable[[], None]):
        self.status = DISCONNECTED
        self.ports: dict[int, int] = {}  # port -> type d'appareil
        self.battery: int | None = None
        self.values: dict[int, tuple[int, ...]] = {}  # type d'appareil -> mesures
        self.powers: dict[int, int] = {}  # port -> dernière puissance envoyée
        self.led: int | None = None  # dernière couleur envoyée
        # (port, port, sens opposés) : gardé tant que le serveur tourne, car une
        # liaison perdue ne doit pas séparer deux moteurs liés mécaniquement
        self._couplings: list[tuple[int, int, bool]] = []
        self._inverted: set[int] = set()  # premier port des groupes inversés
        self._orders: dict[int, tuple[int, float]] = {}  # port -> puissance, échéance
        self._led_order: int | None = None
        self.lights: dict[int, int] = {}  # LED -> dernière intensité envoyée
        self._lights_order: dict[int, int] = {}  # LED -> intensité à envoyer
        self._ordered = asyncio.Event()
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
            "motors": [
                {
                    "ports": list(group),
                    "opposite": -1 in group.values(),
                    "inverted": min(group) in self._inverted,
                    "power": self.powers.get(min(group), 0),
                    "ready": all(map(self._is_motor, group)),
                }
                for group in self._groups()
            ],
            "led": {"color": self.led} if self._port_of(LED_DEVICE) is not None else None,
            "lights": self._lights_rows() if self._port_of(LIGHTS_DEVICE) is not None else None,
        }

    def _lights_rows(self) -> list[dict]:
        """Les 6 LED, dans la disposition de LIGHTS_MAP."""
        return [
            {
                "name": name,
                "leds": [{"led": led, "intensity": self.lights.get(led, 0)} for led in row],
            }
            for name, row in LIGHTS_MAP.items()
        ]

    def _is_motor(self, port: int) -> bool:
        return self.ports.get(port) in MOTORS

    def _group(self, port: int) -> dict[int, int]:
        """Sens (1 ou -1) du moteur et de celui qui lui est couplé, par port."""
        for first, second, opposite in self._couplings:
            if port in (first, second):
                return {first: 1, second: -1 if opposite else 1}
        return {port: 1}

    def _groups(self) -> list[dict[int, int]]:
        motors = filter(self._is_motor, self.ports)
        groups = {min(group): group for group in map(self._group, motors)}
        return [groups[first] for first in sorted(groups)]

    def couple(self, ports: object, opposite: object) -> None:
        """Commande désormais deux moteurs ensemble."""
        if type(ports) is not list or type(opposite) is not bool:
            return
        if len(ports) != 2 or any(type(port) is not int for port in ports):
            return
        first, second = sorted(ports)
        free = all(self._is_motor(p) and len(self._group(p)) == 1 for p in ports)
        if first != second and free:
            self._couplings.append((first, second, opposite))
            self._inverted -= {first, second}
            self._halt(first, second)

    def uncouple(self, port: object) -> None:
        for coupling in self._couplings:
            if type(port) is int and port in coupling[:2]:
                self._couplings.remove(coupling)
                self._inverted -= set(coupling[:2])
                self._halt(*coupling[:2])
                return

    def invert(self, ports: object, inverted: object) -> None:
        """Échange le + et le − d'un moteur, ou de deux moteurs couplés."""
        group = next((g for g in self._groups() if ports == list(g)), None)
        if group is None or type(inverted) is not bool:
            return
        if inverted:
            self._inverted.add(min(group))
        else:
            self._inverted.discard(min(group))
        self._halt(*group)

    def _halt(self, *ports: int) -> None:
        """Annule les ordres en cours : ils valaient pour l'ancien réglage."""
        for port in ports:
            if port in self._orders:
                self._orders[port] = (0, 0)
        self._ordered.set()
        self._on_change()

    def _port_of(self, wanted: int) -> int | None:
        return next((p for p, device in self.ports.items() if device == wanted), None)

    def order_motor(self, ports: object, power: object, inverted: object) -> None:
        """Fait tourner un moteur, et celui qui lui est couplé, pour un court délai.

        `power` vaut pour le premier port du couple ; l'autre suit son sens.
        `inverted` est l'inversion connue de la page.
        """
        if type(power) is not int or abs(power) > MAX_POWER:
            return
        if type(ports) is not list or not ports or type(ports[0]) is not int:
            return
        group = self._group(ports[0])
        if ports != list(group) or inverted is not (min(group) in self._inverted):
            return  # ordre donné avant un changement de couplage ou d'inversion
        if self.status != CONNECTED or not all(map(self._is_motor, group)):
            return
        if inverted:
            power = -power
        deadline = asyncio.get_running_loop().time() + ORDER_LIFETIME
        self._orders.update({p: (power * sign, deadline) for p, sign in group.items()})
        self._ordered.set()

    def order_led(self, color: object) -> None:
        if self.status == CONNECTED and type(color) is int and color in LED_COLORS:
            self._led_order = color
            self._ordered.set()

    def order_lights(self, leds: object, intensity: object) -> None:
        """Règle ensemble certaines des 6 LED ; 0 les éteint."""
        if type(leds) is not list or any(type(led) is not int for led in leds):
            return
        if type(intensity) is not int or not 0 <= intensity <= 100:
            return
        if self.status == CONNECTED and LIGHTS.issuperset(leds):
            self._lights_order.update(dict.fromkeys(leds, intensity))
            self._ordered.set()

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

    def handle(self, order: dict) -> None:
        """Exécute un ordre de la page ; ignore ceux qui sont inconnus ou invalides."""
        action = order.get("action")
        if action == "motor":
            self.order_motor(order.get("ports"), order.get("power"), order.get("inverted"))
        elif action == "couple":
            self.couple(order.get("ports"), order.get("opposite"))
        elif action == "uncouple":
            self.uncouple(order.get("port"))
        elif action == "invert":
            self.invert(order.get("ports"), order.get("inverted"))
        elif action == "led":
            self.order_led(order.get("color"))
        elif action == "lights":
            self.order_lights(order.get("leds"), order.get("intensity"))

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
            self.battery = self.led = self._led_order = None
            self.powers.clear()
            self.lights.clear()
            self._lights_order.clear()
            self._orders.clear()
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
            if clock() >= battery_due:
                battery_due = clock() + BATTERY_PERIOD
                await send(client, request_property(PROP_BATTERY))
            sensors = {p for p, device in self.ports.items() if device in MEASURED}
            for port in sensors - ready:
                await send(client, select_mode(port, mode=0))
            ready = sensors
            for port in sensors:
                await send(client, request_value(port))
            await asyncio.sleep(PERIOD)
            self._on_change()

    async def _obey(self, client: BleakClient) -> None:
        """Transmet les ordres au hub jusqu'à la perte de la liaison."""
        try:
            while client.is_connected:
                self._ordered.clear()
                await self._apply_motors(client)
                await self._apply_lights(client)
                with suppress(TimeoutError):
                    async with asyncio.timeout(ORDER_CHECK):
                        await self._ordered.wait()
        finally:
            for port in list(self.powers):
                if client.is_connected:
                    with suppress(Exception):  # tenter d'arrêter aussi les autres
                        await send(client, set_power(port, 0))

    async def _set_power(self, client: BleakClient, port: int, power: int) -> None:
        if power != self.powers.get(port, 0):
            self.powers[port] = power  # avant l'envoi : voir _obey()
            await send(client, set_power(port, power))
            self._on_change()

    async def _apply_motors(self, client: BleakClient) -> None:
        """Transmet les ordres des moteurs, et les arrête à leur échéance."""
        now = asyncio.get_running_loop().time()
        for port, (power, deadline) in list(self._orders.items()):
            await self._set_power(client, port, power if now < deadline else 0)

    async def _apply_lights(self, client: BleakClient) -> None:
        port, color = self._port_of(LED_DEVICE), self._led_order
        if port is not None and color is not None:
            self.led, self._led_order = color, None
            await send(client, set_led(port, color))
            self._on_change()
        port, lights = self._port_of(LIGHTS_DEVICE), self._lights_order
        if port is not None and lights:
            self._lights_order = {}
            self.lights.update(lights)
            for intensity in set(lights.values()):  # une trame par intensité
                leds = [led for led, value in lights.items() if value == intensity]
                await send(client, set_lights(port, leds, intensity))
            self._on_change()

    async def _run(self) -> None:
        self._set(SEARCHING)
        try:
            async with connect(self._on_notify) as client:
                if client is None:
                    self._set(NOT_FOUND)
                    return
                self._set(CONNECTED)
                try:
                    async with asyncio.TaskGroup() as tasks:
                        tasks.create_task(self._obey(client))
                        tasks.create_task(self._measure(client))
                except Exception:
                    if client.is_connected:
                        raise
                    # sinon la liaison s'est coupée pendant un envoi
            self._set(LOST)
        except Exception as error:  # la page doit l'afficher, pas rester figée
            print(f"Erreur de liaison : {error!r}")
            self._set(FAILED)
