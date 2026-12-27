"""Protocole LWP3 : construit et décode les trames, sans rien envoyer."""

from collections.abc import Iterable
from math import atan2, degrees, hypot

# Types de messages
HUB_PROPERTY, HUB_ATTACHED_IO, ERROR = 0x01, 0x04, 0x05
PORT_INFO, MODE_INFO, INPUT_FORMAT = 0x21, 0x22, 0x41
PORT_INFO_REPLY, MODE_INFO_REPLY, PORT_VALUE = 0x43, 0x44, 0x45
PORT_OUTPUT = 0x81
# Propriétés du hub
PROP_FIRMWARE, PROP_BATTERY = 0x03, 0x06
# Modes des moteurs
MODE_POWER, MODE_POS = 0, 2

LED_DEVICE = 0x17
LED_COLORS = range(11)  # 0 : éteinte ; toutes vérifiées sur le vrai hub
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
    # Hub Technic Move : noms déduits de la description de ses ports
    0x39: "accéléromètre",
    0x3A: "gyroscope",
    0x3B: "inclinaison",
    0x3C: "température",
    0x56: "moteur",
    0x57: "moteur",
    0x58: "6 LED",
    0x59: "commande groupée PLAYVM",
    0x5C: "compteurs d'activité",
    0x5D: "orientation",
    0x5E: "gestes",
    0x5F: "gestes génériques",
}

# Les 6 LED blanches du Technic Move, vues de dessus, l'avant en haut. Chaque
# rangée donne les numéros des LED de gauche à droite : si une LED n'est pas à sa
# place dans le tableau de bord, échanger ici les numéros.
LIGHTS_DEVICE = 0x58
LIGHTS_MAP = {
    "Avant": (3, 2, 1, 0),
    "Arrière": (5, 4),
}

MOTORS = {0x01, 0x02, 0x26, 0x27, 0x2E, 0x2F, 0x56, 0x57}

# Capteurs du hub, qui envoient tous des entiers sur 16 bits.
# Axes : x vers l'avant, y vers la gauche, z vers le haut.
ACCELEROMETER = 0x39  # millièmes de g
GYROSCOPE = 0x3A  # degrés par seconde
TILT = 0x3B  # toujours à zéro sur le Technic Move : utiliser tilt()
TEMPERATURE = 0x3C  # dixièmes de degré Celsius
SENSORS = {ACCELEROMETER, GYROSCOPE, TILT, TEMPERATURE}


def message(kind: int, *payload: int) -> bytes:
    """Trame LWP3 : longueur totale, id du hub (0), type, contenu."""
    return bytes([len(payload) + 3, 0x00, kind, *payload])


def request_property(prop: int) -> bytes:
    return message(HUB_PROPERTY, prop, 0x05)


def set_led(port: int, color: int) -> bytes:
    # 0x11 : exécution immédiate avec retour ; 0x51 : écriture directe, mode 0
    return message(PORT_OUTPUT, port, 0x11, 0x51, 0x00, color)


def set_lights(port: int, leds: Iterable[int], intensity: int) -> bytes:
    """Règle l'intensité (0 à 100 %) de certaines des 6 LED, sans toucher aux autres."""
    mask = sum(1 << led for led in set(leds))
    return message(PORT_OUTPUT, port, 0x11, 0x51, 0x00, mask, intensity)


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


def set_power(port: int, power: int) -> bytes:
    return message(PORT_OUTPUT, port, 0x11, 0x51, MODE_POWER, power & 0xFF)


def go_to(port: int, angle: int, speed: int = 30, max_power: int = 40) -> bytes:
    # 0x0D : aller à une position absolue ; 127 : freiner à l'arrivée
    target = angle.to_bytes(4, "little", signed=True)
    return message(PORT_OUTPUT, port, 0x11, 0x0D, *target, speed, max_power, 127, 0)


def select_mode(port: int, mode: int) -> bytes:
    """Choisit le mode lu par request_value(), sans envoi spontané du hub."""
    return message(INPUT_FORMAT, port, mode, 1, 0, 0, 0, 0)


def watch_position(port: int) -> bytes:
    """Demande au hub de notifier la position d'un moteur à chaque degré.

    Le hub se tait tant que la position n'a pas changé depuis son dernier envoi,
    même lors d'une session précédente : la demander avec request_value().
    """
    return message(INPUT_FORMAT, port, MODE_POS, 1, 0, 0, 0, 1)


def request_value(port: int) -> bytes:
    """Demande la valeur actuelle d'un port, dans le mode suivi."""
    return message(PORT_INFO, port, 0x00)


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
