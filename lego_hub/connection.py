"""Connexion Bluetooth au hub."""

import asyncio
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


def _ignore_aborted_write(loop: asyncio.AbstractEventLoop, context: dict) -> None:
    """Masque l'écriture ratée que bleak laisse après une connexion abandonnée.

    Sans effet, mais Python l'afficherait comme une erreur en fin de programme.
    """
    unread = "never retrieved" in context.get("message", "")
    if unread and isinstance(context.get("exception"), BrokenPipeError):
        return
    loop.default_exception_handler(context)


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
            asyncio.get_running_loop().set_exception_handler(_ignore_aborted_write)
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


async def send(client: BleakClient, data: bytes) -> None:
    await client.write_gatt_char(LWP3_CHAR, data, response=False)
