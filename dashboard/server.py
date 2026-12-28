"""Serveur web du tableau de bord : une page, et un WebSocket pour le direct."""

import asyncio
import json
import os
import re
import secrets
from collections.abc import Callable
from pathlib import Path

from aiohttp import WSCloseCode, WSMsgType, web

from dashboard.access import CODE, code_required, new_code, qr_code
from dashboard.session import Session

PORT = 8000
STATIC = Path(__file__).parent / "static"
SEND_TIMEOUT = 2  # secondes avant d'abandonner une page qui ne lit plus

SESSION = web.AppKey("session", Session)
PAGES = web.AppKey("pages", set)
CHANGED = web.AppKey("changed", asyncio.Event)
HOSTS = web.AppKey("hosts", frozenset)


@web.middleware
async def local_only(request: web.Request, handler):
    """Refuse les requêtes venues d'un autre site ouvert dans le navigateur.

    Sans ce contrôle, n'importe quelle page web pourrait commander le hub.
    """
    hosts = request.app[HOSTS]
    origin = request.headers.get("Origin")
    if request.host not in hosts:
        raise web.HTTPForbidden(text="Hôte refusé")
    if origin is not None and origin not in {f"http://{host}" for host in hosts}:
        raise web.HTTPForbidden(text="Origine refusée")
    return await handler(request)


async def always_check(_: web.Request, answer: web.StreamResponse) -> None:
    """Fait revérifier chaque fichier : sans cela, un navigateur garde l'ancien code."""
    answer.headers["Cache-Control"] = "no-cache"


async def live(request: web.Request) -> web.WebSocketResponse:
    """Envoie l'état du hub à la page et reçoit ses commandes."""
    page = web.WebSocketResponse(heartbeat=5)
    await page.prepare(request)
    app = request.app
    app[PAGES].add(page)
    try:
        await page.send_json(app[SESSION].snapshot())
        async for received in page:
            if received.type == WSMsgType.TEXT:
                await command(app[SESSION], received.data)
    finally:
        app[PAGES].discard(page)
    return page


async def command(session: Session, text: str) -> None:
    try:
        order = json.loads(text)
        action = order["action"]
    except (ValueError, TypeError, KeyError):
        return
    if action == "connect":
        session.start()
    elif action == "disconnect":
        await session.stop()
    else:
        session.handle(order)


async def send(page: web.WebSocketResponse, state: dict) -> None:
    try:
        async with asyncio.timeout(SEND_TIMEOUT):
            await page.send_json(state)
    except (TimeoutError, ConnectionError):
        pass  # page fermée ou figée : le heartbeat la retirera


async def broadcast(app: web.Application) -> None:
    """Envoie chaque changement d'état à toutes les pages ouvertes."""
    while True:
        await app[CHANGED].wait()
        app[CHANGED].clear()
        state = app[SESSION].snapshot()
        await asyncio.gather(*(send(page, state) for page in list(app[PAGES])))


async def lifetime(app: web.Application):
    task = asyncio.create_task(broadcast(app))
    yield
    task.cancel()
    await app[SESSION].stop()


async def close_pages(app: web.Application) -> None:
    for page in list(app[PAGES]):
        await page.close(code=WSCloseCode.GOING_AWAY)


def create_app(
    port: int = PORT,
    session: Callable[[Callable[[], None]], Session] = Session,
    extra_pages: dict[str, tuple[str, Path]] | None = None,
    lan_ip: str | None = None,
    code: str | None = None,
) -> web.Application:
    """`lan_ip` : adresse de ce PC sur le Wi-Fi, pour l'ouvrir aux autres appareils avec `code`.

    `extra_pages` : pages d'une application, par adresse, avec leur titre et leur dossier.

    Le dossier d'une page est servi sous `<adresse>/static`.
    """
    pages = {"/": ("Tableau de bord", STATIC)} | (extra_pages or {})

    version = secrets.token_hex(4)  # nouvelle adresse des fichiers à chaque lancement

    def page(folder: Path):
        async def serve(_: web.Request) -> web.Response:
            # sans elle, un navigateur peut mêler d'anciens fichiers à la nouvelle page
            text = (folder / "index.html").read_text(encoding="utf-8")
            text = re.sub(r'((?:src|href)="/[^"]*static/[^"?]+)"', rf'\1?v={version}"', text)
            return web.Response(text=text, content_type="text/html")

        return serve

    async def page_list(_: web.Request) -> web.Response:
        """Pour les liens d'une page à l'autre."""
        return web.json_response([{"path": path, "title": pages[path][0]} for path in pages])

    if lan_ip and not code:
        raise ValueError("Un accès par le Wi-Fi exige un code.")
    app = web.Application(middlewares=[local_only, code_required] if code else [local_only])
    if code:
        app[CODE] = code
    names = {"localhost", "127.0.0.1"} | ({lan_ip} if lan_ip else set())
    app[HOSTS] = frozenset(f"{name}:{port}" for name in names)
    app[PAGES] = set()
    app[CHANGED] = asyncio.Event()
    app[SESSION] = session(app[CHANGED].set)
    app.router.add_get("/live", live)
    app.router.add_get("/pages", page_list)
    for path, (_, folder) in pages.items():
        app.router.add_get(path, page(folder))
        app.router.add_static(f"{path.rstrip('/')}/static", folder)
    app.on_response_prepare.append(always_check)
    app.cleanup_ctx.append(lifetime)
    app.on_shutdown.append(close_pages)
    return app


def main(phone_page: str = "/", **options) -> None:
    """`phone_page` : page ouverte par le QR code."""
    if lan_ip := os.environ.get("LAN_IP"):  # make phone
        code = new_code()
        options |= {"lan_ip": lan_ip, "code": code}
        link = f"http://{lan_ip}:{PORT}{phone_page}?code={code}"
        print(qr_code(link))
        print(f"Téléphone, sur le même Wi-Fi : scanne ce QR code, ou ouvre {link}")
        print(f"Ce PC : http://localhost:{PORT}/?code={code}")
        print("Ce code permet de commander les moteurs : ne le partage pas. Ctrl+C pour quitter.")
    else:
        print(f"Tableau de bord : http://localhost:{PORT} (Ctrl+C pour quitter)")
    # Le conteneur écoute partout, mais Docker ne publie le port que sur le PC, et
    # avec `make phone` sur son adresse Wi-Fi
    web.run_app(create_app(**options), port=PORT, print=None)


if __name__ == "__main__":
    main()
