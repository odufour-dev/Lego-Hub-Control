"""Accès depuis un autre appareil du Wi-Fi, protégé par un code."""

import hmac
import secrets

import segno
from aiohttp import web

COOKIE = "hub_code"
CODE = web.AppKey("code", str)
REFUSED = """<!DOCTYPE html>
<html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Accès refusé</title>
<h1>Accès refusé</h1>
<p>Scanne le QR code affiché dans le terminal, ou ouvre l'un des liens qui l'accompagnent.
Le code change à chaque lancement.</p>
</html>"""


def new_code() -> str:
    return secrets.token_urlsafe(16)


@web.middleware
async def code_required(request: web.Request, handler):
    """Exige le code, donné une fois dans l'adresse puis gardé dans un cookie.

    Il est demandé aussi sur ce PC : un autre appareil peut prétendre s'adresser à
    « localhost », le serveur ne saurait pas les distinguer.
    """

    def valid(code: str) -> bool:
        return hmac.compare_digest(code.encode(errors="replace"), request.app[CODE].encode())

    if valid(request.query.get("code", "")):
        # retirer le code de l'adresse, pour qu'il ne reste pas à l'écran
        answer = web.HTTPSeeOther("/" + request.path.lstrip("/"))
        answer.set_cookie(COOKIE, request.app[CODE], httponly=True, samesite="Lax")
        raise answer
    if not valid(request.cookies.get(COOKIE, "")):
        raise web.HTTPForbidden(text=REFUSED, content_type="text/html")
    return await handler(request)


def qr_code(text: str) -> str:
    """QR code pour le terminal, en noir sur blanc quel que soit son thème."""
    rows = [list(row) for row in segno.make(text, micro=False).matrix_iter(border=2)]
    if len(rows) % 2:
        rows.append([0] * len(rows[0]))
    ink = {0: 231, 1: 16}  # blanc et noir de la palette du terminal
    return "\n".join(  # deux rangées par ligne : la couleur du haut, puis celle du fond
        "".join(f"\x1b[38;5;{ink[bool(up)]};48;5;{ink[bool(down)]}m▀" for up, down in zip(*pair)) + "\x1b[0m"
        for pair in zip(rows[::2], rows[1::2])
    )
