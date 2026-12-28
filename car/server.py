"""Lance le tableau de bord, complété par la page de la voiture."""

import sys
from pathlib import Path

from car.session import PAGE, CarSession
from dashboard import server

OPTIONS = {
    "session": CarSession,
    "extra_pages": {PAGE: ("Voiture", Path(__file__).parent / "static")},
}

if __name__ == "__main__":
    try:
        server.main(phone_page=PAGE, **OPTIONS)
    except ValueError as error:  # fichier de profils abîmé
        sys.exit(str(error))
