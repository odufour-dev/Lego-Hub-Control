import json
from dataclasses import asdict
from pathlib import Path

import pytest

from car.profiles import Garage, Profile


def data(**changes):
    """Profil tel que l'envoie la page."""
    return json.loads(json.dumps(asdict(Profile()))) | changes


def test_le_fichier_du_projet_est_valide():
    garage = Garage(Path(__file__).parent.parent / "profils" / "voitures.json")
    assert garage.active.name in garage.profiles


def test_sans_fichier_profil_du_set_42239():
    garage = Garage()
    assert garage.active == Profile()
    assert garage.active.propulsion_power(30) == {0x32: -30, 0x33: -30}


def test_consignes_selon_le_montage():
    assert Profile(reversed=False, opposite=True).propulsion_power(30) == {0x32: 30, 0x33: -30}
    assert Profile(propulsion=(0x33,)).propulsion_power(30) == {0x33: -30}


def test_cree_modifie_choisit_et_supprime(profile_file):
    garage = Garage()
    garage.save(None, data(name="Été", propulsion=[0x33], speed_max=80))
    assert garage.active.name == "Été"
    garage.save("Été", data(name="Hiver", speed_max=40))
    garage.select("Batmobile")
    again = Garage()  # relu depuis le fichier
    assert list(again.profiles) == ["Batmobile", "Hiver"]
    assert again.profiles["Hiver"].speed_max == 40
    assert again.active == Profile()
    again.delete("Batmobile")
    assert Garage().active.name == "Hiver"
    assert [path.name for path in profile_file.parent.iterdir()] == [profile_file.name]


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""}, {"name": " a"}, {"name": "a" * 41}, {"name": 3},
        {"propulsion": []}, {"propulsion": [1, 2, 3]}, {"propulsion": [0x32, 0x32]},
        {"propulsion": [0x34]}, {"propulsion": "50"}, {"propulsion": [True]}, {"steering": 300},
        {"steering": None}, {"reversed": 1}, {"steer_limit": 101}, {"steer_half": 0},
        {"speed_min": 40}, {"speed_max": 101}, {"speed_min": -1}, {"speed_start": 30.5},
        {"lights_rear": [3]}, {"lights_front": [6]}, {"inconnu": 1},
    ],
)  # fmt: skip
def test_refuse_un_profil_incorrect(changes, profile_file):
    with pytest.raises(ValueError):
        Garage().save(None, data(**({"name": "Autre"} | changes)))
    assert not profile_file.exists()


def test_refuse_les_demandes_impossibles():
    garage = Garage()
    for attempt in (
        lambda: garage.save(None, data(name="batmobile")),
        lambda: garage.save("Absent", data(name="Autre")),
        lambda: garage.save([], data(name="Autre")),
        lambda: garage.save(None, None),
        lambda: garage.select("Absent"),
        lambda: garage.select([]),
        lambda: garage.delete("Absent"),
        lambda: garage.delete("Batmobile"),
    ):
        with pytest.raises(ValueError):
            attempt()
    assert garage.active == Profile()


@pytest.mark.parametrize("text", ["", "{}", "[]", '{"active": "A", "profiles": []}', '{"active": 1, "profiles": [{"name": ""}]}'])
def test_n_ecrase_jamais_un_fichier_abime(text, profile_file):
    profile_file.write_text(text)
    with pytest.raises(ValueError, match="voitures.json"):
        Garage()
    assert profile_file.read_text() == text


def test_enregistrement_impossible(profile_file):
    garage = Garage(profile_file.parent / "absent" / "voitures.json")
    with pytest.raises(ValueError, match="Enregistrement impossible"):
        garage.save("Batmobile", data(speed_max=60))
    assert garage.active == Profile()
