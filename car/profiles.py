"""Profils de voiture : câblage et réglages propres à chaque modèle."""

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from lego_hub.protocol import LIGHTS_MAP

PATH = Path(__file__).parent.parent / "profils" / "voitures.json"
SPEED_STEP = 5  # en %
LIGHTS = sorted(led for row in LIGHTS_MAP.values() for led in row)


@dataclass(frozen=True)
class Profile:
    """Les valeurs par défaut sont celles du set 42239."""

    name: str = "Batmobile"
    propulsion: tuple[int, ...] = (0x32, 0x33)  # liés : toujours commandés ensemble
    opposite: bool = False  # les deux moteurs de propulsion tournent en sens opposés
    reversed: bool = True  # le sens + des moteurs fait reculer
    steering: int = 0x34
    steering_reversed: bool = False  # le sens + du moteur braque à gauche
    steer_half: int = 94  # demi-course en degrés, pour la calibration à la main
    steer_limit: int = 85  # % de la demi-course utilisés, pour ne pas forcer en butée
    speed_min: int = 20  # en %, comme les suivantes
    speed_max: int = 50
    speed_start: int = 30
    lights_front: tuple[int, ...] = (0, 1, 2, 3)
    lights_rear: tuple[int, ...] = (4, 5)

    @classmethod
    def from_dict(cls, data: object) -> "Profile":
        """Profil vérifié ; ValueError explique ce qui ne va pas."""
        if type(data) is not dict:
            raise ValueError("Profil illisible.")
        kinds = {field.name: type(field.default) for field in fields(cls)}
        if unknown := data.keys() - kinds.keys():
            raise ValueError(f"Réglage inconnu : {', '.join(sorted(map(str, unknown)))}.")
        values = {}
        for key, value in data.items():
            if kinds[key] is tuple:
                valid = type(value) is list and all(type(item) is int for item in value)
                values[key] = tuple(value) if valid else None
            else:
                valid = type(value) is kinds[key]
                values[key] = value
            if not valid:
                raise ValueError(f"Valeur incorrecte pour « {key} ».")
        profile = cls(**values)
        profile._check()
        return profile

    def _check(self) -> None:
        motors = (*self.propulsion, self.steering)
        lights = (*self.lights_front, *self.lights_rear)
        for valid, problem in (
            (0 < len(self.name.strip()) <= 40, "Le nom doit avoir de 1 à 40 caractères."),
            (self.name == self.name.strip(), "Le nom ne doit ni commencer ni finir par un espace."),
            (len(self.propulsion) in (1, 2), "Il faut un ou deux moteurs de propulsion."),
            (all(0 <= port <= 0xFF for port in motors), "Port de moteur incorrect."),
            (len(set(motors)) == len(motors), "Chaque moteur ne peut avoir qu'un seul rôle."),
            (10 <= self.steer_half <= 720, "La demi-course doit être entre 10 et 720 degrés."),
            (10 <= self.steer_limit <= 100, "L'amplitude du braquage doit être entre 10 et 100 %."),
            (
                0 <= self.speed_min <= self.speed_start <= self.speed_max <= 100,
                "Les vitesses doivent aller de 0 à 100 %, avec basse ≤ départ ≤ haute.",
            ),
            (set(lights) <= set(LIGHTS), "LED inconnue."),
            (len(set(lights)) == len(lights), "Une LED ne peut pas être à l'avant et à l'arrière."),
        ):
            if not valid:
                raise ValueError(problem)

    def propulsion_power(self, power: int) -> dict[int, int]:
        """Consigne de chaque moteur de propulsion ; `power` > 0 fait avancer."""
        power = -power if self.reversed else power
        signs = (1, -1 if self.opposite else 1)
        return {port: power * sign for port, sign in zip(self.propulsion, signs, strict=False)}

    @property
    def right_sign(self) -> int:
        return -1 if self.steering_reversed else 1


class Garage:
    """Les profils enregistrés, dont un seul est actif."""

    def __init__(self, path: Path | None = None):
        """Lit le fichier ; ValueError s'il est abîmé, pour ne jamais l'écraser."""
        self.path = path or PATH
        self.profiles = {"Batmobile": Profile()}
        self.active = Profile()
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text("utf-8"))
            profiles = [Profile.from_dict(item) for item in data["profiles"]]
            self.profiles = {profile.name: profile for profile in profiles}
            self.active = self.profiles[data["active"]]
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{self.path} est incorrect : {error}") from error

    def _store(self, profiles: dict[str, Profile], active: str) -> None:
        """Enregistre, puis adopte ces profils : un échec ne change rien."""
        content = {"active": active, "profiles": [asdict(p) for p in profiles.values()]}
        text = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
        draft = self.path.with_suffix(".tmp")
        try:
            draft.write_text(text, "utf-8")
            if os.geteuid() == 0:  # dans Docker : laisser le fichier à son propriétaire
                owner = self.path.parent.stat()
                os.chown(draft, owner.st_uid, owner.st_gid)
            draft.replace(self.path)
        except OSError as error:
            raise ValueError(f"Enregistrement impossible : {error.strerror}.") from error
        self.profiles, self.active = profiles, profiles[active]

    def select(self, name: object) -> None:
        if type(name) is not str or name not in self.profiles:
            raise ValueError("Ce profil n'existe plus.")
        self._store(self.profiles, name)

    def save(self, original: object, data: object) -> None:
        """Remplace le profil `original`, ou en crée un si `original` est None ; l'active."""
        profile = Profile.from_dict(data)
        if original is not None and (type(original) is not str or original not in self.profiles):
            raise ValueError("Ce profil n'existe plus.")
        taken = {name.casefold() for name in self.profiles if name != original}
        if profile.name.casefold() in taken:
            raise ValueError("Ce nom est déjà pris.")
        if original is None:
            profiles = [*self.profiles.values(), profile]
        else:
            profiles = [profile if p.name == original else p for p in self.profiles.values()]
        self._store({p.name: p for p in profiles}, profile.name)

    def delete(self, name: object) -> None:
        if type(name) is not str or name not in self.profiles:
            raise ValueError("Ce profil n'existe plus.")
        if len(self.profiles) == 1:
            raise ValueError("Il faut garder au moins un profil.")
        profiles = {key: p for key, p in self.profiles.items() if key != name}
        active = self.active.name if self.active.name != name else next(iter(profiles))
        self._store(profiles, active)
