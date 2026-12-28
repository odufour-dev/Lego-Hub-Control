"""Application « tableau de bord » : commande chaque moteur et chaque LED séparément."""

from pathlib import Path

from dashboard.app import App
from dashboard.motors import Motors
from lego_hub.devices import LED_COLORS, LED_DEVICE, LIGHTS_DEVICE, LIGHTS_MAP
from lego_hub.hub import CONNECTED, Hub

LIGHTS = {led for row in LIGHTS_MAP.values() for led in row}


class Board(App):
    page = "/"
    title = "Tableau de bord"
    static = Path(__file__).parent / "static"
    motor_actions = frozenset({"motor", "couple", "uncouple", "invert"})

    def __init__(self, hub: Hub):
        super().__init__(hub)
        self.motors = Motors(hub)
        self._led_order: int | None = None
        self._lights_order: dict[int, int] = {}  # LED -> intensité à envoyer

    def snapshot(self) -> dict:
        has_led = self.hub.port_of(LED_DEVICE) is not None
        has_lights = self.hub.port_of(LIGHTS_DEVICE) is not None
        return {
            "motors": self.motors.snapshot(),
            "led": {"color": self.hub.led} if has_led else None,
            "lights": self._lights_rows() if has_lights else None,
        }

    def _lights_rows(self) -> list[dict]:
        """Les 6 LED, dans la disposition de LIGHTS_MAP."""
        return [
            {
                "name": name,
                "leds": [{"led": led, "intensity": self.hub.lights.get(led, 0)} for led in row],
            }
            for name, row in LIGHTS_MAP.items()
        ]

    def handle(self, order: dict) -> None:
        """Exécute un ordre de la page ; ignore ceux qui sont inconnus ou invalides."""
        action = order.get("action")
        if action == "motor":
            self.motors.order(order.get("ports"), order.get("power"), order.get("inverted"))
        elif action == "couple":
            self.motors.couple(order.get("ports"), order.get("opposite"))
        elif action == "uncouple":
            self.motors.uncouple(order.get("port"))
        elif action == "invert":
            self.motors.invert(order.get("ports"), order.get("inverted"))
        elif action == "led":
            self._order_led(order.get("color"))
        elif action == "lights":
            self._order_lights(order.get("leds"), order.get("intensity"))

    def _order_led(self, color: object) -> None:
        if self.hub.status == CONNECTED and type(color) is int and color in LED_COLORS:
            self._led_order = color
            self.hub.wake()

    def _order_lights(self, leds: object, intensity: object) -> None:
        """Règle ensemble certaines des 6 LED ; 0 les éteint."""
        if type(leds) is not list or any(type(led) is not int for led in leds):
            return
        if type(intensity) is not int or not 0 <= intensity <= 100:
            return
        if self.hub.status == CONNECTED and LIGHTS.issuperset(leds):
            self._lights_order.update(dict.fromkeys(leds, intensity))
            self.hub.wake()

    async def apply(self) -> None:
        await self.motors.apply()
        await self._apply_lights()

    async def _apply_lights(self) -> None:
        """Un ordre reçu avant que le hub annonce ses LED attend qu'il le fasse."""
        color, lights = self._led_order, self._lights_order
        # chaque ordre est retiré avant l'envoi : un autre peut arriver pendant
        if color is not None and self.hub.port_of(LED_DEVICE) is not None:
            self._led_order = None
            await self.hub.set_led(color)
        if lights and self.hub.port_of(LIGHTS_DEVICE) is not None:
            self._lights_order = {}
            await self.hub.set_lights(lights)

    def reset(self) -> None:
        self.motors.forget_orders()
        self._led_order = None
        self._lights_order = {}

    def enter(self) -> None:
        self.motors.forget_orders()

    async def leave(self) -> None:
        await super().leave()
        await self._apply_lights()  # un clic juste avant de changer de page compte
