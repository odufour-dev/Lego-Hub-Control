"""Phares et feux arrière de la voiture : quelle LED allumer, et à quel moment."""

from car.profiles import LIGHTS, Profile

STOP_TIME = 1.0  # secondes pendant lesquelles les feux signalent un arrêt
MIN_INTENSITY = 5  # %


class Lighting:
    """Les réglages choisis sur la page, et l'éclairage qui en découle."""

    def __init__(self):
        self.settings = {
            "front": False, "front_intensity": 100,
            "rear": False, "rear_intensity": 30,
            "auto": True,  # feux arrière à fond à l'arrêt et en marche arrière
        }  # fmt: skip
        self.halt()

    def halt(self) -> None:
        """Oublie le mouvement en cours, sans signaler d'arrêt."""
        self._power = 0
        self._stop_until = 0.0

    def change(self, settings: object) -> bool:
        """Modifie une partie des réglages ; faux, sans effet, si l'un est incorrect."""
        if type(settings) is not dict or not settings.keys() <= self.settings.keys():
            return False
        for key, value in settings.items():
            if type(value) is not type(self.settings[key]):
                return False
            if type(value) is int and not MIN_INTENSITY <= value <= 100:
                return False
        self.settings |= settings
        return True

    def wanted(self, profile: Profile, power: int, now: float) -> dict[int, int]:
        """Intensité voulue de chaque LED ; `power` > 0 en marche avant."""
        if self._power and not power:
            self._stop_until = now + STOP_TIME
        elif power > 0:
            self._stop_until = 0.0  # reparti
        self._power = power
        chosen = self.settings
        front = chosen["front_intensity"] if chosen["front"] else 0
        rear = chosen["rear_intensity"] if chosen["rear"] else 0
        if chosen["auto"] and (power < 0 or now < self._stop_until):
            rear = 100
        return (
            dict.fromkeys(LIGHTS, 0)
            | dict.fromkeys(profile.lights_front, front)
            | dict.fromkeys(profile.lights_rear, rear)
        )
