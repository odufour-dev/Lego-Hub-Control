"""Diagnostic : liste tous les appareils BLE visibles, sans filtre."""

import asyncio

from bleak import BleakScanner

DURATION = 45


async def main() -> None:
    seen = {}

    def on_adv(device, adv):
        info = (
            adv.local_name or device.name,
            {f"0x{k:04x}": v.hex(" ") for k, v in adv.manufacturer_data.items()},
            adv.service_uuids,
        )
        if seen.get(device.address) != info:
            seen[device.address] = info
            print(device.address, f"{adv.rssi} dBm", *info, flush=True)

    print(f"Scan de {DURATION} s, appuie sur le bouton du hub...")
    async with BleakScanner(on_adv):
        await asyncio.sleep(DURATION)
    print(f"{len(seen)} appareil(s) vu(s).")


asyncio.run(main())
