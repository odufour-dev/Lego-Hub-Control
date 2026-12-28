"""Page voiture sur le PC : conduite au clavier et à la souris."""

import pytest
from playwright.async_api import expect

FULL = 90  # pixels à parcourir avec la souris pour aller à fond
RIGHT = 80  # degrés, à fond


async def move(page, right, up):
    """Déplace la souris depuis un point neutre, au milieu de la page."""
    await page.mouse.move(500, 400)
    await page.mouse.move(500 + right, 400 - up)


def test_calibration_automatique(play):
    async def scenario(bench):
        page = await bench.open()
        await bench.connect(page)
        await expect(page.locator("#driving")).to_be_hidden()
        await page.click("#calibrate")
        await expect(page.locator("#steering-text")).to_have_text("Calibrée.", timeout=15000)
        await expect(page.locator("#driving")).to_be_visible()
        await bench.steered(0)

    play(scenario)


@pytest.mark.parametrize("forward, backward", [("ArrowUp", "ArrowDown"), ("KeyW", "KeyS")])
def test_touches_avancer_et_reculer(play, forward, backward):
    async def scenario(bench):
        page = await bench.ready()
        for key, power in ((forward, -30), (backward, 30)):
            await page.keyboard.down(key)
            await bench.power(power)
            await page.keyboard.up(key)
            await bench.power(0)

    play(scenario)


@pytest.mark.parametrize("left, right", [("ArrowLeft", "ArrowRight"), ("KeyA", "KeyD")])
def test_touches_braquer_puis_redresser(play, left, right):
    async def scenario(bench):
        page = await bench.ready()
        for key, degrees in ((left, -RIGHT), (right, RIGHT)):
            await page.keyboard.down(key)
            await bench.steered(degrees)
            await page.keyboard.up(key)
            await bench.steered(0)
        assert not bench.hub.powers[0x32]

    play(scenario)


async def press_space(page):
    await page.keyboard.press("Space")


async def leave_window(page):
    await page.evaluate("dispatchEvent(new Event('blur'))")


async def close(page):
    await page.context.close()


@pytest.mark.parametrize("stop", [press_space, leave_window, close])
@pytest.mark.parametrize("control", ["clavier", "souris"])
def test_arrets_sans_relacher(play, control, stop):
    async def scenario(bench):
        page = await bench.ready()
        if control == "clavier":
            await page.keyboard.down("ArrowUp")
        else:
            await page.keyboard.down("Shift")
            await move(page, 0, FULL)
        await bench.power(-30)
        await stop(page)
        await bench.power(0)
        if stop is not close and control == "souris":
            await move(page, 0, FULL)  # Maj toujours enfoncée : ne doit pas repartir
        await bench.still()

    play(scenario)


def test_boutons_a_l_ecran(play):
    async def scenario(bench):
        page = await bench.ready()
        await page.hover("[data-move=backward]")
        await page.mouse.down()
        await bench.power(30)
        await page.mouse.move(5, 5)  # relâché ailleurs
        await page.mouse.up()
        await bench.power(0)

    play(scenario)


def test_souris_seulement_avec_maj(play):
    async def scenario(bench):
        page = await bench.ready()
        await move(page, 0, FULL)
        await page.hover("#stick")
        await page.mouse.down()
        await page.mouse.move(600, 100)
        await page.mouse.up()
        await bench.still()
        await page.keyboard.down("Shift")
        await move(page, 4, 8)  # un tremblement ne fait rien
        await bench.still()
        await move(page, 0, FULL)
        await bench.power(-30)
        await page.keyboard.up("Shift")
        await bench.power(0)

    play(scenario)


def test_souris_progressive(play):
    async def scenario(bench):
        page = await bench.ready()
        await page.keyboard.down("Shift")
        await move(page, 0, 50)
        await bench.power(-25)  # entre la limite basse (20) et la vitesse réglée (30)
        await page.mouse.move(500 + FULL / 2, 400 - FULL)
        await bench.power(-30)
        await bench.steered(36)  # 45 % de l'amplitude
        await page.mouse.move(500 + FULL, 100)  # bien au-delà de la course
        await bench.steered(RIGHT)
        await page.mouse.move(500 + FULL, 100 + 2 * FULL)  # le retour agit aussitôt
        await bench.power(30)
        await page.keyboard.up("Shift")
        await bench.power(0)
        await bench.steered(0)

    play(scenario)


def test_maj_ne_coupe_pas_la_conduite_au_clavier(play):
    async def scenario(bench):
        page = await bench.ready()
        await page.keyboard.down("ArrowUp")
        await bench.power(-30)
        await page.keyboard.down("Shift")  # par exemple pour taper +
        await bench.still()
        await page.keyboard.up("Shift")
        await bench.still()
        await page.keyboard.up("ArrowUp")
        await bench.power(0)

    play(scenario)


def test_vitesse(play):
    async def scenario(bench):
        page = await bench.ready()
        value, slider = page.locator("#speed-value"), page.locator("#speed-slider")
        # touches désignées par leur place : E accélère, A (en AZERTY) ralentit
        for key, wanted in (("KeyE", 35), ("KeyE", 40), ("KeyQ", 35), ("+", 40), ("-", 35)):
            await page.keyboard.press(key)
            await expect(value).to_have_text(f"{wanted} %")
        for _ in range(5):
            await page.click("#faster")
        await expect(value).to_have_text("50 %")  # limite du profil
        await slider.fill("20")
        await page.click("#slower")
        await expect(value).to_have_text("20 %")
        # après un réglage à la souris, les flèches conduisent aussitôt
        await slider.click()
        await expect(value).to_have_text("35 %")
        await page.keyboard.down("ArrowRight")
        await bench.steered(RIGHT)
        await expect(value).to_have_text("35 %")
        await page.keyboard.up("ArrowRight")
        # changer la vitesse en roulant agit tout de suite
        await page.keyboard.down("ArrowUp")
        await bench.power(-35)
        await page.keyboard.press("KeyE")
        await bench.power(-40)
        await page.keyboard.up("ArrowUp")
        await bench.power(0)

    play(scenario)


def test_ecrire_dans_les_reglages_ne_conduit_pas(play):
    async def scenario(bench):
        page = await bench.ready()
        await page.click("#settings summary")
        name = page.locator("#settings-form [name=name]")
        await name.fill("")
        await name.press_sequentially("Zeda E")
        await page.keyboard.down("ArrowUp")
        await bench.still()
        await page.keyboard.up("ArrowUp")
        await expect(name).to_have_value("Zeda E")
        await expect(page.locator("#speed-value")).to_have_text("30 %")

    play(scenario)
