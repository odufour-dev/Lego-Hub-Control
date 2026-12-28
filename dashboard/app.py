"""Ce qu'est une application : une page, et la façon dont elle commande le hub.

Pour en ajouter une, voir « Ajouter une application » dans docs/architecture.md.
"""

import asyncio
from pathlib import Path

from lego_hub.hub import Hub

# Un moteur s'arrête si la page ne renouvelle pas son ordre dans ce délai : elle
# peut se fermer ou se figer pendant qu'il tourne.
ORDER_LIFETIME = 0.5  # secondes


def clock() -> float:
    return asyncio.get_running_loop().time()


def deadline() -> float:
    """Échéance d'un ordre de moteur reçu maintenant."""
    return clock() + ORDER_LIFETIME


class App:
    """Modèle d'application : redéfinir seulement les méthodes utiles.

    Une seule application à la fois a la main sur le hub : celle de la dernière page
    utilisée. Session appelle ces méthodes ; elles n'ont pas à le vérifier.

    La règle à respecter : handle() note l'ordre et son échéance, deadline(), puis
    appelle hub.wake() ; apply() seul l'envoie, et envoie 0 une fois l'échéance passée.
    """

    page: str  # adresse de la page, comme "/voiture"
    title: str  # texte du lien vers la page
    static: Path  # dossier « static » de la page, avec son index.html
    # Ordres refusés tant qu'une autre application finit une manœuvre (`busy`)
    motor_actions: frozenset[str] = frozenset()

    def __init__(self, hub: Hub):
        self.hub = hub
        self.active = False  # vrai si l'application a la main ; tenu par Session

    @property
    def busy(self) -> bool:
        """Vrai pendant une manœuvre à finir même si la page change."""
        return False

    def snapshot(self) -> dict:
        """Ce que l'application ajoute à l'état envoyé à toutes les pages."""
        return {}

    def handle(self, order: dict) -> None:
        """Reçoit un ordre de la page. Son contenu n'est pas sûr : tout vérifier."""

    async def apply(self) -> None:
        """Transmet les ordres au hub ; appelée au moins toutes les ORDER_CHECK secondes."""

    def on_message(self, data: bytes) -> None:
        """Reçoit chaque trame du hub, même sans avoir la main."""

    def reset(self) -> None:
        """Pas de liaison : oublier les ordres, et ce qui dépendait du hub."""

    def enter(self) -> None:
        """L'application prend la main : oublier les ordres d'avant, pour que rien ne reparte."""

    async def leave(self) -> None:
        """L'application a perdu la main : ne rien laisser tourner."""
        await self.hub.stop_motors()
