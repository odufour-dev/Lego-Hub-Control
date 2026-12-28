"""Affiche les mesures brutes des capteurs du hub (lecture seule, rien ne bouge)."""

import asyncio
import sys

from lego_hub.commands import request_property, request_value, select_mode
from lego_hub.connection import connect, send
from lego_hub.devices import DEVICES, SENSORS
from lego_hub.messages import attached_device, describe, sensor_values
from lego_hub.protocol import PORT_VALUE, PROP_BATTERY

DURATION = 120  # secondes de relevé
PERIOD = 0.1  # secondes entre deux lectures
LINE_EVERY = 5  # lectures par ligne affichée


async def main() -> int:
    ports: dict[int, int] = {}
    values: dict[int, tuple[int, ...]] = {}

    def on_notify(_, data: bytearray) -> None:
        if attached := attached_device(data):
            port, device = attached
            ports[port] = device
        elif data[2] == PORT_VALUE:
            values[data[3]] = sensor_values(data)
        elif text := describe(data):
            print(text)

    async with connect(on_notify) as client:
        if client is None:
            return 1
        await asyncio.sleep(1)
        await send(client, request_property(PROP_BATTERY))
        sensors = [port for port in sorted(ports) if ports[port] in SENSORS]
        for port in sensors:
            print(f"0x{port:02x} : {DEVICES[ports[port]]}")
            await send(client, select_mode(port, mode=0))
        for step in range(1, int(DURATION / PERIOD) + 1):
            for port in sensors:
                await send(client, request_value(port))
            await asyncio.sleep(PERIOD)
            if not client.is_connected:
                print("Liaison perdue.")
                return 1
            if step % LINE_EVERY:
                continue
            line = "  ".join(f"0x{port:02x} {values.get(port)}" for port in sensors)
            print(f"{step * PERIOD:6.1f} s  {line}")
    print("\nRelevé terminé.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
