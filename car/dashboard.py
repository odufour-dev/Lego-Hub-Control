"""Tableau de bord du modèle : signale quels moteurs sont liés mécaniquement."""

from car.model import PROPULSION
from dashboard import server

if __name__ == "__main__":
    server.main(linked=(PROPULSION,))
