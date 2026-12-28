"""Page voiture : lumières et profils."""

from playwright.async_api import expect


def test_lumieres(play):
    async def scenario(bench):
        lights = lambda: bench.hub.lights  # noqa: E731
        page = await bench.ready()
        front = page.locator("button[data-light=front]")
        await front.click()
        await bench.until(lights, [100] * 4 + [0] * 2)
        await expect(front).to_have_attribute("aria-pressed", "true")
        await page.locator("input[data-light=front_intensity]").fill("40")
        await bench.until(lights, [40] * 4 + [0] * 2)
        await front.click()
        await bench.until(lights, [0] * 6)
        # feux automatiques : à fond en marche arrière
        await page.keyboard.down("ArrowDown")
        await bench.until(lights, [0] * 4 + [100] * 2)
        await expect(page.locator("#rear-now")).to_have_text("Feux arrière : 100 %")
        await page.click("button[data-light=auto]")
        await bench.until(lights, [0] * 6)
        await page.keyboard.up("ArrowDown")

    play(scenario)


def test_profils(play):
    async def scenario(bench):
        page = await bench.ready()
        message, name = page.locator("#settings-message"), page.locator("#settings-form [name=name]")
        await page.click("#settings summary")
        await page.locator("[name=speed_start]").fill("45")
        await page.click("#settings-form button:text-is('Enregistrer')")
        await expect(message).to_have_text("Enregistré.")
        await expect(page.locator("#speed-value")).to_have_text("45 %")
        await expect(page.locator("#driving")).to_be_visible()  # calibration gardée
        # le nom est déjà pris, puis libre
        await page.click("#settings-new")
        await expect(message).to_have_text("Ce nom est déjà pris.")
        await name.fill("Camion")
        await page.click("#settings-new")
        await expect(page.locator("#name")).to_have_text("Camion")
        await expect(page.locator("#driving")).to_be_hidden()  # autre voiture : à calibrer
        await page.select_option("#profile", "Batmobile")
        await expect(page.locator("#name")).to_have_text("Batmobile")
        await page.select_option("#profile", "Camion")
        page.on("dialog", lambda dialog: dialog.accept())
        await page.click("#settings-delete")
        await expect(page.locator("#profile option")).to_have_text(["Batmobile"])

    play(scenario)
