"""Connexion au hub pilotée depuis le tableau de bord."""

import asyncio
from collections.abc import Callable
from contextlib import suppress

from lego_hub.connection import connect
from lego_hub.protocol import DEVICES, HUB_ATTACHED_IO, attached_device

# États de la liaison, tels qu'envoyés à la page
DISCONNECTED, SEARCHING, CONNECTED = "disconnected", "searching", "connected"
NOT_FOUND, LOST, FAILED = "not_found", "lost", "failed"

LINK_CHECK = 0.2  # secondes entre deux contrôles de la liaison


class Session:
    """Une seule liaison avec le hub, partagée par toutes les pages ouvertes."""

    def __init__(self, on_change: Callable[[], None]):
        self.status = DISCONNECTED
        self.ports: dict[int, int] = {}  # port -> type d'appareil
        self._on_change = on_change
        self._task: asyncio.Task | None = None

    def snapshot(self) -> dict:
        return {
            "status": self.status,
            "ports": [
                {"port": port, "type": device, "name": DEVICES.get(device)}
                for port, device in sorted(self.ports.items())
            ],
        }

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        self._set(DISCONNECTED)

    def _set(self, status: str) -> None:
        self.status = status
        if status != CONNECTED:
            self.ports.clear()
        self._on_change()

    def _on_notify(self, _, data: bytearray) -> None:
        if attached := attached_device(data):
            port, device = attached
            self.ports[port] = device
        elif data[2] == HUB_ATTACHED_IO:
            self.ports.pop(data[3], None)
        else:
            return
        self._on_change()

    async def _run(self) -> None:
        self._set(SEARCHING)
        try:
            async with connect(self._on_notify) as client:
                if client is None:
                    self._set(NOT_FOUND)
                    return
                self._set(CONNECTED)
                while client.is_connected:
                    await asyncio.sleep(LINK_CHECK)
            self._set(LOST)
        except Exception as error:  # la page doit l'afficher, pas rester figée
            print(f"Erreur de liaison : {error!r}")
            self._set(FAILED)
