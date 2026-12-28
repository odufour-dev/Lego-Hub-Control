"""Trames envoyées au hub : chaque fonction en construit une, sans l'envoyer."""

from collections.abc import Iterable

from lego_hub.protocol import HUB_PROPERTY, INPUT_FORMAT, MODE_POS, MODE_POWER, PORT_INFO, PORT_OUTPUT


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
