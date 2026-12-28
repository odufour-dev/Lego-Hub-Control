"""Accès des téléphones du Wi-Fi : fermé au départ, puis protégé par un code."""

import hmac
import secrets

import segno
from aiohttp import web

COOKIE = "hub_code"
REFUSED = """<!DOCTYPE html>
<html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Accès refusé</title>
<h1>Accès refusé</h1>
<p>Sur le PC, clique sur « Ouvrir sur un téléphone », puis scanne le QR code.
Il change à chaque ouverture de l'accès.</p>
</html>"""


class PhoneAccess:
    """`page` : celle qu'ouvre le QR code, sur l'adresse `lan_ip` de ce PC."""

    def __init__(self, lan_ip: str, port: int, page: str = "/"):
        self.host, self.page = f"{lan_ip}:{port}", page
        self.code: str | None = None  # None : accès fermé

    def open(self) -> None:
        self.code = self.code or secrets.token_urlsafe(16)

    def close(self) -> None:
        self.code = None

    def state(self) -> dict:
        """Pour la page du PC seulement : contient le code."""
        if self.code is None:
            return {"available": True, "open": False}
        link = f"http://{self.host}{self.page}?code={self.code}"
        qr = segno.make(link, micro=False).svg_data_uri(scale=6, border=4, dark="#000", light="#fff")
        return {"available": True, "open": True, "link": link, "qr": qr}

    def _valid(self, code: str) -> bool:
        return self.code is not None and hmac.compare_digest(code.encode(errors="replace"), self.code.encode())

    def allows(self, request: web.Request) -> bool:
        return self._valid(request.cookies.get(COOKIE, ""))

    def check(self, request: web.Request) -> None:
        """Exige le code, donné une fois dans l'adresse puis gardé dans un cookie."""
        if self._valid(request.query.get("code", "")):
            # retirer le code de l'adresse, pour qu'il ne reste pas à l'écran
            answer = web.HTTPSeeOther("/" + request.path.lstrip("/"))
            answer.set_cookie(COOKIE, self.code, httponly=True, samesite="Lax")
            raise answer
        if not self.allows(request):
            raise web.HTTPForbidden(text=REFUSED, content_type="text/html")
