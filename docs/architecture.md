# Architecture

Ce document décrit le trajet d'un ordre, de la page au moteur, puis comment ajouter
une application.

## Qui fait quoi

| Fichier | Rôle |
|---|---|
| `lego_hub/protocol.py`, `devices.py` | numéros du protocole ; appareils du hub |
| `lego_hub/commands.py`, `messages.py` | trames envoyées ; trames reçues |
| `lego_hub/connection.py` | connexion Bluetooth |
| `lego_hub/hub.py`, `measures.py` | liaison suivie, envoi des ordres ; lecture des capteurs |
| `dashboard/server.py`, `access.py` | serveur web ; accès des téléphones |
| `dashboard/session.py` | donne la main à une application et lui transmet les ordres |
| `dashboard/app.py` | modèle d'application (`App`) |
| `dashboard/board.py`, `motors.py` | application « tableau de bord » |
| `car/app.py`, `wheels.py`, `steering.py`, `lighting.py`, `profiles.py` | application « voiture » |

## Trajet d'un ordre

Exemple : une touche maintenue sur la page voiture.

1. **La page** envoie `{"action": "drive", …}` par le WebSocket `/live`, et le
   renouvelle tant que la touche est maintenue.
2. **`server.py`** vérifie d'où vient la requête, puis passe l'ordre à `Session`.
3. **`Session.handle()`** le transmet à l'application qui a la main, et à elle seule.
4. **`Car.handle()`** vérifie son contenu et le note, avec une échéance à 0,5 s. Rien
   n'est encore envoyé. `hub.wake()` signale qu'un ordre attend.
5. **`Hub`** tourne en boucle, au moins toutes les 0,05 s. À chaque tour, il appelle
   `Session`, qui arrête d'abord ce qu'a laissé une application sans la main, puis
   appelle `apply()` de celle qui l'a.
6. **`Car.apply()`** calcule la puissance voulue maintenant, 0 si l'échéance est
   passée, et appelle `hub.set_power()`.
7. **`Hub.set_power()`** envoie la trame si la puissance a changé.

Au retour, `hub.changed()` fait envoyer le nouvel état à toutes les pages.

## Ce qui arrête les moteurs

| Situation | Arrêt |
|---|---|
| touche relâchée | la page envoie un ordre nul |
| page fermée ou figée, téléphone hors réseau ou accès coupé | l'ordre expire : `apply()` envoie 0 |
| changement de page | `leave()` de l'application qui perd la main |
| changement de profil de la voiture | `Car.apply()`, avant tout nouvel ordre |
| déconnexion, erreur ou arrêt du programme | `finally` de `Hub._obey()` |
| liaison perdue | le hub lui-même ; voir ce que l'on en sait dans `CLAUDE.md` |

Une calibration commencée se termine même si la page change : `busy` est vrai
pendant ce temps, et l'autre page ne peut pas commander les moteurs.

## Ajouter une application

1. Créer un dossier à la racine, avec un `__init__.py`, une classe dérivée de `App`,
   et la page dans `static/index.html`. L'ajouter aux `COPY` du `Dockerfile`.

   ```python
   """Application « tourner » : un moteur tourne tant qu'on le demande."""

   from pathlib import Path

   from dashboard.app import App, clock, deadline

   MOTOR = 0x32  # à coupler à 0x33 sur la voiture : ils sont liés mécaniquement


   class Turn(App):
       page = "/tourner"
       title = "Tourner"
       static = Path(__file__).parent / "static"

       def __init__(self, hub):
           super().__init__(hub)
           self.until = 0.0

       def handle(self, order):
           if order.get("action") == "turn":
               self.until = deadline()  # note l'ordre, sans rien envoyer
               self.hub.wake()

       async def apply(self):
           await self.hub.set_power(MOTOR, 25 if clock() < self.until else 0)

       def reset(self):
           self.until = 0.0

       def enter(self):
           self.until = 0.0  # un ordre d'avant ne doit pas repartir
   ```

2. L'ajouter à `APPS`, dans `car/server.py`, en gardant `Board` : la page `/` sert
   aussi à retrouver le serveur. Le lien entre les pages suit tout seul.
3. Écrire la page en partant de `car/static/index.html` : garder l'en-tête, que
   `startLink()` met à jour, et des adresses comme `/tourner/static/page.js`, où
   `tourner` est le nom du dossier. Le script importe `startLink()`, `order()` et
   `RENEW` de `../../dashboard/static/link.js`. `startLink()` ouvre la liaison et
   demande la main ; `order({ action: "turn" })`, répété toutes les `RENEW` ms tant
   que le bouton est maintenu, fait tourner le moteur.

Les méthodes possibles sont décrites dans `dashboard/app.py`. Trois règles :

- seule `apply()` envoie des ordres au hub, avec `leave()` ;
- un ordre qui fait tourner un moteur a une échéance, que la page renouvelle ;
- un moteur commandé sans passer par `hub.set_power()` doit être signalé dans
  `hub.powers`, pour être arrêté à la fin, et arrêté dans `leave()`.

`tests/test_apps.py` essaie une application semblable : s'en inspirer pour les tests.
