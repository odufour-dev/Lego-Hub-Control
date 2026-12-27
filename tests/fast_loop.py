"""Boucle asyncio à horloge simulée : les attentes passent instantanément."""

import asyncio
import selectors

STUCK = 5  # secondes réelles sans rien à faire avant de déclarer un blocage


class _Selector(selectors.DefaultSelector):
    now = 0.0

    def select(self, timeout=None):
        if events := super().select(0):
            return events
        if timeout is None:  # plus aucun minuteur : seul un signal peut réveiller
            if events := super().select(STUCK):
                return events
            raise RuntimeError("Le programme attend sans fin.")
        self.now += max(timeout, 0)
        return []


class FastLoop(asyncio.SelectorEventLoop):
    def __init__(self):
        self._fast_selector = _Selector()
        super().__init__(self._fast_selector)

    def time(self) -> float:
        return self._fast_selector.now
