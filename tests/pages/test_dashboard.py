"""Tableau de bord : mesures, moteurs et LED."""

import re

import pytest
from fake_hub import PORTS
from playwright.async_api import expect

from lego_hub.commands import set_led


async def dashboard(bench):
    page = await bench.open("/")
    await bench.connect(page)
    await expect(page.locator("#panels .panel")).to_have_count(3)
    return page


def panel(page, title):
    return page.get_by_role("group", name=title, exact=True)


def powers(hub):
    return lambda: [hub.powers[port] for port in (0x32, 0x33, 0x34)]


async def grab(page, target, share=0.5):
    """Appuie sur un élément, à cette part de sa largeur ; rend sa position."""
    await target.scroll_into_view_if_needed()
    box = await target.bounding_box()
    await page.mouse.move(box["x"] + box["width"] * share, box["y"] + box["height"] / 2)
    await page.mouse.down()
    return box


def test_ports_et_mesures(play):
    async def scenario(bench):
        bench.hub.sensors[0x38] = (0, 1000, 0)
        page = await dashboard(bench)
        await expect(page.locator("#rows tr")).to_have_count(len(PORTS))
        await expect(page.locator("#battery")).to_have_text("64 %")
        await expect(page.locator("#temperature")).to_have_text("25,0 °C")
        for figure in ("#tilt", "#acceleration"):
            await expect(page.locator(f"{figure} path").first).to_have_attribute("d", re.compile("[0-9]"))
        await page.click("#toggle")
        await expect(page.locator("#status")).to_have_text("Déconnecté")
        await expect(page.locator("#motors")).to_be_hidden()

    play(scenario)


def test_tourner_un_moteur(play):
    async def scenario(bench):
        page = await dashboard(bench)
        motor, sent = panel(page, "Moteur 0x33"), powers(bench.hub)
        await motor.locator("input[type=range]:not(.lever)").fill("40")
        await grab(page, motor.locator(".run"))
        await bench.until(sent, [0, 40, 0])
        await expect(motor.locator(".sent")).to_have_text("40 %")
        await page.mouse.up()
        await bench.until(sent, [0, 0, 0])
        await motor.get_by_label("Sens moins").check()
        await motor.locator(".run").focus()
        await page.keyboard.down("Enter")
        await bench.until(sent, [0, -40, 0])
        await page.evaluate("dispatchEvent(new Event('blur'))")
        await bench.until(sent, [0, 0, 0])

    play(scenario)


def test_levier(play):
    async def scenario(bench):
        page = await dashboard(bench)
        lever, sent = panel(page, "Moteur 0x32").locator(".lever"), powers(bench.hub)
        await grab(page, lever, share=0.95)  # hors de la poignée : ne doit pas démarrer à fond
        await bench.still()
        await page.mouse.up()
        box = await grab(page, lever)
        await page.mouse.move(box["x"] - 50, box["y"])
        await bench.until(sent, [-100, 0, 0])
        await page.mouse.up()
        await bench.until(sent, [0, 0, 0])
        await expect(lever).to_have_value("0")

    play(scenario)


@pytest.mark.parametrize("sense, second", [("même sens", 25), ("sens opposés", -25)])
def test_coupler_inverser_decoupler(play, sense, second):
    async def scenario(bench):
        page = await dashboard(bench)
        sent = powers(bench.hub)
        await page.select_option("#opposite", label=sense)
        await page.click("#coupling button")
        pair = panel(page, "Moteurs 0x32 + 0x33")
        await grab(page, pair.locator(".run"))
        await bench.until(sent, [25, second, 0])
        await page.mouse.up()
        await bench.until(sent, [0, 0, 0])
        await pair.get_by_label("Inverser le sens").check()
        await grab(page, pair.locator(".run"))
        await bench.until(sent, [-25, -second, 0])
        await page.mouse.up()
        await bench.until(sent, [0, 0, 0])
        await pair.get_by_role("button", name="Découpler").click()
        await expect(panel(page, "Moteur 0x33")).to_be_visible()

    play(scenario)


def test_led(play):
    async def scenario(bench):
        page = await dashboard(bench)
        red = page.get_by_role("button", name="rouge", exact=True)
        await red.click()
        await expect(red).to_have_attribute("aria-pressed", "true")
        assert bytes(set_led(0x3F, 9)) in bench.hub.frames
        lights = lambda: bench.hub.lights  # noqa: E731
        light = page.locator("#lights-map button:has-text('LED 5')")
        await light.click()
        await bench.until(lights, [0] * 5 + [100])
        await expect(light).to_have_attribute("aria-pressed", "true")
        await page.locator("#intensity").fill("30")
        await bench.until(lights, [0] * 5 + [30])
        await page.click("#lights-on")
        await bench.until(lights, [30] * 6)
        await page.click("#lights-off")
        await bench.until(lights, [0] * 6)

    play(scenario)


def test_passer_a_la_voiture_garde_la_liaison(play):
    async def scenario(bench):
        page = await dashboard(bench)
        await page.click("#pages a:has-text('Voiture')")
        await expect(page.locator("#status")).to_have_text("Connecté")
        assert bench.hub.connections == 1

    play(scenario)
