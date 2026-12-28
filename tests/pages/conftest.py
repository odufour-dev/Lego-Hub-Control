"""Essais des pages dans un vrai navigateur, avec le hub simulé, en temps réel.

Un essai agit comme l'utilisateur (clavier, souris, doigt), puis vérifie ce que le
hub simulé a reçu. Il échoue aussi si la page produit une erreur JavaScript.
"""

import asyncio
from contextlib import asynccontextmanager

import pytest
from aiohttp import web
from aiohttp.test_utils import unused_port
from fake_hub import PROPULSION, STEERING
from playwright.async_api import async_playwright, expect

from car.server import OPTIONS
from car.session import PAGE
from dashboard.access import PhoneAccess
from dashboard.server import create_app

CENTER = -121  # milieu des butées du hub simulé
PATIENCE = 5  # secondes
# Le navigateur signale comme erreurs les réponses 403, voulues dans certains essais
NETWORK = ("Failed to load resource", "WebSocket connection")

expect.set_options(timeout=PATIENCE * 1000)


class Bench:
    """Le serveur, le hub simulé, et de quoi ouvrir des pages."""

    def __init__(self, hub, browser, address):
        self.hub, self.browser, self.address = hub, browser, address
        self.errors = []
        self.seen = 0  # ordres de moteur déjà vérifiés

    async def open(self, path=PAGE, **device):
        """Ouvre une page ; `device` décrit l'appareil, un PC par défaut."""
        context = await self.browser.new_context(**({"viewport": {"width": 1000, "height": 900}} | device))
        page = await context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.on("console", self._listen)
        await page.goto(path if path.startswith("http") else self.address + path)
        return page

    def _listen(self, message):
        if message.type == "error" and not message.text.startswith(NETWORK):
            self.errors.append(message.text)

    async def connect(self, page):
        await page.click("#toggle")
        await expect(page.locator("#status")).to_have_text("Connecté")

    async def ready(self, path=PAGE):
        """Page voiture connectée et calibrée à la main, plus vite qu'en automatique."""
        self.hub.positions[STEERING] = CENTER
        page = await self.open(path)
        await self.connect(page)
        await page.click("#manual")
        await page.click("#center")
        await expect(page.locator("#driving")).to_be_visible()
        await self.steered(0)
        return page

    async def until(self, value, wanted):
        """Attend que `value()` donne `wanted`."""
        try:
            async with asyncio.timeout(PATIENCE):
                while value() != wanted:
                    await asyncio.sleep(0.01)
        except TimeoutError:
            pytest.fail(f"attendu {wanted}, obtenu {value()}")
        self.seen = len(self.hub.history)

    async def power(self, wanted):
        """Attend cette puissance sur les deux moteurs de propulsion ; négative en avant."""
        await self.until(lambda: [self.hub.powers[port] for port in PROPULSION], [wanted] * 2)

    async def still(self, duration=0.3):
        """Vérifie que le hub n'a reçu aucun ordre de moteur depuis la dernière attente."""
        await asyncio.sleep(duration)
        assert self.hub.history[self.seen :] == []

    async def steered(self, degrees):
        """Attend que la direction soit à cette distance du centre, positive à droite."""
        await self.until(lambda: self.hub.positions[STEERING] - CENTER, degrees)


@asynccontextmanager
async def serve(hub):
    """Le vrai serveur, avec ses deux entrées : celle du PC et celle des téléphones."""
    port, entry = unused_port(), unused_port()
    app = create_app(port, phone=PhoneAccess("127.0.0.2", entry, PAGE), **OPTIONS)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    await web.TCPSite(runner, "127.0.0.2", entry).start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        await runner.cleanup()


@pytest.fixture
def play(hub):
    """Exécute un scénario, qui reçoit un Bench."""

    def run(scenario):
        async def opened():
            async with serve(hub) as address, async_playwright() as tool:
                browser = await tool.chromium.launch()
                bench = Bench(hub, browser, address)
                await scenario(bench)
                await browser.close()
            assert bench.errors == []
            assert hub.stopped
            assert not hub.connected

        asyncio.run(opened())

    return run
