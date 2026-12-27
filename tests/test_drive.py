import asyncio
import os
import signal

import pytest

from car import drive
from car.profiles import SPEED_STEP, Profile

UP, DOWN, RIGHT, LEFT = b"\x1b[A", b"\x1b[B", b"\x1b[C", b"\x1b[D"
PROPULSION, STEERING, SPEED = Profile().propulsion, Profile().steering, Profile().speed_start
FORWARD = -SPEED  # le sens + de ses moteurs fait reculer


@pytest.fixture
def driving(hub, run):
    """Lance la conduite, puis le scénario une fois la direction centrée."""

    def play(scenario):
        async def both():
            task = asyncio.create_task(drive.main())
            while ("cible", -121) not in hub.motor_history(STEERING):
                assert not task.done(), "la conduite n'a pas démarré"
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.2)
            hub.history.clear()
            await scenario()
            return await asyncio.wait_for(task, 10)

        return run(both())

    return play


async def hold(keyboard, key):
    """Maintient une touche : une répétition tardive, puis des rapides."""
    keyboard(key)
    await asyncio.sleep(0.5)
    for _ in range(20):
        keyboard(key)
        await asyncio.sleep(0.04)


def test_avance_puis_s_arrete_au_relachement(hub, driving, keyboard):
    async def scenario():
        await hold(keyboard, UP)
        assert hub.motor_history(*PROPULSION) == [FORWARD, FORWARD]
        await asyncio.sleep(drive.REPEAT_HOLD + 0.1)
        assert hub.motor_history(*PROPULSION)[-2:] == [0, 0]
        keyboard(b"q")

    assert driving(scenario) == 0
    assert hub.stopped


def test_braquer_ne_relance_pas_les_moteurs(hub, driving, keyboard):
    async def scenario():
        # entre les deux délais : les moteurs viennent de se couper
        await hold(keyboard, UP)
        await asyncio.sleep((drive.REPEAT_HOLD + drive.FIRST_HOLD) / 2)
        hub.history.clear()
        keyboard(RIGHT)
        await asyncio.sleep(0.2)
        assert hub.motor_history(*PROPULSION) == []
        assert len(hub.motor_history(STEERING)) == 1
        keyboard(b"q")

    assert driving(scenario) == 0


def test_moteurs_couples_toujours_ensemble(hub, driving, keyboard):
    async def scenario():
        for key in (UP, b"+", DOWN, b" ", UP, LEFT, DOWN, b"q"):
            keyboard(key)
            await asyncio.sleep(0.3)

    assert driving(scenario) == 0
    first, second = (hub.motor_history(port) for port in PROPULSION)
    assert first == second
    faster = -(SPEED + SPEED_STEP)
    assert {FORWARD, -faster, 0} <= set(first)
    assert hub.stopped


def test_espace_arrete_tout_de_suite(hub, driving, keyboard):
    async def scenario():
        keyboard(UP)
        await asyncio.sleep(0.2)
        keyboard(b" ")
        await asyncio.sleep(0.1)
        assert hub.motor_history(*PROPULSION)[-2:] == [0, 0]
        keyboard(b"q")

    assert driving(scenario) == 0


def test_interruption_arrete_les_moteurs(hub, run, keyboard):
    async def interrupted():
        task = asyncio.create_task(drive.main())
        while ("cible", -121) not in hub.motor_history(STEERING):
            await asyncio.sleep(0.05)
        keyboard(UP)
        await asyncio.sleep(0.3)
        assert hub.motor_history(*PROPULSION)[-2:] == [FORWARD, FORWARD]
        os.kill(os.getpid(), signal.SIGTERM)
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 10)

    run(interrupted())
    assert hub.stopped
    assert not hub.connected
