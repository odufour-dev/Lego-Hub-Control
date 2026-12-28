import asyncio
import re

import pytest
from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer, unused_port
from fake_hub import PORTS, PROPULSION, STEERING

from dashboard.server import SESSION, create_app
from dashboard.session import MAX_POWER, ORDER_LIFETIME
from lego_hub import connection
from lego_hub.protocol import LIGHTS_MAP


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
        for path in ("/", "/static/link.js", "/static/app.js", "/static/lights.js", "/static/telemetry.js", "/static/controls.js", "/static/lights.js", "/static/style.css"):
            assert (await browser.get(path)).status == 200
        # la page vérifie ainsi que le serveur répond, avant de rouvrir la liaison
        assert (await browser.head("/")).status == 200

    browse(scenario)


def test_le_navigateur_reverifie_chaque_fichier(browse):
    """Sinon un téléphone garde l'ancien code de la page après une mise à jour."""

    async def scenario(browser):
        for path in ("/", "/pages", "/static/link.js"):
            answer = await browser.get(path)
            assert answer.headers["Cache-Control"] == "no-cache", path

    browse(scenario)


def test_les_fichiers_changent_d_adresse_a_chaque_lancement(browse):
    """Un navigateur peut encore détenir d'anciens fichiers, sans les revérifier."""
    seen = []

    async def scenario(browser):
        links = re.findall(r'(?:src|href)="(/[^"]*static/[^"]*)"', await (await browser.get("/")).text())
        assert len(links) > 3
        for link in links:
            assert "?v=" in link
            assert (await browser.get(link)).status == 200
        seen.append(set(links))

    browse(scenario)
    browse(scenario)
    assert not seen[0] & seen[1]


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


@pytest.fixture
def command(hub, browse):
    """Scénario avec une page déjà connectée au hub."""

    def play(scenario):
        async def connected(browser):
            async with browser.ws_connect("/live") as page:
                await page.send_json({"action": "connect"})
                await wait_for(page, "connected", len(PORTS))
                await scenario(page)

        browse(connected)

    return play


async def turn(page, ports, power, duration=0.0, inverted=False):
    """Maintient un bouton : l'ordre est renouvelé pendant `duration`."""
    ports = [ports] if isinstance(ports, int) else ports
    clock = asyncio.get_running_loop().time
    end = clock() + duration
    while True:
        await page.send_json(
            {"action": "motor", "ports": ports, "power": power, "inverted": inverted}
        )
        await asyncio.sleep(0.1)
        if clock() >= end:
            return


def test_moteur_tourne_tant_que_l_ordre_est_renouvele(hub, command):
    async def scenario(page):
        await turn(page, STEERING, -25, duration=2 * ORDER_LIFETIME)
        assert hub.motor_history(STEERING) == [-25]
        await turn(page, STEERING, 0)
        assert hub.motor_history(STEERING) == [-25, 0]

    command(scenario)


def test_page_figee_arrete_le_moteur(hub, command):
    async def scenario(page):
        await turn(page, STEERING, 25)
        await asyncio.sleep(ORDER_LIFETIME + 0.1)  # plus aucun ordre
        assert hub.motor_history(STEERING) == [25, 0]

    command(scenario)


def test_page_fermee_arrete_le_moteur(hub, browse):
    async def scenario(browser):
        async with browser.ws_connect("/live") as page:
            await page.send_json({"action": "connect"})
            await wait_for(page, "connected", len(PORTS))
            await turn(page, STEERING, 25)
        await asyncio.sleep(ORDER_LIFETIME + 0.1)
        assert hub.connected
        assert hub.motor_history(STEERING) == [25, 0]

    browse(scenario)


async def couple(page, ports=PROPULSION, opposite=False):
    await page.send_json({"action": "couple", "ports": ports, "opposite": opposite})
    await wait_for_motors(page, [*ports])


async def wait_for_motors(page, *groups):
    """Attend que ces groupes de ports aient chacun leur panneau."""
    while True:
        motors = (await page.receive_json())["motors"]
        if all(list(group) in [motor["ports"] for motor in motors] for group in groups):
            return motors


def test_un_panneau_par_moteur_au_depart(command):
    async def scenario(page):
        motors = await wait_for_motors(page, [0x32], [0x33], [STEERING])
        assert len(motors) == 3

    command(scenario)


@pytest.mark.parametrize("opposite, second", [(False, [100, 0]), (True, [-100, 0])])
def test_moteurs_couples(hub, command, opposite, second):
    async def scenario(page):
        await couple(page, opposite=opposite)
        await turn(page, PROPULSION, 100)
        await asyncio.sleep(ORDER_LIFETIME + 0.1)
        assert hub.motor_history(PROPULSION[0]) == [100, 0]
        assert hub.motor_history(PROPULSION[1]) == second

    command(scenario)


def test_decoupler_arrete_puis_separe(hub, command):
    async def scenario(page):
        await couple(page)
        await turn(page, PROPULSION, 25)
        await page.send_json({"action": "uncouple", "port": PROPULSION[1]})
        await wait_for_motors(page, [0x32], [0x33])
        await asyncio.sleep(0.1)  # bien avant l'échéance de l'ordre
        assert [hub.motor_history(p) for p in PROPULSION] == [[25, 0], [25, 0]]
        await turn(page, PROPULSION[1], 25)
        assert hub.motor_history(PROPULSION[0]) == [25, 0]

    command(scenario)


@pytest.mark.parametrize("couples", [True, False])
def test_ignore_un_ordre_donne_avant_un_changement_de_couplage(hub, command, couples):
    async def scenario(page):
        if couples:
            await couple(page)
        await turn(page, PROPULSION if couples else PROPULSION[0], 25)
        # l'ordre part avant que la page n'ait appris le changement
        change = {"action": "uncouple", "port": PROPULSION[0]} if couples else {
            "action": "couple", "ports": PROPULSION, "opposite": False
        }  # fmt: skip
        await page.send_json(change)
        await turn(page, PROPULSION if couples else PROPULSION[0], 25)
        assert hub.motor_history(PROPULSION[0]) == [25, 0]
        assert hub.motor_history(PROPULSION[1]) == ([25, 0] if couples else [])

    command(scenario)


def test_coupler_arrete_un_moteur_lance(hub, command):
    async def scenario(page):
        await turn(page, PROPULSION[0], 25)
        await couple(page)
        await asyncio.sleep(0.1)
        assert hub.motor_history(*PROPULSION) == [25, 0]

    command(scenario)


def test_couplage_garde_apres_une_liaison_perdue(hub, command):
    async def scenario(page):
        await couple(page)
        hub.link.drop()
        await wait_for(page, "lost")
        await page.send_json({"action": "connect"})
        await wait_for_motors(page, PROPULSION, [STEERING])

    command(scenario)


def test_ne_fait_pas_tourner_un_moteur_sans_son_partenaire(hub, command):
    async def scenario(page):
        await couple(page)
        hub.link._reply(0x04, PROPULSION[1], 0)  # débranché
        while (await wait_for_motors(page, PROPULSION))[0]["ready"]:
            pass
        await turn(page, PROPULSION, 25)
        assert hub.history == []

    command(scenario)


def test_refuse_les_couplages_invalides(command):
    async def scenario(page):
        await couple(page)
        for ports, opposite in (
            ([0x33, 0x34], False), ([0x34, 0x34], False), ([0x34, 0x3F], False),
            ([0x34], False), (None, False), (["a", []], False), ([0x34, 0x99], None),
        ):  # fmt: skip
            await page.send_json({"action": "couple", "ports": ports, "opposite": opposite})
        for port in (STEERING, None, [], True):
            await page.send_json({"action": "uncouple", "port": port})
        await asyncio.sleep(0.2)
        await page.send_json({"action": "led", "color": 3})
        while (state := await page.receive_json())["led"] != {"color": 3}:
            pass
        assert [motor["ports"] for motor in state["motors"]] == [[0x32, 0x33], [0x34]]

    command(scenario)


def test_deconnexion_arrete_les_moteurs_avant_de_couper(hub, command):
    async def scenario(page):
        await couple(page)
        await turn(page, PROPULSION, 25)
        await page.send_json({"action": "disconnect"})
        await wait_for(page, "disconnected")
        assert [hub.motor_history(p) for p in PROPULSION] == [[25, 0], [25, 0]]

    command(scenario)


def test_arret_du_serveur_arrete_les_moteurs(hub, command):
    async def scenario(page):
        await turn(page, PROPULSION[0], 25)
        assert not hub.stopped

    command(scenario)
    assert hub.stopped


def test_erreur_de_lecture_arrete_les_moteurs(hub, command, monkeypatch):
    async def scenario(page):
        await turn(page, STEERING, 25)
        write = hub.link.write_gatt_char

        async def broken(characteristic, data, response):
            if data[2] == 0x21:
                raise ValueError("lecture ratée")
            await write(characteristic, data, response)

        monkeypatch.setattr(hub.link, "write_gatt_char", broken)
        await wait_for(page, "failed")
        assert hub.motor_history(STEERING) == [25, 0]

    command(scenario)


def test_un_ordre_ne_survit_pas_a_la_liaison(hub, command):
    async def scenario(page):
        await turn(page, STEERING, 25)
        hub.link.drop()
        await wait_for(page, "lost")
        hub.history.clear()
        await page.send_json({"action": "connect"})
        await wait_for(page, "connected", len(PORTS))
        await asyncio.sleep(0.2)
        assert hub.history == []

    command(scenario)


def test_refuse_les_ordres_invalides(hub, command):
    async def scenario(page):
        for ports, power in (
            ([STEERING], MAX_POWER + 1), ([STEERING], -MAX_POWER - 1), ([STEERING], "25"),
            ([STEERING], 2.5), ([STEERING], True), ([STEERING], None),
            ([0x3F], 25), ([0x99], 25), ([], 25), (None, 25), ([[]], 25), (STEERING, 25),
            (PROPULSION, 25),
        ):  # fmt: skip
            await page.send_json(
                {"action": "motor", "ports": ports, "power": power, "inverted": False}
            )
        await turn(page, STEERING, 25, inverted=None)
        for color in (-1, 11, "9", True, None, []):
            await page.send_json({"action": "led", "color": color})
        await asyncio.sleep(0.2)
        assert not any(frame[2] == 0x81 for frame in hub.frames)

    command(scenario)


def test_couleur_de_la_led(hub, command):
    async def scenario(page):
        await page.send_json({"action": "led", "color": 9})
        while (await page.receive_json())["led"] != {"color": 9}:
            pass
        assert bytes.fromhex("0800813f11510009") in hub.frames

    command(scenario)


async def invert(page, ports, inverted=True):
    await page.send_json({"action": "invert", "ports": ports, "inverted": inverted})
    while True:
        for motor in (await page.receive_json())["motors"]:
            if motor["ports"] == ports and motor["inverted"] is inverted:
                return


def test_inverse_un_moteur_puis_le_retablit(hub, command):
    async def scenario(page):
        await invert(page, [STEERING])
        await turn(page, STEERING, 25, inverted=True)
        await turn(page, STEERING, 0, inverted=True)
        await turn(page, PROPULSION[0], 25)  # les autres ne changent pas
        await invert(page, [STEERING], False)
        await turn(page, STEERING, 25)
        assert hub.motor_history(STEERING) == [-25, 0, 25]
        assert hub.motor_history(PROPULSION[0]) == [25]

    command(scenario)


@pytest.mark.parametrize("opposite, second", [(False, -25), (True, 25)])
def test_inverse_deux_moteurs_couples(hub, command, opposite, second):
    async def scenario(page):
        await couple(page, opposite=opposite)
        await invert(page, [*PROPULSION])
        await turn(page, PROPULSION, 25, inverted=True)
        assert [hub.motor_history(p) for p in PROPULSION] == [[-25], [second]]

    command(scenario)


def test_inverser_arrete_et_ignore_les_ordres_anterieurs(hub, command):
    async def scenario(page):
        await turn(page, STEERING, 25)
        await page.send_json({"action": "invert", "ports": [STEERING], "inverted": True})
        await turn(page, STEERING, 25)  # la page ne sait pas encore
        assert hub.motor_history(STEERING) == [25, 0]

    command(scenario)


def test_coupler_ou_decoupler_annule_l_inversion(command):
    async def scenario(page):
        await invert(page, [PROPULSION[1]])
        await couple(page)
        await invert(page, [*PROPULSION])
        await page.send_json({"action": "uncouple", "port": PROPULSION[0]})
        motors = await wait_for_motors(page, [0x32], [0x33])
        assert not any(motor["inverted"] for motor in motors)

    command(scenario)


def test_inversion_gardee_apres_une_liaison_perdue(hub, command):
    async def scenario(page):
        await invert(page, [STEERING])
        hub.link.drop()
        await wait_for(page, "lost")
        await page.send_json({"action": "connect"})
        motors = await wait_for_motors(page, [STEERING])
        assert [m["inverted"] for m in motors if m["ports"] == [STEERING]] == [True]

    command(scenario)


def test_refuse_les_inversions_invalides(command):
    async def scenario(page):
        for ports, inverted in (
            ([STEERING], 1), ([STEERING], None), ([0x3F], True), ([], True),
            (STEERING, True), ([[]], True), (PROPULSION, True),
        ):  # fmt: skip
            await page.send_json({"action": "invert", "ports": ports, "inverted": inverted})
        await page.send_json({"action": "led", "color": 3})
        while (state := await page.receive_json())["led"] != {"color": 3}:
            pass
        assert not any(motor["inverted"] for motor in state["motors"])

    command(scenario)


async def light(page, leds, intensity):
    """Règle des LED, et attend l'état annoncé par le serveur."""
    await page.send_json({"action": "lights", "leds": leds, "intensity": intensity})
    while True:
        rows = (await page.receive_json())["lights"]
        state = {led["led"]: led["intensity"] for row in rows for led in row["leds"]}
        if all(state[led] == intensity for led in leds):
            return state


def test_six_led_reglees_separement(hub, command):
    async def scenario(page):
        await light(page, [0, 1, 2, 3, 4, 5], 100)
        await light(page, [3], 20)
        state = await light(page, [4, 5], 0)
        assert state == {0: 100, 1: 100, 2: 100, 3: 20, 4: 0, 5: 0}
        assert hub.lights == [100, 100, 100, 20, 0, 0]

    command(scenario)


def test_reglages_simultanes_de_led_differentes(hub, command):
    async def scenario(page):
        for led in range(6):
            await page.send_json({"action": "lights", "leds": [led], "intensity": led * 10})
        await asyncio.sleep(0.2)
        assert hub.lights == [0, 10, 20, 30, 40, 50]

    command(scenario)


def test_disposition_des_led(command):
    """La carte place chacune des 6 LED une seule fois."""
    assert sorted(led for row in LIGHTS_MAP.values() for led in row) == list(range(6))

    async def scenario(page):
        rows = (await wait_for_lights(page))["lights"]
        assert {row["name"]: tuple(led["led"] for led in row["leds"]) for row in rows} == LIGHTS_MAP

    command(scenario)


async def wait_for_lights(page):
    while not (state := await page.receive_json())["lights"]:
        pass
    return state


def test_refuse_les_reglages_de_led_invalides(hub, command):
    async def scenario(page):
        for leds, intensity in (
            ([6], 50), ([-1], 50), ([0, 9], 50), (["0"], 50), ([True], 50), (0, 50), (None, 50),
            ([0], 101), ([0], -1), ([0], "50"), ([0], 1.5), ([0], True), ([0], None), ([], 50),
        ):  # fmt: skip
            await page.send_json({"action": "lights", "leds": leds, "intensity": intensity})
        await asyncio.sleep(0.2)
        assert not any(frame[2] == 0x81 for frame in hub.frames)

    command(scenario)
