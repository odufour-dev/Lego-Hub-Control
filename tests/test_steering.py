import pytest

from car.steering import Steering
from lego_hub.connection import connect


async def calibrate():
    steering = Steering()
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
