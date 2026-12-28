"""Accès par le Wi-Fi : rien sans le code, tout avec."""

import asyncio

import pytest
from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer, unused_port

from dashboard import server
from dashboard.access import qr_code
from dashboard.server import create_app

LAN_IP, CODE = "192.0.2.7", "le-bon-code"


@pytest.fixture
def visit():
    def play(scenario):
        async def opened():
            port = unused_port()
            app = create_app(port, lan_ip=LAN_IP, code=CODE)
            async with TestClient(TestServer(app, host="127.0.0.1", port=port)) as browser:
                async with asyncio.timeout(10):
                    await scenario(browser, f"{LAN_IP}:{port}")

        asyncio.run(opened())

    return play


async def refused(browser, path="/live", **options):
    with pytest.raises(WSServerHandshakeError) as error:
        await browser.ws_connect(path, **options)
    return error.value.status == 403


def test_rien_sans_le_bon_code(visit):
    async def scenario(browser, lan):
        local = f"127.0.0.1:{browser.port}"
        for host in (lan, local, f"localhost:{browser.port}"):  # « localhost » s'imite
            for path in ("/", "/pages", "/static/link.js", "/?code=faux", "/?code=", "/?code=%C3%A9"):
                answer = await browser.get(path, headers={"Host": host}, allow_redirects=False)
                assert answer.status == 403, (host, path)
                assert CODE not in await answer.text()
            assert await refused(browser, headers={"Host": host})
            assert await refused(browser, headers={"Host": host, "Cookie": "hub_code=faux"})

    visit(scenario)


def test_le_code_ouvre_les_pages_puis_disparait_de_l_adresse(visit):
    async def scenario(browser, lan):
        host = {"Host": lan}
        answer = await browser.get(f"/?code={CODE}", headers=host, allow_redirects=False)
        assert (answer.status, answer.headers["Location"]) == (303, "/")
        cookie = answer.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
        host["Cookie"] = cookie.split(";")[0]
        assert (await browser.get("/", headers=host)).status == 200
        async with browser.ws_connect("/live", headers=host | {"Origin": f"http://{lan}"}) as page:
            assert (await page.receive_json())["status"] == "disconnected"
        # le code ne dispense pas du contrôle des autres sites
        assert await refused(browser, headers=host | {"Origin": "http://exemple.fr"})
        assert await refused(browser, headers=host | {"Host": f"exemple.fr:{browser.port}"})

    visit(scenario)


def test_pas_de_redirection_vers_un_autre_site(visit):
    async def scenario(browser, lan):
        url = browser.make_url("/").with_path("//exemple.fr").with_query(code=CODE)
        answer = await browser.session.get(url, allow_redirects=False)
        assert answer.headers["Location"] == "/exemple.fr"

    visit(scenario)


def test_pas_d_acces_wifi_sans_code():
    with pytest.raises(ValueError):
        create_app(lan_ip=LAN_IP)


@pytest.mark.parametrize("lan_ip", [None, LAN_IP])
def test_lancement(monkeypatch, capsys, lan_ip):
    apps = []
    monkeypatch.setattr(server.web, "run_app", lambda app, **_: apps.append(app))
    monkeypatch.delenv("LAN_IP", raising=False)
    if lan_ip:
        monkeypatch.setenv("LAN_IP", lan_ip)
    server.main(phone_page="/voiture")
    server.main(phone_page="/voiture")
    sortie = capsys.readouterr().out
    if not lan_ip:
        assert "code" not in sortie
        return
    first, second = (app[server.CODE] for app in apps)
    assert first != second
    assert f"http://{LAN_IP}:8000/voiture?code={first}" in sortie


def test_qr_code_carre():
    lines = qr_code("http://192.0.2.7:8000/voiture?code=" + "x" * 22).split("\n")
    assert {line.count("▀") for line in lines} <= {2 * len(lines), 2 * len(lines) - 1}
