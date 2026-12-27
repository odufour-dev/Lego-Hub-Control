"""Lance le tableau de bord, complété par la page de la voiture."""

from pathlib import Path

from car.session import PAGE, CarSession
from dashboard import server

OPTIONS = {
    "session": CarSession,
    "extra_pages": {PAGE: ("Voiture", Path(__file__).parent / "static")},
}

if __name__ == "__main__":
    server.main(**OPTIONS)
