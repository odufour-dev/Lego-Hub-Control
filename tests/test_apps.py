"""Interface des applications : une application minimale, à côté du tableau de bord."""

import asyncio
from pathlib import Path

from fake_hub import PORTS, PROPULSION

from dashboard.app import ORDER_LIFETIME, App, clock, deadline
from dashboard.board import Board
from dashboard.session import Session

MOTOR = PROPULSION[0]


class Turn(App):
    """Proche de l'exemple de docs/architecture.md, avec une manœuvre en plus."""

    page = "/tourner"
    title = "Tourner"
    static = Path("inutile/static")
    manoeuvre = False

    def enter(self):
        self.until = 0.0

    reset = enter

    @property
    def busy(self):
        return self.manoeuvre

    def handle(self, order):
        if order.get("action") == "turn":
            self.until = deadline()
            self.hub.wake()

    async def apply(self):
        await self.hub.set_power(MOTOR, 25 if self.manoeuvre or clock() < self.until else 0)


def play(run, hub, scenario):
    async def connected():
        session = Session(lambda: None, (Board, Turn))
        session.hub.start()
        try:
            async with asyncio.timeout(20):
                while len(session.hub.ports) < len(PORTS):
                    await asyncio.sleep(0.02)
            await scenario(session)
        finally:
            await session.hub.stop()
        assert hub.stopped

    run(connected())


async def give(session, page):
    session.handle({"action": "control", "page": page})
    await asyncio.sleep(0.1)


def motor(session, power):
    session.handle({"action": "motor", "ports": [MOTOR], "power": power, "inverted": False})


def test_seule_l_application_qui_a_la_main_commande(hub, run):
    async def scenario(session):
        session.handle({"action": "turn"})
        await asyncio.sleep(0.1)
        assert hub.motor_history(MOTOR) == []
        await give(session, Turn.page)
        motor(session, 50)
        await asyncio.sleep(0.1)
        assert hub.motor_history(MOTOR) == []
        session.handle({"action": "turn"})
        await asyncio.sleep(0.1)
        assert hub.motor_history(MOTOR) == [25]
        await asyncio.sleep(ORDER_LIFETIME)
        assert hub.motor_history(MOTOR) == [25, 0]

    play(run, hub, scenario)


def test_changer_de_page_arrete_et_rien_ne_repart(hub, run):
    async def scenario(session):
        motor(session, 50)
        await asyncio.sleep(0.1)
        await give(session, Turn.page)
        assert hub.motor_history(MOTOR) == [50, 0]
        session.handle({"action": "turn"})
        await asyncio.sleep(0.1)
        await give(session, "/")  # avant l'échéance de l'ordre
        await give(session, Turn.page)
        assert hub.motor_history(MOTOR) == [50, 0, 25, 0]

    play(run, hub, scenario)


def test_page_inconnue_ou_invalide_ignoree(hub, run):
    async def scenario(session):
        for page in ("/inconnue", None, [], {}, 1):
            await give(session, page)
            assert type(session.active) is Board

    play(run, hub, scenario)


def test_une_manoeuvre_bloque_les_moteurs_mais_pas_les_led(hub, run):
    async def scenario(session):
        turn = session.apps[Turn.page]
        await give(session, Turn.page)
        turn.manoeuvre = True
        await give(session, "/")
        motor(session, 50)
        session.handle({"action": "led", "color": 9})
        await asyncio.sleep(0.1)
        assert 50 not in hub.motor_history(MOTOR)
        turn.manoeuvre = False
        await asyncio.sleep(0.1)
        assert session.hub.led == 9
        assert 50 not in hub.motor_history(MOTOR)

    play(run, hub, scenario)
