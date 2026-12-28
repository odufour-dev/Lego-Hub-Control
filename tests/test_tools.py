import asyncio
import re

import pytest

from tools import info, motors, ports, sensors, steering
from tools import range as out_of_range


def test_info(hub, run, capsys):
    assert run(info.main()) == 0
    sortie = capsys.readouterr().out
    assert "Firmware : 1.8.02.0000" in sortie
    assert "Batterie : 64 %" in sortie
    assert [f[7] for f in hub.frames if f[2] == 0x81] == list(info.COLORS.values())


def test_ports_ne_commande_rien(hub, run, capsys):
    assert run(ports.main()) == 0
    assert "POWER" in capsys.readouterr().out
    assert not any(frame[2] == 0x81 for frame in hub.frames)


def test_moteurs_un_par_un_puis_arret(hub, run, capsys):
    hub.told = dict(hub.positions)
    assert run(motors.main()) == 0
    assert "None" not in capsys.readouterr().out
    assert [p for _, p, value in hub.history if value] == list(motors.MOTORS)
    assert hub.stopped


def test_direction(hub, run):
    assert run(steering.main()) == 0
    assert hub.positions[0x34] == -121
    assert hub.stopped


def test_capteurs_ne_commande_rien(hub, run, capsys):
    hub.sensors[0x38] = (475, -56, 889)
    assert run(sensors.main()) == 0
    sortie = capsys.readouterr().out
    assert "0x37 (250,)" in sortie
    assert "0x38 (475, -56, 889)" in sortie
    assert not any(frame[2] == 0x81 for frame in hub.frames)


async def leave(hub, delay, then=lambda: None):
    """Lance la mesure, et sort de portée au bout de 5 s."""
    measure = asyncio.create_task(out_of_range.main())
    while not any(hub.powers.values()):
        await asyncio.sleep(0.1)
    await asyncio.sleep(5)
    await hub.link.go_out_of_range(delay)
    then()
    return await measure


@pytest.mark.parametrize("delay", [0.4, 3.0])
def test_delai_d_arret_hors_de_portee(hub, run, capsys, delay):
    assert run(leave(hub, delay)) == 0
    measured = re.search(r"ont tourné environ ([\d.]+) s", capsys.readouterr().out)
    assert float(measured[1]) == pytest.approx(delay, abs=2 * out_of_range.PERIOD)
    first, second = (hub.motor_history(port) for port in (0x32, 0x33))
    assert first == second == [-out_of_range.POWER, 0]


def test_bluetooth_du_pc_coupe_puis_retabli(hub, run, capsys):
    assert run(leave(hub, 0.4, then=lambda: setattr(hub, "no_adapter", 3))) == 0
    assert capsys.readouterr().out.count("Bluetooth indisponible") == 3


def test_hub_eteint_hors_de_portee(hub, run, capsys):
    assert run(leave(hub, 0.4, then=lambda: hub.positions.update({0x32: 0}))) == 1
    assert "perdu sa position" in capsys.readouterr().out


def test_liaison_qui_tient_arrete_les_roues(hub, run, capsys):
    assert run(out_of_range.main()) == 1
    assert "rien à mesurer" in capsys.readouterr().out
    assert hub.stopped
    assert hub.motor_history(0x32) == hub.motor_history(0x33)
