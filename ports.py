"""Demande au hub de décrire ses ports (lecture seule, rien ne bouge)."""

import asyncio
import struct
import sys

from bleak import BleakClient, BleakScanner

from hub import DEVICES, HUB_ATTACHED_IO, LWP3_CHAR, LWP3_SERVICE, message

PORT_INFO, MODE_INFO, ERROR = 0x21, 0x22, 0x05
PORT_INFO_REPLY, MODE_INFO_REPLY = 0x43, 0x44
NAME, RAW, PCT, SI, SYMBOL, FORMAT = 0x00, 0x01, 0x02, 0x03, 0x04, 0x80
TYPES = ["int8", "int16", "int32", "float"]


def text(data: bytes) -> str:
    return data.split(b"\0")[0].decode("ascii", "replace")


async def main() -> int:
    print("Recherche du hub (30 s max), appuie sur son bouton vert...")
    device = await BleakScanner.find_device_by_filter(
        lambda _, adv: LWP3_SERVICE in adv.service_uuids, timeout=30
    )
    if device is None:
        print("Aucun hub LEGO trouvé.")
        return 1

    ports: dict[int, int] = {}
    replies: asyncio.Queue[bytes] = asyncio.Queue()

    def on_notify(_, data: bytearray) -> None:
        if data[2] == HUB_ATTACHED_IO and data[4] != 0:
            ports[data[3]] = int.from_bytes(data[5:7], "little")
        elif data[2] in (PORT_INFO_REPLY, MODE_INFO_REPLY, ERROR):
            replies.put_nowait(bytes(data))

    async with BleakClient(device) as client:
        await client.start_notify(LWP3_CHAR, on_notify)

        async def ask(kind: int, *args: int) -> bytes | None:
            """Contenu de la réponse, ou None si le hub refuse ou se tait."""
            while not replies.empty():
                replies.get_nowait()
            await client.write_gatt_char(
                LWP3_CHAR, message(kind, *args), response=False
            )
            try:
                async with asyncio.timeout(1):
                    while True:
                        data = await replies.get()
                        if data[2] == ERROR:
                            return None
                        if data[2] == kind + 0x22 and data[3 : 3 + len(args)] == bytes(args):
                            return data[3 + len(args) :]
            except TimeoutError:
                return None

        await asyncio.sleep(1)
        for port, kind in sorted(ports.items()):
            print(f"\nPort 0x{port:02x}, type 0x{kind:02x} {DEVICES.get(kind, '')}")
            info = await ask(PORT_INFO, port, 0x01)
            if info is None:
                print("  pas de réponse")
                continue
            caps, count, inputs, outputs = struct.unpack("<BBHH", info[:6])
            print(f"  capacités 0b{caps:04b}, {count} mode(s)")
            for mode in range(count):
                way = "".join(
                    c for c, mask in (("L", inputs), ("E", outputs)) if mask >> mode & 1
                )
                name = await ask(MODE_INFO, port, mode, NAME)
                si = await ask(MODE_INFO, port, mode, SI)
                symbol = await ask(MODE_INFO, port, mode, SYMBOL)
                fmt = await ask(MODE_INFO, port, mode, FORMAT)
                print(
                    f"  {mode}: [{way:2}] {text(name) if name else '?':12}",
                    "{:g}..{:g}".format(*struct.unpack("<ff", si[:8])) if si else "?",
                    text(symbol) if symbol else "",
                    f"({fmt[0]} x {TYPES[fmt[1] & 3]})" if fmt else "",
                )
    print("\nDéconnecté.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
