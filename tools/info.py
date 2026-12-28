"""Affiche les informations du hub et fait changer sa LED de couleur."""

import asyncio
import sys

from lego_hub.commands import request_property, set_led
from lego_hub.connection import connect, send
from lego_hub.devices import COLORS, LED_DEVICE
from lego_hub.messages import attached_device, describe
from lego_hub.protocol import PROP_BATTERY, PROP_FIRMWARE


async def main() -> int:
    ports: dict[int, int] = {}  # port -> type d'appareil, annoncés par le hub

    def on_notify(_, data: bytearray) -> None:
        if attached := attached_device(data):
            port, device = attached
            ports[port] = device
        print(" ", describe(bytes(data)) or f"Trame : {data.hex(' ')}")

    async with connect(on_notify) as client:
        if client is None:
            return 1
        await send(client, request_property(PROP_FIRMWARE))
        await send(client, request_property(PROP_BATTERY))
        await asyncio.sleep(1)
        led = next((p for p, t in ports.items() if t == LED_DEVICE), None)
        if led is None:
            print("Pas de LED annoncée par le hub.")
            return 1
        for name, color in COLORS.items():
            print(f"LED -> {name}")
            await send(client, set_led(led, color))
            await asyncio.sleep(1)
    print("Déconnecté.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
