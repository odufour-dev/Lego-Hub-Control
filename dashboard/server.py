"""Serveur web : la page de chaque application, et un WebSocket pour le direct."""

import asyncio
import json
import os
import re
import secrets
import socket
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path

from aiohttp import WSCloseCode, WSMsgType, web

from dashboard.access import PhoneAccess
from dashboard.app import App
from dashboard.board import Board
from dashboard.session import Session

PORT = 8000
LAN_PORT = 8001  # entrée des téléphones, dans le conteneur ; publiée sur le port 8000
SEND_TIMEOUT = 2  # secondes avant d'abandonner une page qui ne lit plus

SESSION = web.AppKey("session", Session)
PAGES = web.AppKey("pages", set)
CHANGED = web.AppKey("changed", asyncio.Event)
LOCAL_PORT = web.AppKey("local_port", int)
PHONE = web.AppKey("phone", object)  # PhoneAccess, ou None sans réseau
PHONE_PAGES = web.AppKey("phone_pages", set)


def from_this_pc(request: web.Request) -> bool:
    """Vrai si la requête arrive par l'entrée réservée à ce PC.

    Se fier au port d'arrivée et non à l'adresse demandée : un autre appareil peut
    prétendre s'adresser à « localhost ».
    """
    transport = request.transport
    return transport is not None and transport.get_extra_info("sockname")[1] == request.app[LOCAL_PORT]


@web.middleware
async def guard(request: web.Request, handler):
    """Refuse les autres sites ouverts dans le navigateur, et les téléphones sans code.

    Sans ce contrôle, n'importe quelle page web pourrait commander le hub.
    """
    phone = request.app[PHONE]
    if from_this_pc(request):
        port = request.app[LOCAL_PORT]
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
    else:
        hosts = {phone.host} if phone else set()
    origin = request.headers.get("Origin")
    if request.host not in hosts:
        raise web.HTTPForbidden(text="Hôte refusé")
    if origin is not None and origin not in {f"http://{host}" for host in hosts}:
        raise web.HTTPForbidden(text="Origine refusée")
    if not from_this_pc(request):
        phone.check(request)
    return await handler(request)


async def phone_state(request: web.Request) -> web.Response:
    """État de l'accès des téléphones ; un téléphone n'en voit rien."""
    phone = request.app[PHONE]
    shown = phone is not None and from_this_pc(request)
    return web.json_response(phone.state() if shown else {"available": False, "open": False})


async def phone_change(request: web.Request) -> web.Response:
    """Ouvre ou coupe l'accès des téléphones, depuis ce PC seulement."""
    phone = request.app[PHONE]
    if phone is None or not from_this_pc(request):
        raise web.HTTPForbidden(text="Réservé au PC")
    try:
        wanted = (await request.json())["open"]
    except (ValueError, TypeError, KeyError):
        wanted = None
    if type(wanted) is not bool:
        raise web.HTTPBadRequest(text="Demande invalide")
    if wanted:
        phone.open()
    else:
        phone.close()  # live() ignore aussitôt leurs ordres
        await hang_up(request.app[PHONE_PAGES], WSCloseCode.POLICY_VIOLATION)
    return web.json_response(phone.state())


async def hang_up(pages: set, code: WSCloseCode) -> None:
    """Ferme des pages, sans attendre longtemps celles qui ne répondent plus."""

    async def close(page: web.WebSocketResponse) -> None:
        with suppress(TimeoutError):
            async with asyncio.timeout(SEND_TIMEOUT):
                await page.close(code=code)

    await asyncio.gather(*map(close, list(pages)))


async def always_check(_: web.Request, answer: web.StreamResponse) -> None:
    """Fait revérifier chaque fichier : sans cela, un navigateur garde l'ancien code."""
    answer.headers["Cache-Control"] = "no-cache"


async def live(request: web.Request) -> web.WebSocketResponse:
    """Envoie l'état du hub à la page et reçoit ses commandes."""
    page = web.WebSocketResponse(heartbeat=5)
    await page.prepare(request)
    app = request.app
    on_phone = not from_this_pc(request)
    app[PAGES].add(page)
    if on_phone:
        app[PHONE_PAGES].add(page)
    try:
        await page.send_json(app[SESSION].snapshot())
        async for received in page:
            if on_phone and not app[PHONE].allows(request):
                break  # accès coupé entre-temps
            if received.type == WSMsgType.TEXT:
                await command(app[SESSION], received.data)
    finally:
        app[PAGES].discard(page)
        app[PHONE_PAGES].discard(page)
    return page


async def command(session: Session, text: str) -> None:
    """Transmet un ordre reçu d'une page ; ignore ce qui n'en est pas un."""
    try:
        order = json.loads(text)
        action = order["action"]
    except (ValueError, TypeError, KeyError):
        return
    if action == "connect":
        session.hub.start()
    elif action == "disconnect":
        await session.hub.stop()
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
    await app[SESSION].hub.stop()


async def close_pages(app: web.Application) -> None:
    await hang_up(app[PAGES], WSCloseCode.GOING_AWAY)


def create_app(
    port: int = PORT,
    apps: Iterable[type[App]] = (Board,),
    phone: PhoneAccess | None = None,
) -> web.Application:
    """`port` : entrée réservée à ce PC. Toute autre est traitée comme venant du Wi-Fi,
    et refusée sans `phone`.

    `apps` : les applications, dont les pages sont servies ; la première a la main au départ.

    Un dossier `car/static` est servi sous `/<version>/car/static` : les adresses suivent
    l'organisation du code, donc les imports entre modules aussi.
    """
    apps = tuple(apps)

    # Nouvelle adresse des fichiers à chaque lancement : sans elle, un navigateur peut
    # mêler d'anciens fichiers à la nouvelle page. En tête du chemin, elle vaut aussi
    # pour les modules importés par un autre, dont l'adresse est relative.
    version = f"/v-{secrets.token_hex(4)}"

    def page(folder: Path):
        async def serve(_: web.Request) -> web.Response:
            text = (folder / "index.html").read_text(encoding="utf-8")
            text = re.sub(r'((?:src|href)=")(/\w+/static/)', rf"\1{version}\2", text)
            return web.Response(text=text, content_type="text/html")

        return serve

    async def page_list(_: web.Request) -> web.Response:
        """Pour les liens d'une page à l'autre."""
        return web.json_response([{"path": kind.page, "title": kind.title} for kind in apps])

    app = web.Application(middlewares=[guard])
    app[LOCAL_PORT] = port
    app[PHONE] = phone
    app[PHONE_PAGES] = set()
    app[PAGES] = set()
    app[CHANGED] = asyncio.Event()
    app[SESSION] = Session(app[CHANGED].set, apps)
    app.router.add_get("/live", live)
    app.router.add_get("/pages", page_list)
    app.router.add_get("/phone", phone_state)
    app.router.add_post("/phone", phone_change)
    for kind in apps:
        app.router.add_get(kind.page, page(kind.static))
        app.router.add_static(f"{version}/{kind.static.parent.name}/static", kind.static)
    app.on_response_prepare.append(always_check)
    app.cleanup_ctx.append(lifetime)
    app.on_shutdown.append(close_pages)
    return app


def main(apps: Iterable[type[App]] = (Board,), phone_page: str = Board.page) -> None:
    """`phone_page` : page ouverte par le QR code."""
    lan_ip = os.environ.get("LAN_IP")
    phone = PhoneAccess(lan_ip, PORT, phone_page) if lan_ip else None
    print(f"Tableau de bord : http://localhost:{PORT} (Ctrl+C pour quitter)")
    if phone is None:
        print("Pas de réseau local trouvé : l'accès depuis un téléphone n'est pas proposé.")
    # Docker publie PORT sur ce PC seulement, et LAN_PORT sur son adresse Wi-Fi
    entries = [PORT, LAN_PORT] if phone else [PORT]
    sockets = [socket.create_server(("", entry)) for entry in entries]
    web.run_app(create_app(apps=apps, phone=phone), sock=sockets, print=None)


if __name__ == "__main__":
    main()
