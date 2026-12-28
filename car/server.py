"""Lance le serveur web avec toutes les applications : tableau de bord et voiture."""

import sys

from car.app import Car
from dashboard import server
from dashboard.board import Board

APPS = (Board, Car)  # la première a la main au lancement

if __name__ == "__main__":
    try:
        server.main(APPS, phone_page=Car.page)
    except ValueError as error:  # fichier de profils abîmé
        sys.exit(str(error))
