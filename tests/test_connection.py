import asyncio

from bleak.exc import BleakError

from lego_hub import connection


async def try_connect():
    async with connection.connect(lambda *_: None) as client:
        return client is not None


def test_reessaie_apres_chaque_type_d_echec(hub, run, capsys):
    hub.failures = [TimeoutError()]
    hub.refusals = [BleakError("refus")]
    assert run(try_connect())
    assert hub.connections == 3
    assert not hub.connected  # refermée à la sortie
    assert "Connexion 2/5 échouée" in capsys.readouterr().out


def test_abandonne_apres_toutes_les_tentatives(hub, run):
    hub.failures = [TimeoutError()] * 10
    assert not run(try_connect())
    assert hub.connections == connection.CONNECT_ATTEMPTS


def test_hub_introuvable(hub, run, capsys):
    hub.visible = False
    assert not run(try_connect())
    assert "Aucun hub LEGO trouvé" in capsys.readouterr().out


def test_masque_seulement_l_ecriture_abandonnee(hub, run, caplog):
    hub.failures = [TimeoutError()]

    async def leave_unread_errors():
        assert await try_connect()
        for error in (BrokenPipeError("masquée"), ValueError("visible")):
            asyncio.get_running_loop().create_future().set_exception(error)

    run(leave_unread_errors())
    assert "visible" in caplog.text
    assert "masquée" not in caplog.text
