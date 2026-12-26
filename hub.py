"""Premier contact avec un hub LEGO Powered Up (protocole LWP3 sur BLE)."""

import asyncio
import sys
from contextlib import asynccontextmanager

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

LWP3_SERVICE = "00001623-1212-efde-1623-785feabcd123"
LWP3_CHAR = "00001624-1212-efde-1623-785feabcd123"
SCAN_TIMEOUT = 30
CONNECT_ATTEMPTS = 5
# Une connexion réussie prend moins de 2 s ; parfois la liaison s'ouvre mais la
# découverte des services se bloque : mieux vaut abandonner vite et réessayer.
CONNECT_TIMEOUT = 5
SUBSCRIBE_TIMEOUT = 10

# Types de messages
HUB_PROPERTY, HUB_ATTACHED_IO, PORT_OUTPUT = 0x01, 0x04, 0x81
# Propriétés du hub
PROP_FIRMWARE, PROP_BATTERY = 0x03, 0x06

LED_DEVICE = 0x17
COLORS = {"rouge": 9, "vert": 6, "bleu": 3}

DEVICES = {
    0x01: "moteur moyen",
    0x02: "moteur de train",
    0x08: "lumières",
    0x14: "tension",
    0x15: "courant",
    0x17: "LED du hub",
    0x25: "capteur couleur/distance",
    0x26: "moteur Boost (encodeur)",
    0x27: "moteur interne Move Hub",
    0x28: "inclinaison Move Hub",
    0x2E: "grand moteur Technic",
    0x2F: "très grand moteur Technic",
}


def message(kind: int, *payload: int) -> bytes:
    """Trame LWP3 : longueur totale, id du hub (0), type, contenu."""
    return bytes([len(payload) + 3, 0x00, kind, *payload])


def request_property(prop: int) -> bytes:
    return message(HUB_PROPERTY, prop, 0x05)


def set_led(port: int, color: int) -> bytes:
    # 0x11 : exécution immédiate avec retour ; 0x51 : écriture directe, mode 0
    return message(PORT_OUTPUT, port, 0x11, 0x51, 0x00, color)


def describe(data: bytes) -> str | None:
    """Traduit une notification du hub en texte, ou None si sans intérêt ici."""
    kind = data[2]
    if kind == HUB_PROPERTY and data[4] == 0x06:
        if data[3] == PROP_BATTERY:
            return f"Batterie : {data[5]} %"
        if data[3] == PROP_FIRMWARE:
            build = data[5:9][::-1].hex()  # version codée en BCD
            return f"Firmware : {build[0]}.{build[1]}.{build[2:4]}.{build[4:]}"
    if kind == HUB_ATTACHED_IO:
        port = f"Port 0x{data[3]:02x}"
        if data[4] == 0:
            return f"{port} : débranché"
        device = int.from_bytes(data[5:7], "little")
        return f"{port} : {DEVICES.get(device, f'type inconnu 0x{device:02x}')}"
    if kind == 0x05:
        return f"Erreur du hub : {data.hex(' ')}"
    return None


@asynccontextmanager
async def connect(on_notify):
    """Cherche le hub, s'y connecte et s'abonne à ses messages.

    Réessaie si une étape échoue : au premier abonnement, le hub exige un
    appairage, qui peut lui aussi être refusé.

    Donne le client connecté, ou None si le hub reste introuvable.
    """
    client = None
    for attempt in range(1, CONNECT_ATTEMPTS + 1):
        print(f"Recherche du hub ({SCAN_TIMEOUT} s max), appuie sur son bouton vert...")
        device = await BleakScanner.find_device_by_filter(
            lambda _, adv: LWP3_SERVICE in adv.service_uuids, timeout=SCAN_TIMEOUT
        )
        if device is None:
            print("Aucun hub LEGO trouvé.")
            break
        candidate = BleakClient(device, timeout=CONNECT_TIMEOUT)
        try:
            await candidate.connect()
            async with asyncio.timeout(SUBSCRIBE_TIMEOUT):
                await candidate.start_notify(LWP3_CHAR, on_notify)
        except (TimeoutError, BleakError) as error:
            print(f"Connexion {attempt}/{CONNECT_ATTEMPTS} échouée : {error!r}")
            if candidate.is_connected:
                await candidate.disconnect()
            continue
        client = candidate
        print("Connecté.")
        break
    try:
        yield client
    finally:
        if client is not None:
            await client.disconnect()


async def main() -> int:
    ports: dict[int, int] = {}  # port -> type d'appareil, annoncés par le hub

    def on_notify(_, data: bytearray) -> None:
        if data[2] == HUB_ATTACHED_IO and data[4] != 0:
            ports[data[3]] = int.from_bytes(data[5:7], "little")
        print(" ", describe(bytes(data)) or f"Trame : {data.hex(' ')}")

    async with connect(on_notify) as client:
        if client is None:
            return 1

        async def send(data: bytes) -> None:
            await client.write_gatt_char(LWP3_CHAR, data, response=False)

        await send(request_property(PROP_FIRMWARE))
        await send(request_property(PROP_BATTERY))
        await asyncio.sleep(1)
        led = next((p for p, t in ports.items() if t == LED_DEVICE), None)
        if led is None:
            print("Pas de LED annoncée par le hub.")
            return 1
        for name, color in COLORS.items():
            print(f"LED -> {name}")
            await send(set_led(led, color))
            await asyncio.sleep(1)
    print("Déconnecté.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
