"""Page web de conduite de la voiture, sur la base du tableau de bord."""

from pathlib import Path

from car.session import CarSession
from dashboard import server

OPTIONS = {"session": CarSession, "page": Path(__file__).parent / "static"}

if __name__ == "__main__":
    server.main("Mode voiture", **OPTIONS)
