"""Serveur web du tableau de bord : une page, et un WebSocket pour le direct."""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path

from aiohttp import WSCloseCode, WSMsgType, web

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
) -> web.Application:
    """`extra_pages` : pages d'une application, par adresse, avec leur titre et leur dossier.

    Le dossier d'une page est servi sous `<adresse>/static`.
    """
    pages = {"/": ("Tableau de bord", STATIC)} | (extra_pages or {})

    def page(folder: Path):
        async def serve(_: web.Request) -> web.FileResponse:
            return web.FileResponse(folder / "index.html")

        return serve

    async def page_list(_: web.Request) -> web.Response:
        """Pour les liens d'une page à l'autre."""
        return web.json_response([{"path": path, "title": pages[path][0]} for path in pages])

    app = web.Application(middlewares=[local_only])
    app[HOSTS] = frozenset({f"localhost:{port}", f"127.0.0.1:{port}"})
    app[PAGES] = set()
    app[CHANGED] = asyncio.Event()
    app[SESSION] = session(app[CHANGED].set)
    app.router.add_get("/live", live)
    app.router.add_get("/pages", page_list)
    for path, (_, folder) in pages.items():
        app.router.add_get(path, page(folder))
        app.router.add_static(f"{path.rstrip('/')}/static", folder)
    app.cleanup_ctx.append(lifetime)
    app.on_shutdown.append(close_pages)
    return app


def main(**options) -> None:
    print(f"Tableau de bord : http://localhost:{PORT} (Ctrl+C pour quitter)")
    # Le conteneur écoute partout, mais Docker ne publie le port que sur le PC
    web.run_app(create_app(**options), port=PORT, print=None)


if __name__ == "__main__":
    main()
