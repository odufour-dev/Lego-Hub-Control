"""Accès des téléphones : fermé au départ, ouvert depuis le PC, protégé par un code."""

import asyncio
from urllib.parse import urlsplit

import pytest
from aiohttp import ClientSession, WSMsgType, WSServerHandshakeError, web
from aiohttp.test_utils import TestClient, TestServer, unused_port
from fake_hub import PORTS

from dashboard import server
from dashboard.access import PhoneAccess
from dashboard.server import create_app
from dashboard.session import ORDER_LIFETIME

LAN_IP = "192.0.2.7"


class Phone:
    """Un appareil du Wi-Fi : il arrive par l'autre entrée, et dit l'adresse qu'il veut."""

    def __init__(self, http, entry, host):
        self.http, self.url, self.headers = http, f"http://127.0.0.1:{entry}", {"Host": host}

    def request(self, path="/", method="GET", **headers):
        return self.http.request(method, self.url + path, headers=self.headers | headers, allow_redirects=False)

    def live(self, **headers):
        return self.http.ws_connect(self.url + "/live", headers=self.headers | headers)

    async def scan(self, link):
        """Ouvre le lien du QR code et garde le cookie reçu."""
        parts = urlsplit(link)
        assert parts.netloc == self.headers["Host"]
        answer = await self.request(f"{parts.path}?{parts.query}")
        assert (answer.status, answer.headers["Location"]) == (303, parts.path)
        cookie = answer.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
        self.headers["Cookie"] = cookie.split(";")[0]

    async def refused(self, path="/", **headers):
        answer = await self.request(path, **headers)
        with pytest.raises(WSServerHandshakeError) as error:
            await self.live(**headers)
        return answer.status == error.value.status == 403


@pytest.fixture
def visit(hub):
    """Scénario avec le navigateur du PC et un téléphone."""

    def play(scenario, network=True):
        async def opened():
            port, entry = unused_port(), unused_port()
            access = PhoneAccess(LAN_IP, port) if network else None
            local = TestServer(create_app(port, phone=access), host="127.0.0.1", port=port)
            async with TestClient(local) as pc, ClientSession() as http:
                await web.TCPSite(local.runner, "127.0.0.1", entry).start()
                async with asyncio.timeout(10):
                    await scenario(pc, Phone(http, entry, f"{LAN_IP}:{port}"))

        asyncio.run(opened())

    return play


async def access(pc, wanted):
    answer = await pc.post("/phone", json={"open": wanted})
    assert answer.status == 200
    return await answer.json()


def test_ferme_au_lancement(visit):
    async def scenario(pc, phone):
        assert (await pc.get("/")).status == 200  # sans code sur le PC
        assert await (await pc.get("/phone")).json() == {"available": True, "open": False}
        for path in ("/", "/pages", "/phone", "/static/link.js", "/?code=", "/?code=None"):
            assert await phone.refused(path, Cookie="hub_code=None")

    visit(scenario)


def test_le_lien_ouvre_l_acces(visit):
    async def scenario(pc, phone):
        state = await access(pc, True)
        assert state["qr"].startswith("data:image/svg+xml")
        assert await access(pc, True) == state  # rouvrir la fenêtre garde le même lien
        for path in ("/", "/?code=faux", "/?code=%C3%A9"):
            assert await phone.refused(path, Cookie="hub_code=faux")
        await phone.scan(state["link"])
        assert (await phone.request("/")).status == 200
        async with phone.live(Origin=f"http://{phone.headers['Host']}") as page:
            assert (await page.receive_json())["status"] == "disconnected"

    visit(scenario)


def test_un_telephone_ne_se_fait_pas_passer_pour_le_pc(visit):
    async def scenario(pc, phone):
        for opened in (False, True):
            await access(pc, opened)
            for name in ("localhost", "127.0.0.1"):
                assert await phone.refused("/phone", Host=f"{name}:{pc.port}")
        await phone.scan((await access(pc, True))["link"])
        # même avec le bon code : ni autre adresse, ni autre site
        assert await phone.refused(Host=f"localhost:{pc.port}")
        assert await phone.refused(Origin="http://exemple.fr")
        # et il ne voit ni ne change l'accès
        assert await (await phone.request("/phone")).json() == {"available": False, "open": False}
        assert (await phone.request("/phone", "POST")).status == 403

    visit(scenario)


def test_couper_l_acces_deconnecte_et_change_le_code(hub, visit):
    async def scenario(pc, phone):
        first = (await access(pc, True))["link"]
        await phone.scan(first)
        async with phone.live() as page, pc.ws_connect("/live") as screen:
            await page.send_json({"action": "connect"})
            while len((await page.receive_json())["ports"]) < len(PORTS):
                pass
            order = {"action": "motor", "ports": [0x32], "power": 25, "inverted": False}
            await page.send_json(order)
            while not hub.powers[0x32]:
                await asyncio.sleep(0.01)
            cut = asyncio.create_task(access(pc, False))
            while (await page.receive()).type != WSMsgType.CLOSE:
                pass
            assert await cut == {"available": True, "open": False}
            await asyncio.sleep(ORDER_LIFETIME + 0.1)
            assert hub.powers[0x32] == 0
            assert hub.connected  # le PC garde la liaison
            assert not screen.closed
        assert await phone.refused()
        second = (await access(pc, True))["link"]
        assert second != first
        assert await phone.refused("/?" + urlsplit(first).query)
        await phone.scan(second)

    visit(scenario)


def test_refuse_les_demandes_invalides_ou_d_un_autre_site(visit):
    async def scenario(pc, phone):
        for body in ("", "[]", "{}", '{"open": 1}', '"open"'):
            assert (await pc.post("/phone", data=body)).status == 400
        answer = await pc.post("/phone", json={"open": True}, headers={"Origin": "http://exemple.fr"})
        assert answer.status == 403
        assert not (await (await pc.get("/phone")).json())["open"]

    visit(scenario)


def test_sans_reseau(visit):
    async def scenario(pc, phone):
        assert await (await pc.get("/phone")).json() == {"available": False, "open": False}
        assert (await pc.post("/phone", json={"open": True})).status == 403
        assert await phone.refused()

    visit(scenario, network=False)


@pytest.mark.parametrize("lan_ip, entries", [("", [8000]), (LAN_IP, [8000, 8001])])
def test_lancement(monkeypatch, lan_ip, entries):
    opened, apps = [], []
    monkeypatch.setattr(server.socket, "create_server", lambda address: opened.append(address[1]))
    monkeypatch.setattr(server.web, "run_app", lambda app, **_: apps.append(app))
    monkeypatch.setenv("LAN_IP", lan_ip)
    server.main(phone_page="/voiture")
    assert opened == entries
    phone = apps[0][server.PHONE]
    if lan_ip:
        assert phone.code is None
        phone.open()
        assert phone.state()["link"].startswith(f"http://{LAN_IP}:8000/voiture?code=")
    else:
        assert phone is None
