"""Demande au hub de décrire ses ports (lecture seule, rien ne bouge)."""

import asyncio
import struct
import sys

from lego_hub.commands import message
from lego_hub.connection import connect, send
from lego_hub.devices import DEVICES
from lego_hub.messages import attached_device
from lego_hub.protocol import ERROR, MODE_INFO, MODE_INFO_REPLY, PORT_INFO, PORT_INFO_REPLY

# Informations demandées sur chaque mode
NAME, RAW, PCT, SI, SYMBOL, FORMAT = 0x00, 0x01, 0x02, 0x03, 0x04, 0x80
TYPES = ["int8", "int16", "int32", "float"]


def text(data: bytes) -> str:
    return data.split(b"\0")[0].decode("ascii", "replace")


async def main() -> int:
    ports: dict[int, int] = {}
    replies: asyncio.Queue[bytes] = asyncio.Queue()

    def on_notify(_, data: bytearray) -> None:
        if attached := attached_device(data):
            port, device = attached
            ports[port] = device
        elif data[2] in (PORT_INFO_REPLY, MODE_INFO_REPLY, ERROR):
            replies.put_nowait(bytes(data))

    async with connect(on_notify) as client:
        if client is None:
            return 1

        async def ask(kind: int, *args: int) -> bytes | None:
            """Contenu de la réponse, ou None si le hub refuse ou se tait."""
            while not replies.empty():
                replies.get_nowait()
            await send(client, message(kind, *args))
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
