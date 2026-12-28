"""Trames reçues du hub : décodage, et conversion de leurs valeurs."""

from math import atan2, degrees, hypot

from lego_hub.devices import DEVICES
from lego_hub.protocol import (
    ERROR,
    HUB_ATTACHED_IO,
    HUB_PROPERTY,
    PORT_VALUE,
    PROP_BATTERY,
    PROP_FIRMWARE,
)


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
    if kind == ERROR:
        return f"Erreur du hub : {data.hex(' ')}"
    return None


def attached_device(data: bytes) -> tuple[int, int] | None:
    """(port, type d'appareil) si la trame annonce un appareil branché."""
    if data[2] == HUB_ATTACHED_IO and data[4] != 0:
        return data[3], int.from_bytes(data[5:7], "little")
    return None


def position(data: bytes) -> tuple[int, int] | None:
    """(port, degrés) si la trame donne la position suivie d'un moteur."""
    if data[2] == PORT_VALUE:
        return data[3], int.from_bytes(data[4:8], "little", signed=True)
    return None


def sensor_values(data: bytes) -> tuple[int, ...]:
    """Valeurs brutes (int16) d'une trame PORT_VALUE envoyée par un capteur."""
    return tuple(
        int.from_bytes(data[i : i + 2], "little", signed=True)
        for i in range(4, len(data) - 1, 2)
    )


def tilt(x: int, y: int, z: int) -> tuple[int, int]:
    """(tangage, roulis) en degrés, d'après la direction de la pesanteur.

    Positifs quand l'avant se lève et quand le hub penche à droite. Faussé
    pendant une accélération, qui s'ajoute à la pesanteur.
    """
    return round(degrees(atan2(x, hypot(y, z)))), round(degrees(atan2(y, z)))


def battery_level(data: bytes) -> int | None:
    """Batterie en %, si la trame la donne."""
    if data[2] == HUB_PROPERTY and data[3] == PROP_BATTERY and data[4] == 0x06:
        return data[5]
    return None
