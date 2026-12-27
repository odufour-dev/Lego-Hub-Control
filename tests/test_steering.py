import pytest

from car.profiles import Profile
from car.steering import Steering
from lego_hub.connection import connect


async def calibrate():
    steering = Steering(Profile())
    async with connect(steering.on_notify) as client:
        steering.client = client
        return await steering.calibrate(), steering


@pytest.mark.parametrize("deja_allume", [False, True])
def test_trouve_le_centre(hub, run, deja_allume):
    if deja_allume:  # issue #20 : le hub se tait si rien n'a bougé
        hub.told = dict(hub.positions)
    ok, steering = run(calibrate())
    assert ok
    assert (steering.center, steering.half) == (-121, 94)
    assert hub.stopped


@pytest.mark.parametrize("butees", [None, (-105, -95)])
def test_refuse_une_mesure_douteuse(hub, run, butees):
    hub.stops = butees
    ok, _ = run(calibrate())
    assert not ok
    assert hub.stopped


@pytest.mark.parametrize("vitesse, tremblement", [(1, 1), (1, 2), (0.4, 0), (0.4, 1)])
def test_trouve_les_butees_malgre_un_tremblement_ou_une_course_lente(hub, run, vitesse, tremblement):
    hub.steering_speed, hub.jitter = vitesse, tremblement
    ok, steering = run(calibrate())
    assert ok
    assert (steering.center, steering.half) == (-121, 94)
    assert hub.stopped


def test_echec_affiche_le_releve(hub, run, capsys):
    hub.stops = None
    assert not run(calibrate())[0]
    assert "Relevé" in capsys.readouterr().out
