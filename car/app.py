"""Application « voiture » : conduite, éclairage et choix du profil."""

from dataclasses import asdict
from pathlib import Path

from car.lighting import Lighting
from car.profiles import LIGHTS, SPEED_STEP, Garage
from car.wheels import MANUAL, PREPARING, READY, RUNNING, Wheels
from dashboard.app import App, clock, deadline
from lego_hub.devices import LIGHTS_DEVICE
from lego_hub.hub import CONNECTED, Hub

NO_ORDER = (0, 0, 0.0)  # puissance, braquage, échéance


class Car(App):
    page = "/voiture"
    title = "Voiture"
    static = Path(__file__).parent / "static"

    def __init__(self, hub: Hub, garage: Garage | None = None):
        super().__init__(hub)
        self.garage = garage or Garage()
        # réponse à la dernière demande sur les profils : son numéro, et l'erreur
        self.reply: dict = {"id": None, "error": None}
        self.lighting = Lighting()
        self.wheels = Wheels(hub, self.garage)
        self._lit: dict[int, int] | None = None  # dernier éclairage envoyé, None si inconnu
        self._stopping = False  # moteurs à arrêter : le profil a changé
        self._wanted = NO_ORDER

    @property
    def busy(self) -> bool:
        return self.wheels.busy  # une calibration se finit même si la page change

    def snapshot(self) -> dict:
        profile = self.garage.active
        rear = [self.hub.lights.get(led, 0) for led in profile.lights_rear]
        return {
            "car": {
                "present": self._present(),
                "calibration": self.wheels.state,
                "power": self._forward_power(),
                "lighting": self.lighting.settings,
                "rear_now": max(rear, default=0),
                "speed_step": SPEED_STEP,
                "lights": LIGHTS,
                "active": profile.name,
                "profiles": [asdict(item) for item in self.garage.profiles.values()],
                "reply": self.reply,
            },
        }

    def _forward_power(self) -> int:
        """Puissance envoyée par la page voiture, positive en marche avant."""
        if not self.active:
            return 0
        profile = self.garage.active
        port = profile.propulsion[0]
        return self.hub.powers.get(port, 0) * profile.propulsion_power(1)[port]

    def _present(self) -> bool:
        """Vrai si le hub a bien les moteurs de la voiture."""
        profile = self.garage.active
        return all(map(self.hub.is_motor, (*profile.propulsion, profile.steering)))

    # Ordres reçus de la page

    def handle(self, order: dict) -> None:
        action = order.get("action")
        if action == "lighting":
            if self.lighting.change(order.get("settings")):
                self.hub.wake()
                self.hub.changed()
        elif action == "calibrate":
            self._order_calibration(RUNNING)
        elif action == "manual":
            self._order_calibration(PREPARING)
        elif action == "nudge":
            self.wheels.order_nudge(order.get("steer"))
        elif action == "center":
            self.wheels.order_center()
        elif action in ("select_profile", "save_profile", "delete_profile"):
            self._change_profiles(action, order)
        elif action == "drive":
            self._order_drive(order.get("direction"), order.get("steer"), order.get("speed"))

    def _change_profiles(self, action: str, order: dict) -> None:
        """Choisit, enregistre ou supprime un profil. La voiture s'arrête d'abord."""
        before, error = self.garage.active, None
        name = order.get("name")
        try:
            if self.busy:
                raise ValueError("Attends la fin de la calibration.")
            if action == "select_profile":
                self.garage.select(name)
            elif action == "save_profile":
                self.garage.save(name, order.get("profile"))
            else:
                self.garage.delete(name)
        except ValueError as problem:
            error = str(problem)
        self.reply = {"id": order.get("id"), "error": error}
        after = self.garage.active
        if after != before:
            self._forget_orders()
            self._stopping = True
            self.hub.wake()
            edited = action == "save_profile" and name == before.name
            same_steering = (after.steering, after.steer_half) == (before.steering, before.steer_half)
            if not (edited and same_steering):  # autre voiture, ou autre direction
                self.wheels.recalibrate()
        self.hub.changed()

    def _order_calibration(self, state: str) -> None:
        if self.hub.status == CONNECTED and self._present() and not self.busy:
            self.wheels.start(state)
            self._wanted = NO_ORDER
            self.hub.wake()
            self.hub.changed()

    def _order_drive(self, direction: object, steer: object, speed: object) -> None:
        """Avance (1), recule (-1) ou s'arrête (0), en braquant à droite (1) ou à gauche (-1).

        Le braquage peut être partiel, comme 0.5 pour la moitié de l'amplitude. La
        propulsion s'arrête si l'ordre n'est pas renouvelé dans ORDER_LIFETIME.
        """
        if type(direction) is not int or type(speed) is not int or type(steer) not in (int, float):
            return
        profile = self.garage.active
        # `not <=` écarte aussi NaN
        if abs(direction) > 1 or not abs(steer) <= 1 or not profile.speed_min <= speed <= profile.speed_max:
            return
        if self.hub.status == CONNECTED and self.wheels.state == READY:
            self._wanted = (direction * speed, steer, deadline())
            self.hub.wake()

    def _forget_orders(self) -> None:
        self._wanted = NO_ORDER
        self.wheels.forget_orders()

    # Envoi au hub, et changements de main

    async def apply(self) -> None:
        if self._stopping:
            self._stopping = False
            await self._stop()
        profile = self.garage.active
        if self.busy:
            for port in (*profile.propulsion, profile.steering):
                await self.hub.set_power(port, 0)
            await self.wheels.calibrate()
            self.hub.changed()
            # la page a pu changer entre-temps : ne pas éclairer avant que l'autre
            # application ait envoyé ses derniers ordres, voir Session._work()
            return
        if self.wheels.state == MANUAL:
            await self.wheels.apply_nudge()
        elif self.wheels.state == READY:
            await self._drive()
        await self._light()

    async def _drive(self) -> None:
        power, steer, end = self._wanted
        power = power if clock() < end else 0
        for port, value in self.garage.active.propulsion_power(power).items():
            await self.hub.set_power(port, value)
        if end:  # au moins un ordre reçu : ouvrir la page ne bouge pas les roues
            await self.wheels.steer(steer)

    async def _light(self) -> None:
        """Envoie ce qui change dans l'éclairage voulu."""
        if self.hub.port_of(LIGHTS_DEVICE) is None:
            return
        wanted = self.lighting.wanted(self.garage.active, self._forward_power(), clock())
        before, self._lit = self._lit or {}, wanted
        await self.hub.set_lights({led: v for led, v in wanted.items() if before.get(led) != v})

    async def _stop(self) -> None:
        await self.hub.stop_motors()
        await self.wheels.release()

    def on_message(self, data: bytes) -> None:
        self.wheels.steering.on_notify(None, data)  # suit la position de la direction

    def reset(self) -> None:
        self.wheels.reset()
        self.lighting.halt()
        self._wanted = NO_ORDER
        self._lit = None
        self._stopping = False

    def enter(self) -> None:
        self._forget_orders()
        self.lighting.halt()
        self._lit = None  # une autre application a pu changer les LED : tout renvoyer

    async def leave(self) -> None:
        await self._stop()
        if self._lit is not None:
            self.lighting.halt()  # éteint un signal d'arrêt, qui resterait allumé
            await self._light()
