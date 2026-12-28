"""Téléphone : accès ouvert depuis le PC, et conduite au doigt."""

from playwright.async_api import expect

FINGERS = {"thumb": 1, "other": 2, "second": 3}  # numéro de chaque doigt
PHONE = {"viewport": {"width": 390, "height": 800}, "has_touch": True, "is_mobile": True}
FULL = 90  # pixels à parcourir pour aller à fond


class Fingers:
    """Plusieurs doigts à la fois, ce que Playwright ne sait pas faire directement."""

    def __init__(self, page, session):
        self.page, self.session, self.down = page, session, {}

    async def touch(self, **fingers):
        """Pose ou déplace des doigts, donnés par nom."""
        kind = "touchStart" if fingers.keys() - self.down.keys() else "touchMove"
        self.down |= fingers
        await self._send(kind, self.down)

    async def lift(self, name):
        """Lève un seul doigt : le navigateur attend celui qui part, pas ceux qui restent."""
        await self._send("touchEnd", {name: self.down.pop(name)})

    async def _send(self, kind, fingers):
        points = [{"x": x, "y": y, "id": FINGERS[name]} for name, (x, y) in fingers.items()]
        await self.session.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    async def middle(self, selector):
        box = await self.page.locator(selector).bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


async def pair(bench):
    """Le PC, prêt à conduire, et un téléphone qui a ouvert le lien du QR code."""
    pc = await bench.ready()
    await pc.click("#phone")
    await expect(pc.locator("#phone-dialog img")).to_be_visible()
    link = await pc.locator("#phone-dialog .link").text_content()
    phone = await bench.open(link, **PHONE)
    await expect(phone.locator("#driving")).to_be_visible()  # calibration gardée
    fingers = Fingers(phone, await phone.context.new_cdp_session(phone))
    return pc, phone, fingers, link


def test_acces_ouvert_puis_coupe_en_roulant(play):
    async def scenario(bench):
        pc, phone, fingers, link = await pair(bench)
        assert "code" not in phone.url
        await expect(phone.locator("#phone")).to_be_hidden()  # réservé au PC
        # fermer la fenêtre du PC ne coupe rien
        await pc.get_by_role("button", name="Fermer").click()
        await expect(pc.locator("#phone")).to_have_text("Téléphone : accès ouvert")
        x, y = await fingers.middle("#stick")
        await fingers.touch(thumb=(x, y))
        await fingers.touch(thumb=(x, y - FULL))
        await bench.power(-30)
        await pc.click("#phone")
        await pc.get_by_role("button", name="Couper l'accès").click()
        await bench.power(0)
        await expect(phone.locator("#status")).to_have_text("Accès refusé")
        await expect(pc.locator("#phone")).to_have_text("Ouvrir sur un téléphone")
        await expect(pc.locator("#status")).to_have_text("Connecté")
        await phone.goto(link)  # l'ancien QR code ne vaut plus rien
        await expect(phone.locator("h1")).to_have_text("Accès refusé")

    play(scenario)


def test_conduite_au_doigt(play):
    async def scenario(bench):
        _, phone, fingers, _ = await pair(bench)
        # une seule aide à la fois : un mélange de versions les superposait
        await expect(phone.locator("#stick span:visible")).to_have_text(["Appuie et glisse, lève le doigt pour t'arrêter"])
        await expect(phone.locator("#pad")).to_be_hidden()
        x, y = await fingers.middle("#stick")
        await fingers.touch(thumb=(x, y))
        await bench.still()  # toucher ne suffit pas à partir
        await fingers.touch(thumb=(x + FULL, y - FULL))
        await bench.power(-30)
        await bench.steered(80)
        await fingers.lift("thumb")
        await bench.power(0)
        await bench.steered(0)
        assert await phone.evaluate("scrollY") == 0

    play(scenario)


def test_un_second_doigt_dans_le_pave_ne_change_rien(play):
    async def scenario(bench):
        _, _, fingers, _ = await pair(bench)
        x, y = await fingers.middle("#stick")
        await fingers.touch(thumb=(x, y))
        await fingers.touch(thumb=(x, y + FULL))
        await bench.power(30)
        await fingers.touch(second=(x - 60, y))
        await fingers.touch(second=(x - 60, y - 60))
        await fingers.lift("second")
        await bench.still()
        await fingers.lift("thumb")
        await bench.power(0)

    play(scenario)


def test_l_autre_pouce_regle_en_roulant(play):
    async def scenario(bench):
        _, phone, fingers, _ = await pair(bench)
        speed, front = phone.locator("#speed-value"), phone.locator("button[data-light=front]")

        async def tap(selector):
            await fingers.touch(other=await fingers.middle(selector))
            await fingers.lift("other")

        x, y = await fingers.middle("#stick")
        await fingers.touch(thumb=(x, y))
        await fingers.touch(thumb=(x, y - FULL))
        await bench.power(-30)
        await tap("#faster")
        await bench.power(-35)
        await tap("#faster")
        await bench.power(-40)
        await tap("#slower")
        await bench.power(-35)
        await tap("button[data-light=front]")
        await expect(front).to_have_attribute("aria-pressed", "true")
        await bench.still()  # une seule fois, et sans gêner la conduite
        await expect(front).to_have_attribute("aria-pressed", "true")
        # appuyer puis glisser hors du bouton annule, comme avec un seul doigt
        await fingers.touch(other=await fingers.middle("#faster"))
        await fingers.touch(other=(x, 5))
        await fingers.lift("other")
        await bench.still()
        # curseur : le poser à droite augmente la vitesse
        box = await phone.locator("#speed-slider").bounding_box()
        await fingers.touch(other=(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2))
        await fingers.touch(other=(box["x"] + box["width"] - 2, box["y"] + box["height"] / 2))
        await fingers.lift("other")
        await expect(speed).to_have_text("50 %")
        await bench.power(-50)
        await fingers.lift("thumb")
        await bench.power(0)

    play(scenario)


def test_un_seul_doigt_ne_declenche_qu_une_fois(play):
    async def scenario(bench):
        _, phone, _, _ = await pair(bench)
        await phone.locator("#faster").tap()
        await phone.locator("button[data-light=front]").tap()
        await bench.until(lambda: bench.hub.lights, [100] * 4 + [0] * 2)
        await bench.still()
        await expect(phone.locator("#speed-value")).to_have_text("35 %")
        assert bench.hub.lights == [100] * 4 + [0] * 2

    play(scenario)


def test_navigateur_qui_envoie_aussi_un_clic(play):
    """Chromium ne le fait pas pour un second doigt ; d'autres navigateurs, peut-être."""

    async def scenario(bench):
        _, phone, _, _ = await pair(bench)
        await phone.locator("#faster").evaluate("""(button) => {
            const box = button.getBoundingClientRect();
            const place = { clientX: box.x + 5, clientY: box.y + 5, bubbles: true };
            button.dispatchEvent(new PointerEvent("pointerup", { ...place, pointerType: "touch", isPrimary: false }));
            button.click();
        }""")
        await expect(phone.locator("#speed-value")).to_have_text("35 %")

    play(scenario)


def test_quitter_l_application_arrete(play):
    async def scenario(bench):
        _, phone, fingers, _ = await pair(bench)
        x, y = await fingers.middle("#stick")
        await fingers.touch(thumb=(x, y))
        await fingers.touch(thumb=(x, y - FULL))
        await bench.power(-30)
        await phone.evaluate("dispatchEvent(new Event('blur'))")
        await bench.power(0)
        await fingers.touch(thumb=(x, y - 50))
        await bench.still()

    play(scenario)
