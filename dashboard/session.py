"""Relie le hub et les applications : donne la main à l'une, et lui transmet les ordres."""

from collections.abc import Callable, Iterable

from dashboard.app import App
from lego_hub.hub import Hub


class Session:
    """Un hub, partagé par toutes les pages ouvertes, et les applications qui s'en servent."""

    def __init__(self, on_change: Callable[[], None], apps: Iterable[type[App]]):
        """`apps` : la première a la main au lancement."""
        self.hub = Hub(on_change, self._work, self._on_message, self._on_reset)
        self.apps: dict[str, App] = {kind.page: kind(self.hub) for kind in apps}
        self.active = next(iter(self.apps.values()))
        self.active.active = True
        self._leaving: list[App] = []  # n'ont plus la main, mais leurs moteurs tournent encore

    def snapshot(self) -> dict:
        """État complet, le même pour toutes les pages."""
        state = self.hub.snapshot()
        for app in self.apps.values():
            state |= app.snapshot()
        return state

    def handle(self, order: dict) -> None:
        """Transmet un ordre à l'application qui a la main ; les autres n'en voient rien."""
        action = order.get("action")
        if action == "control":
            self._give_control(order.get("page"))
        elif self._busy() in (None, self.active) or action not in self.active.motor_actions:
            self.active.handle(order)

    def _busy(self) -> App | None:
        """Application qui doit finir une manœuvre, comme une calibration."""
        return next((app for app in self.apps.values() if app.busy), None)

    def _give_control(self, page: object) -> None:
        """Donne la main à une page ; si elle change, les moteurs s'arrêtent d'abord."""
        app = self.apps.get(page) if type(page) is str else None
        if app is None or app is self.active:
            return
        previous, self.active = self.active, app
        previous.active, app.active = False, True
        if previous not in self._leaving:
            self._leaving.append(previous)  # l'arrêt lui-même se fait dans _work()
        app.enter()
        self.hub.wake()

    async def _work(self) -> None:
        """Appelée par Hub : d'abord les arrêts, puis les ordres."""
        while self._leaving:
            await self._leaving.pop(0).leave()
        await (self._busy() or self.active).apply()

    def _on_message(self, data: bytes) -> None:
        for app in self.apps.values():
            app.on_message(data)

    def _on_reset(self) -> None:
        self._leaving.clear()
        for app in self.apps.values():
            app.reset()
