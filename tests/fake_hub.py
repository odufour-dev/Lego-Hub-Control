"""Hub simulé, calqué sur ce qui a été observé sur le vrai Technic Move."""

import asyncio
import struct

from bleak.exc import BleakError

from lego_hub.connection import LWP3_SERVICE

PROPULSION, STEERING = (0x32, 0x33), 0x34
LIGHTS = 0x35
PORTS = {  # port -> type, comme annoncés par le vrai hub
    0x32: 0x56, 0x33: 0x56, 0x34: 0x57, 0x35: 0x58, 0x36: 0x59,
    0x37: 0x3C, 0x38: 0x39, 0x39: 0x3A, 0x3A: 0x3B, 0x3B: 0x5D,
    0x3C: 0x14, 0x3D: 0x5C, 0x3E: 0x5E, 0x3F: 0x17, 0x40: 0x5F,
}  # fmt: skip
STEP = 0.02  # secondes entre deux mises à jour des moteurs


class FakeHub:
    """Le hub lui-même : son état survit aux connexions successives."""

    def __init__(self):
        self.visible = True
        self.no_adapter = 0  # recherches ratées, Bluetooth du PC coupé
        self.failures = []  # une erreur par connexion à faire échouer
        self.refusals = []  # une erreur par abonnement à refuser
        self.stops = (-215, -27)  # butées de la direction, None si absentes
        self.steering_speed = 1.0  # < 1 : direction plus lente
        self.jitter = 0  # degrés de tremblement quand la direction force en butée
        self.connections = 0
        self.connected = False
        self.positions = {0x32: 0, 0x33: 0, STEERING: -100}
        # Observé : l'inclinaison (0x3a) reste à zéro dans toutes les positions
        self.sensors = {0x37: (250,), 0x38: (0, 0, 1000), 0x39: (0, 0, 0), 0x3A: (0, 0, 0)}
        self.lights = [0] * 6  # intensité de chaque LED
        self.powers = dict.fromkeys(self.positions, 0)
        self.goal = None
        self.told = {}  # dernière position envoyée, par port
        self.frames = []  # trames reçues
        self.history = []  # (instant, port, puissance ou ("cible", degrés))

    # --- à la place de BleakScanner et BleakClient

    async def find_device_by_filter(self, match, timeout):
        class Advertisement:
            service_uuids = [LWP3_SERVICE]

        assert match(None, Advertisement)
        if self.no_adapter:
            self.no_adapter -= 1
            raise BleakError("No Bluetooth adapters found.")
        if not self.visible:
            await asyncio.sleep(timeout)
            return None
        return self

    def client(self, device, timeout):
        assert device is self
        self.link = FakeClient(self)
        return self.link

    def value(self, port):
        return self.sensors[port] if port in self.sensors else self.positions[port]

    # --- vérifications

    def motor_history(self, *ports):
        return [value for _, port, value in self.history if port in ports]

    @property
    def stopped(self) -> bool:
        """Vrai si la dernière commande de chaque moteur utilisé est un arrêt."""
        last = {port: value for _, port, value in self.history}
        return all(value == 0 for value in last.values())


class FakeClient:
    def __init__(self, hub: FakeHub):
        self.hub = hub
        self.is_connected = False
        self.silent = False  # hors de portée : plus rien ne passe
        self.watched = set()

    async def connect(self):
        self.hub.connections += 1
        if self.hub.failures:
            raise self.hub.failures.pop(0)
        self.is_connected = self.hub.connected = True

    async def disconnect(self):
        if self.is_connected:
            self.drop()

    def drop(self):
        """La liaison se coupe : le hub arrête ses moteurs."""
        self.is_connected = self.hub.connected = False
        self.hub.powers = dict.fromkeys(self.hub.powers, 0)

    async def go_out_of_range(self, delay):
        """Plus rien ne passe ; le hub ne s'arrête qu'en constatant la perte."""
        self.silent = True
        await asyncio.sleep(delay)
        self.drop()

    async def start_notify(self, characteristic, callback):
        if self.hub.refusals:
            raise self.hub.refusals.pop(0)
        self.callback = callback
        self.motion = asyncio.create_task(self._move())
        for port, device in PORTS.items():
            self._reply(0x04, port, 1, device, 0, *[0] * 8)

    async def write_gatt_char(self, characteristic, data, response):
        assert self.is_connected, "écriture sur une liaison fermée"
        assert data[0] == len(data), "longueur de trame fausse"
        if self.silent:
            return
        self.hub.frames.append(bytes(data))
        kind, port = data[2], data[3]
        if kind == 0x01:
            self._reply(0x01, port, 6, *([64] if port == 6 else [0, 0, 2, 0x18]))
        elif kind == 0x41:
            self._reply(0x47, *data[3:])
            if not data[9]:  # pas d'envoi spontané
                self.watched.discard(port)
                return
            self.watched.add(port)
            # Le vrai hub se tait si la position n'a pas changé depuis son
            # dernier envoi, même lors d'une session précédente (issue #20).
            if self.hub.told.get(port) != self.hub.value(port):
                self._send_value(port)
        elif kind == 0x21 and data[4] == 0:
            self._send_value(port)
        elif kind == 0x21:
            self._reply(0x43, port, 1, 3, 1, 1, 0, 1, 0)
        elif kind == 0x22:
            details = {
                0x00: b"POWER\0",
                0x03: struct.pack("<ff", -100, 100),
                0x04: b"PCT\0",
                0x80: bytes([1, 0, 3, 0]),
            }
            self._reply(0x44, port, data[4], data[5], *details[data[5]])
        elif kind == 0x81 and port == LIGHTS:
            # Observé : seules les LED du masque changent, et le hub répond deux fois
            for led in range(6):
                if data[7] >> led & 1:
                    self.hub.lights[led] = data[8]
            self._reply(0x82, port, 0x01)
            self._reply(0x82, port, 0x0A)
        elif kind == 0x81 and port in self.hub.positions:
            self._command(port, data)

    def _command(self, port, data):
        now = asyncio.get_running_loop().time()
        if data[5] == 0x51:
            power = struct.unpack("b", data[7:8])[0]
            self.hub.powers[port] = power
            if port == STEERING:
                self.hub.goal = None
            self.hub.history.append((now, port, power))
        elif data[5] == 0x0D:
            self.hub.goal = struct.unpack("<i", data[6:10])[0]
            self.hub.history.append((now, port, ("cible", self.hub.goal)))

    def _reply(self, *payload):
        if self.silent:
            return
        self.callback(None, bytearray([len(payload) + 2, 0, *payload]))

    def _send_value(self, port):
        value = self.hub.told[port] = self.hub.value(port)
        if port in self.hub.sensors:
            self._reply(0x45, port, *struct.pack(f"<{len(value)}h", *value))
        else:
            self._reply(0x45, port, *struct.pack("<i", value))

    async def _move(self):
        hub = self.hub
        shake = 0
        while self.is_connected:
            await asyncio.sleep(STEP)
            shake = hub.jitter - shake
            for port, before in list(hub.positions.items()):
                after = before + hub.powers[port] // 5
                if port == STEERING:
                    after = before + round(hub.powers[port] // 5 * hub.steering_speed)
                    if hub.goal is not None:
                        after = before + max(-10, min(10, hub.goal - before))
                    if hub.stops:
                        after = max(hub.stops[0], min(hub.stops[1], after))
                        if hub.powers[port] and after in hub.stops:
                            after -= shake if hub.powers[port] > 0 else -shake
                if after != before:
                    hub.positions[port] = after
                    if port in self.watched and self.is_connected:
                        self._send_value(port)
