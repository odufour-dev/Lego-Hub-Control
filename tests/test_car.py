"""Mode voiture : la session seule en temps simulé, puis la page servie."""

import asyncio
import json
from dataclasses import asdict

import pytest
from aiohttp.test_utils import TestClient, TestServer, unused_port
from fake_hub import PORTS, PROPULSION, STEERING
from page_files import page_files

from car.app import Car
from car.profiles import Profile
from car.server import APPS
from dashboard.app import ORDER_LIFETIME
from dashboard.server import create_app
from dashboard.session import Session

CENTER, RIGHT, LEFT = -121, -41, -201  # d'après les butées du hub simulé
SPEED, SPEED_MIN, SPEED_MAX = Profile().speed_start, Profile().speed_min, Profile().speed_max
PAGE = Car.page
FORWARD = -SPEED  # le sens + de ses moteurs fait reculer


@pytest.fixture
def car(hub, run):
    """Scénario avec une session connectée, calibrée par défaut."""

    def play(scenario, calibrate=True):
        async def connected():
            session = Session(lambda: None, APPS)
            open_page(session, PAGE)
            session.hub.start()
            try:
                await until(lambda: len(session.hub.ports) == len(PORTS))
                if calibrate:
                    await calibration(session)
                    hub.history.clear()
                await scenario(session)
            finally:
                await session.hub.stop()
            assert hub.stopped
            assert not hub.connected

        run(connected())

    return play


def wheels(session):
    return session.apps[PAGE].wheels


def open_page(session, page):
    session.handle({"action": "control", "page": page})


def motor(session, ports, power):
    session.handle({"action": "motor", "ports": ports, "power": power, "inverted": False})


async def until(condition):
    async with asyncio.timeout(20):
        while not condition():
            await asyncio.sleep(0.02)


async def calibration(session):
    session.handle({"action": "calibrate"})
    await until(lambda: wheels(session).state != "running")


async def drive(session, direction=0, steer=0, speed=SPEED, duration=0.1):
    """Maintient une touche : l'ordre est renouvelé pendant `duration`."""
    for _ in range(round(duration / 0.1)):
        session.handle({"action": "drive", "direction": direction, "steer": steer, "speed": speed})
        await asyncio.sleep(0.1)


def test_rien_ne_bouge_avant_la_calibration(hub, car):
    async def scenario(session):
        await drive(session, 1, 1)
        assert wheels(session).state == "needed"
        assert hub.history == []

    car(scenario, calibrate=False)


def test_calibration_sur_ordre_puis_roues_droites(hub, car):
    async def scenario(session):
        await calibration(session)
        await asyncio.sleep(1)
        assert wheels(session).state == "ready"
        assert hub.positions[STEERING] == CENTER
        assert hub.motor_history(*PROPULSION) == []

    car(scenario, calibrate=False)


def test_calibration_ratee_bloque_la_conduite(hub, car):
    hub.stops = None

    async def scenario(session):
        await calibration(session)
        assert wheels(session).state == "failed"
        hub.history.clear()
        await drive(session, 1)
        assert hub.history == []

    car(scenario, calibrate=False)


def test_propulsion_toujours_ensemble(hub, car):
    async def scenario(session):
        await drive(session, 1, duration=2 * ORDER_LIFETIME)
        await drive(session, -1, speed=SPEED_MAX)
        await drive(session, 0)
        first, second = (hub.motor_history(port) for port in PROPULSION)
        assert first == second == [FORWARD, SPEED_MAX, 0]

    car(scenario)


def test_page_figee_arrete_la_propulsion(hub, car):
    async def scenario(session):
        await drive(session, 1)
        await asyncio.sleep(ORDER_LIFETIME + 0.1)  # plus aucun ordre
        assert [hub.motor_history(port) for port in PROPULSION] == [[FORWARD, 0]] * 2

    car(scenario)


def test_braque_puis_redresse(hub, car):
    async def scenario(session):
        for steer, target in ((1, RIGHT), (-1, LEFT), (0, CENTER)):
            await drive(session, 0, steer)
            await asyncio.sleep(1)
            assert hub.positions[STEERING] == target
        assert hub.motor_history(*PROPULSION) == []

    car(scenario)


def test_braquage_progressif(hub, car):
    async def scenario(session):
        for steer in (0.25, 0.5, -0.5, 0):
            await drive(session, 0, steer)
            await asyncio.sleep(1)
            assert hub.positions[STEERING] == pytest.approx(CENTER + steer * (RIGHT - CENTER), abs=1)

    car(scenario)


def test_recalibrer_arrete_d_abord_la_voiture(hub, car):
    async def scenario(session):
        await drive(session, 1)
        session.handle({"action": "calibrate"})
        await drive(session, 1, duration=0.5)  # touche encore enfoncée
        assert wheels(session).state == "running"
        assert hub.motor_history(*PROPULSION) == [FORWARD, FORWARD, 0, 0]
        await until(lambda: wheels(session).state == "ready")

    car(scenario)


def test_deconnexion_pendant_la_calibration(hub, car):
    async def scenario(session):
        session.handle({"action": "calibrate"})
        await until(lambda: hub.powers[STEERING])
        await session.hub.stop()
        assert hub.motor_history(STEERING)[-1] == 0

    car(scenario, calibrate=False)


def test_deconnexion_en_roulant(hub, car):
    async def scenario(session):
        await drive(session, 1)
        await session.hub.stop()
        assert hub.motor_history(*PROPULSION) == [FORWARD, FORWARD, 0, 0]

    car(scenario)


def test_recalibrer_apres_une_liaison_perdue(hub, car):
    async def scenario(session):
        await drive(session, 1)
        hub.link.drop()
        await until(lambda: session.hub.status == "lost")
        session.hub.start()
        await until(lambda: len(session.hub.ports) == len(PORTS))
        hub.history.clear()
        await drive(session, 1)
        assert wheels(session).state == "needed"
        assert hub.history == []

    car(scenario)


def test_refuse_un_hub_sans_les_moteurs_de_la_voiture(hub, car):
    async def scenario(session):
        hub.link._reply(0x04, STEERING, 0)  # débranché
        session.handle({"action": "calibrate"})
        await asyncio.sleep(0.2)
        assert wheels(session).state == "needed"
        assert hub.history == []

    car(scenario, calibrate=False)


def test_refuse_les_ordres_invalides(hub, car):
    async def scenario(session):
        for direction, steer, speed in (
            (2, 0, SPEED), (0, -2, SPEED), (1, 0, SPEED_MAX + 1), (1, 0, SPEED_MIN - 1), (1, 0, -SPEED),
            (True, 0, SPEED), (1, "1", SPEED), (1, 0, None), (0.5, 0, SPEED), ([], 0, SPEED),
            (1, 1.05, SPEED), (1, float("nan"), SPEED), (1, float("inf"), SPEED), (1, True, SPEED), (1, 0, SPEED + 0.5),
        ):  # fmt: skip
            await drive(session, direction, steer, speed)
        # la commande moteur par moteur n'existe pas ici
        session.handle({"action": "motor", "ports": [0x32], "power": 25, "inverted": False})
        session.handle({})
        await asyncio.sleep(0.1)
        assert hub.history == []

    car(scenario)


def test_sert_sa_page_et_transmet_les_ordres(hub):
    async def visit():
        port = unused_port()
        server = TestServer(create_app(port, APPS), host="127.0.0.1", port=port)
        async with TestClient(server) as browser, asyncio.timeout(10):
            pages = await (await browser.get("/pages")).json()
            assert [page["path"] for page in pages] == ["/", PAGE]
            assert "<h1>Hub LEGO" in await (await browser.get("/")).text()
            assert ">Voiture</h1>" in await (await browser.get(PAGE)).text()
            files = {path.rpartition("/")[2] for path in await page_files(browser, PAGE)}
            assert {"car.js", "driving.js", "stick.js", "car.css", "link.js", "style.css"} <= files
            async with browser.ws_connect("/live") as page:
                await page.send_json({"action": "control", "page": PAGE})
                await page.send_json({"action": "connect"})
                while not (await page.receive_json())["car"]["present"]:
                    pass
                await page.send_json({"action": "calibrate"})
                while (await page.receive_json())["car"]["calibration"] != "running":
                    pass
        assert hub.stopped

    asyncio.run(visit())


async def manual(session):
    session.handle({"action": "manual"})
    await until(lambda: wheels(session).state == "manual")


async def nudge(session, steer, duration=0.1):
    for _ in range(round(duration / 0.1)):
        session.handle({"action": "nudge", "steer": steer})
        await asyncio.sleep(0.1)


@pytest.mark.parametrize("deja_allume", [False, True])
def test_calibration_a_la_main(hub, car, deja_allume):
    if deja_allume:
        hub.told = dict(hub.positions)

    async def scenario(session):
        await manual(session)
        assert not any(hub.powers.values())  # rien ne bouge sans appui
        await nudge(session, -1)
        await nudge(session, 0)
        center = hub.positions[STEERING]
        assert center < -100
        session.handle({"action": "center"})
        await until(lambda: wheels(session).state == "ready")
        await drive(session, 1, 1)
        await asyncio.sleep(1)
        assert hub.positions[STEERING] == min(center + 80, hub.stops[1])
        assert hub.motor_history(PROPULSION[0]) == [FORWARD, 0]

    car(scenario, calibrate=False)


def test_reglage_a_la_main_s_arrete_si_la_page_se_fige(hub, car):
    async def scenario(session):
        await manual(session)
        hub.history.clear()
        await nudge(session, 1)
        await asyncio.sleep(ORDER_LIFETIME + 0.1)
        assert hub.motor_history(STEERING) == [25, 0]

    car(scenario, calibrate=False)


def test_pas_de_conduite_ni_de_reglage_hors_de_leur_etape(hub, car):
    async def scenario(session):
        await nudge(session, 1)
        session.handle({"action": "center"})
        await manual(session)
        hub.history.clear()
        await drive(session, 1, 1)
        for steer in (2, True, "1", None, []):
            await nudge(session, steer)
        assert hub.history == []
        assert wheels(session).state == "manual"

    car(scenario, calibrate=False)


def test_calibration_a_la_main_apres_un_echec_puis_automatique(hub, car):
    stops, hub.stops = hub.stops, None

    async def scenario(session):
        await calibration(session)
        assert wheels(session).state == "failed"
        await manual(session)
        hub.stops = stops
        await nudge(session, -1)
        await calibration(session)  # touche encore enfoncée : l'appui est annulé
        assert wheels(session).state == "ready"
        assert wheels(session).steering.center == CENTER

    car(scenario, calibrate=False)


def test_changer_de_page_arrete_les_moteurs(hub, car):
    async def scenario(session):
        await drive(session, 1)
        open_page(session, "/")
        await drive(session, 1)  # la page voiture insiste
        assert [hub.motor_history(port) for port in PROPULSION] == [[FORWARD, 0]] * 2
        hub.history.clear()
        motor(session, [STEERING], 25)
        await asyncio.sleep(0.1)
        open_page(session, PAGE)
        motor(session, [STEERING], 25)  # le tableau de bord insiste
        await asyncio.sleep(0.1)
        assert hub.motor_history(STEERING) == [25, 0]
        assert hub.motor_history(*PROPULSION) == []

    car(scenario)


def test_reprendre_la_main_sans_changer_de_page_ne_coupe_rien(hub, car):
    async def scenario(session):
        await drive(session, 1)
        open_page(session, PAGE)
        open_page(session, "/inconnue")
        open_page(session, None)
        await drive(session, 1)
        assert hub.motor_history(PROPULSION[0]) == [FORWARD]

    car(scenario)


def test_calibration_gardee_et_roues_replacees(hub, car):
    async def scenario(session):
        open_page(session, "/")
        motor(session, [STEERING], 25)
        await asyncio.sleep(1)
        assert hub.positions[STEERING] != CENTER
        open_page(session, PAGE)
        await asyncio.sleep(0.5)
        assert wheels(session).state == "ready"
        assert hub.positions[STEERING] != CENTER  # ouvrir la page ne bouge rien
        await drive(session, 1)
        await asyncio.sleep(1)
        assert hub.positions[STEERING] == CENTER

    car(scenario)


def test_calibration_faite_meme_si_la_page_change_aussitot(hub, car):
    async def scenario(session):
        session.handle({"action": "calibrate"})
        open_page(session, "/")
        await until(lambda: wheels(session).state != "running")
        assert wheels(session).state == "ready"

    car(scenario)


def test_eclairage_juste_apres_un_aller_retour_pendant_la_calibration(hub, car):
    async def scenario(session):
        session.handle({"action": "calibrate"})
        await until(lambda: hub.powers[STEERING])
        open_page(session, "/")
        session.handle({"action": "lights", "leds": [0, 1], "intensity": 40})
        open_page(session, PAGE)
        await until(lambda: wheels(session).state == "ready")
        await asyncio.sleep(0.5)
        assert hub.lights == [0] * 6  # rien d'allumé sur la page voiture

    car(scenario)


def test_calibration_finie_avant_de_rendre_les_moteurs(hub, car):
    async def scenario(session):
        session.handle({"action": "calibrate"})
        await until(lambda: hub.powers[STEERING])
        open_page(session, "/")
        for port in (PROPULSION[0], STEERING):
            motor(session, [port], 50)
        await until(lambda: wheels(session).state == "ready")
        assert wheels(session).steering.center == CENTER
        assert hub.motor_history(*PROPULSION) == []
        hub.history.clear()
        motor(session, [PROPULSION[0]], 25)
        await asyncio.sleep(0.1)
        assert hub.motor_history(PROPULSION[0]) == [25]

    car(scenario, calibrate=False)


def lighting(session, **settings):
    session.handle({"action": "lighting", "settings": settings})


def test_phares_et_feux_arriere(hub, car):
    async def scenario(session):
        lighting(session, front=True, front_intensity=60)
        await asyncio.sleep(0.1)
        assert hub.lights == [60, 60, 60, 60, 0, 0]
        lighting(session, rear=True, front=False)
        await asyncio.sleep(0.1)
        assert hub.lights == [0, 0, 0, 0, 30, 30]

    car(scenario, calibrate=False)  # possible sans calibrer


@pytest.mark.parametrize("allumes, repos", [(False, 0), (True, 30)])
def test_feux_automatiques(hub, car, allumes, repos):
    async def scenario(session):
        lighting(session, rear=allumes)
        await drive(session, 1, duration=0.3)
        assert hub.lights[4:] == [repos] * 2  # en marche avant
        await drive(session, 0)
        assert hub.lights[4:] == [100] * 2  # à l'arrêt
        await asyncio.sleep(1)
        assert hub.lights[4:] == [repos] * 2
        await drive(session, -1, duration=2)
        assert hub.lights[4:] == [100] * 2  # en marche arrière
        await drive(session, 1)
        assert hub.lights[4:] == [repos] * 2  # repartie
        await asyncio.sleep(ORDER_LIFETIME + 0.1)  # page figée : l'arrêt est signalé
        assert hub.lights == [0] * 4 + [100] * 2

    car(scenario)


def test_feux_automatiques_coupes(hub, car):
    async def scenario(session):
        lighting(session, auto=False)
        await drive(session, -1)
        await drive(session, 0)
        assert hub.lights == [0] * 6

    car(scenario)


def test_quitter_la_page_eteint_le_signal_d_arret(hub, car):
    async def scenario(session):
        lighting(session, front=True)
        await drive(session, -1)
        open_page(session, "/")
        await asyncio.sleep(0.1)
        assert hub.lights == [100] * 4 + [0] * 2
        session.handle({"action": "lights", "leds": [0, 5], "intensity": 20})
        await asyncio.sleep(1)
        assert hub.lights == [20, 100, 100, 100, 0, 20]  # le tableau de bord décide
        open_page(session, PAGE)
        await asyncio.sleep(0.1)
        assert hub.lights == [100] * 4 + [0] * 2  # puis la voiture

    car(scenario)


def test_led_selon_le_profil(hub, car):
    async def scenario(session):
        lighting(session, front=True, rear=True)
        save_active(session, lights_front=[4], lights_rear=[0, 1])
        await asyncio.sleep(0.1)
        assert hub.lights == [30, 30, 0, 0, 100, 0]

    car(scenario)


def test_eclairage_retabli_apres_une_liaison_perdue(hub, car):
    async def scenario(session):
        lighting(session, front=True)
        await asyncio.sleep(0.1)
        hub.link.drop()
        await until(lambda: session.hub.status == "lost")
        hub.lights = [0, 0, 0, 0, 70, 0]
        session.hub.start()
        await until(lambda: len(session.hub.ports) == len(PORTS))
        await asyncio.sleep(0.1)
        assert hub.lights == [100] * 4 + [0] * 2

    car(scenario)


def test_refuse_les_reglages_de_lumiere_invalides(hub, car):
    async def scenario(session):
        before = dict(session.apps[PAGE].lighting.settings)
        for settings in (
            {"front": 1}, {"front_intensity": True}, {"front_intensity": 101}, {"rear_intensity": 0},
            {"rear_intensity": 50.5}, {"auto": None}, {"inconnu": True}, {"front": True, "rear": "oui"}, None, [],
        ):  # fmt: skip
            session.handle({"action": "lighting", "settings": settings})
        assert session.apps[PAGE].lighting.settings == before

    car(scenario)


def test_quitter_la_page_arrete_aussi_un_braquage(hub, car):
    async def scenario(session):
        await asyncio.sleep(1)  # roues revenues au centre
        await drive(session, 0, 1)  # le braquage complet dure plus longtemps
        open_page(session, "/")
        await asyncio.sleep(0.1)
        stopped = hub.positions[STEERING]
        assert CENTER < stopped < RIGHT
        await asyncio.sleep(1)
        assert hub.positions[STEERING] == stopped

    car(scenario)


def profile(**changes):
    return json.loads(json.dumps(asdict(Profile()))) | changes


def save(session, original=None, **changes):
    session.handle({"action": "save_profile", "id": 1, "name": original, "profile": profile(**changes)})
    return session.apps[PAGE].reply["error"]


def test_autre_profil_arrete_et_demande_une_calibration(hub, car):
    async def scenario(session):
        await drive(session, 1, 1)
        assert save(session, name="Autre", opposite=True, reversed=False) is None
        await drive(session, 1)  # touche encore enfoncée
        assert wheels(session).state == "needed"
        assert [hub.motor_history(port) for port in PROPULSION] == [[FORWARD, 0]] * 2
        await calibration(session)
        hub.history.clear()
        await drive(session, 1)
        assert [hub.motor_history(port) for port in PROPULSION] == [[SPEED], [-SPEED]]

    car(scenario)


def save_active(session, **changes):
    return save(session, "Batmobile", **changes)


def test_modifier_le_profil_actif_garde_la_calibration(hub, car):
    async def scenario(session):
        assert save_active(session, speed_max=100, steering_reversed=True) is None
        assert wheels(session).state == "ready"
        await drive(session, 1, 1, speed=100)
        await asyncio.sleep(1)
        assert hub.motor_history(PROPULSION[0]) == [-100, 0]
        assert hub.positions[STEERING] == LEFT  # gauche et droite échangées
        assert save_active(session, steer_half=60) is None
        assert wheels(session).state == "needed"

    car(scenario)


def test_changer_de_moteur_de_direction_relache_l_ancien(hub, car):
    async def scenario(session):
        await asyncio.sleep(1)
        await drive(session, 0, 1)
        assert save_active(session, propulsion=[0x33], steering=0x32) is None
        await asyncio.sleep(0.1)
        stopped = hub.positions[STEERING]
        await asyncio.sleep(1)
        assert hub.positions[STEERING] == stopped != RIGHT

    car(scenario)


def test_profil_refuse_ne_change_rien(hub, car):
    async def scenario(session):
        await drive(session, 1)
        assert "déjà pris" in save(session)
        assert "rôle" in save_active(session, steering=0x32)
        await drive(session, 1)
        assert wheels(session).state == "ready"
        assert hub.motor_history(PROPULSION[0]) == [FORWARD]

    car(scenario)


def test_pas_de_changement_de_profil_pendant_la_calibration(car):
    async def scenario(session):
        session.handle({"action": "calibrate"})
        assert "calibration" in save_active(session, steering=0x32, propulsion=[0x33])
        await until(lambda: wheels(session).state == "ready")

    car(scenario, calibrate=False)
