import asyncio

import pytest
from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer, unused_port
from fake_hub import PORTS

from dashboard.server import SESSION, create_app
from lego_hub import connection


@pytest.fixture
def browse(hub):
    """Ouvre le tableau de bord et exécute un scénario, en temps réel."""

    def play(scenario):
        async def visit():
            port = unused_port()
            server = TestServer(create_app(port), host="127.0.0.1", port=port)
            async with TestClient(server) as browser:
                async with asyncio.timeout(10):
                    await scenario(browser)
            assert not hub.connected, "liaison restée ouverte après l'arrêt"

        asyncio.run(visit())

    return play


async def wait_for(page, status, ports=0):
    while True:
        state = await page.receive_json()
        if state["status"] == status and len(state["ports"]) == ports:
            return state


def test_sert_la_page(browse):
    async def scenario(browser):
        for path in ("/", "/static/app.js", "/static/telemetry.js", "/static/style.css"):
            assert (await browser.get(path)).status == 200

    browse(scenario)


def test_connexion_liste_des_ports_puis_deconnexion(hub, browse):
    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            await wait_for(page, "disconnected")
            await page.send_json({"action": "connect"})
            state = await wait_for(page, "connected", len(PORTS))
            assert {p["port"]: p["type"] for p in state["ports"]} == PORTS
            assert all(p["name"] for p in state["ports"])
            await page.send_json({"action": "disconnect"})
            await wait_for(page, "disconnected")
            assert not hub.connected
        assert not any(frame[2] == 0x81 for frame in hub.frames)

    browse(scenario)


async def wait_for_telemetry(page, **expected):
    while True:
        telemetry = (await page.receive_json())["telemetry"]
        if expected.items() <= telemetry.items():
            return telemetry


def test_telemetrie_en_direct(hub, browse):
    hub.sensors |= {0x37: (205,), 0x38: (477, -54, 889), 0x39: (1, -2, 3)}

    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            await page.send_json({"action": "connect"})
            await wait_for_telemetry(
                page,
                battery=64,
                temperature=20.5,
                acceleration=[0.477, -0.054, 0.889],
                tilt=[28, -3],
                gyroscope=[1, -2, 3],
            )
            hub.sensors[0x38] = (0, 0, -1000)
            await wait_for_telemetry(page, tilt=[0, 180])
            hub.link.drop()
            state = await wait_for(page, "lost")
            assert set(state["telemetry"].values()) == {None}
        assert not any(frame[2] == 0x81 for frame in hub.frames)

    browse(scenario)


def test_limite_le_debit(hub, browse):
    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            await page.send_json({"action": "connect"})
            await wait_for_telemetry(page, battery=64)
            hub.frames.clear()
            await asyncio.sleep(1)
        assert 15 <= len(hub.frames) <= 33  # 3 capteurs, 10 fois par seconde
        assert not hub.link.watched  # aucun envoi spontané demandé

    browse(scenario)


def test_deux_pages_partagent_une_liaison(hub, browse):
    async def scenario(browser):
        async with browser.ws_connect("/live") as one, browser.ws_connect("/live") as two:
            await one.send_json({"action": "connect"})
            await two.send_json({"action": "connect"})
            await wait_for(one, "connected", len(PORTS))
            await wait_for(two, "connected", len(PORTS))
            assert hub.connections == 1

    browse(scenario)


def test_signale_une_liaison_perdue_puis_se_reconnecte(hub, browse):
    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            await page.send_json({"action": "connect"})
            await wait_for(page, "connected", len(PORTS))
            hub.link.drop()
            await wait_for(page, "lost")
            await page.send_json({"action": "connect"})
            await wait_for(page, "connected", len(PORTS))

    browse(scenario)


def test_hub_introuvable(hub, browse, monkeypatch):
    monkeypatch.setattr(connection, "SCAN_TIMEOUT", 0.01)
    hub.visible = False

    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            await page.send_json({"action": "connect"})
            await wait_for(page, "not_found")

    browse(scenario)


def test_annule_une_recherche(hub, browse):
    hub.visible = False

    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            await page.send_json({"action": "connect"})
            await wait_for(page, "searching")
            await page.send_json({"action": "disconnect"})
            await wait_for(page, "disconnected")

    browse(scenario)


def test_ignore_un_message_invalide(browse):
    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            for text in ("", "[]", "{}", "3", '{"action": ["connect"]}'):
                await page.send_str(text)
            await page.send_json({"action": "connect"})
            await wait_for(page, "connected", len(PORTS))

    browse(scenario)


def test_refuse_les_autres_sites(browse):
    async def scenario(browser):
        for headers in ({"Origin": "http://exemple.fr"}, {"Host": "exemple.fr"}):
            with pytest.raises(WSServerHandshakeError) as refused:
                await browser.ws_connect("/live", headers=headers)
            assert refused.value.status == 403
        assert browser.app[SESSION].status == "disconnected"

    browse(scenario)
