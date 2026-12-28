# Lego Hub Control

Piloter un hub LEGO « Technic Move » (set 42239) depuis un PC Linux, en
Bluetooth, avec Docker. À terme : un tableau de bord web pour expérimenter avec
toutes les sorties du boîtier.

Échanges, documentation, commentaires, commits, issues et PR en français.

## Commandes

| Commande | Effet | Moteurs |
|---|---|---|
| `make build` | construit l'image Docker | non |
| `make test` | tests automatiques, avec un hub simulé | non |
| `make test-pages` | essais des pages dans un vrai navigateur, avec le hub simulé | non |
| `make dashboard` | tableau de bord web et page voiture, sur `http://localhost:8000` | **sur ordre** |
| `make run` | infos du hub et test de sa LED | non |
| `make ports` | décrit les ports (lecture seule) | non |
| `make sensors` | mesures brutes des capteurs (lecture seule) | non |
| `make scan` | liste les appareils Bluetooth visibles | non |
| `make motors` | fait tourner chaque moteur brièvement | **oui** |
| `make steering` | calibre la direction | **oui** |
| `make range` | roues qui tournent jusqu'à la perte de la liaison | **oui** |
| `make drive` | conduite au clavier | **oui** |

Python s'exécute dans le conteneur : rien à installer sur l'hôte. Le conteneur
utilise le BlueZ de l'hôte par le socket D-Bus.

## Sécurité : essais sur le vrai hub

- Avant de lancer une commande qui fait bouger un moteur, demander l'accord de
  l'utilisateur et la confirmation que les roues sont en l'air.
- Tout code qui démarre un moteur l'arrête dans un `finally`.
- Les ports `0x32` et `0x33` sont liés mécaniquement : toujours la même consigne.
  Le tableau de bord, générique, ne l'impose pas : les y coupler avant de les
  faire tourner.
- Commencer à faible puissance (25 %) et sur une durée courte.
- L'utilisateur doit appuyer sur le bouton vert du hub : lancer d'abord
  l'écoute, le prévenir ensuite, et prévoir un délai large.

## Organisation du code

`docs/architecture.md` décrit le trajet d'un ordre, ce qui arrête les moteurs et
comment ajouter une application. Le tenir à jour.

Quatre familles à ne pas mélanger :

- **générique** (`lego_hub/`) : tout ce qui vaut pour n'importe quel montage ;
  n'importe rien des autres. `commands.py` construit les trames, `messages.py` les
  décode, `devices.py` décrit les appareils, `connection.py` ouvre la liaison
  Bluetooth et `hub.py` la suit : c'est par lui que partent les ordres ;
- **tableau de bord** (`dashboard/`) : serveur web et page générique, qui ne
  dépendent que de `lego_hub/`. `app.py` définit ce qu'est une application, et
  `session.py` donne la main à une seule à la fois. Le serveur refuse les requêtes
  venues d'un autre site : garder ce contrôle, car la page commande les moteurs. Le
  Wi-Fi arrive par un port séparé, fermé au lancement, où `access.py` exige un code : ne jamais s'y
  fier à l'adresse demandée, qu'un appareil peut imiter. Un ordre de moteur expire
  en 0,5 s s'il n'est pas renouvelé : une page fermée ou figée ne laisse rien tourner ;
- **application** (`car/`) : la voiture, propre au modèle, comme les moteurs couplés
  et la direction. Câblage, sens de marche et limites forment un profil
  (`profiles.py`), enregistré dans `profils/voitures.json` et modifiable depuis
  la page : ne pas écrire ces valeurs ailleurs. `server.py` lance le serveur avec
  toutes les applications, `app.py` est celle de la voiture, `wheels.py` calibre et
  braque, `lighting.py` décide des LED à allumer. `dashboard/` n'importe rien de `car/` ;
- **outils** (`tools/`) : test et debug, à conserver.

Le JavaScript des pages est en modules, sans framework ni compilation. `app.js` et
`car.js` sont les points d'entrée : ils reçoivent l'état du hub et le répartissent
entre les modules, un par section. Un module déclare ce qu'il importe ; son en-tête
dit à quoi il sert. Les fichiers sont servis à une adresse qui suit celle du code et
change à chaque lancement : garder des imports relatifs.

`tests/` contient les tests automatiques, lancés aussi sur chaque PR. Le hub
simulé (`fake_hub.py`) reproduit ce qui a été observé sur le vrai : le compléter
à chaque découverte. `tests/pages/` agit sur les pages comme l'utilisateur, au
clavier, à la souris et au doigt, dans Chromium : l'image prend environ 1 Go. Pour
un bug, écrire d'abord le test qui échoue.

## Méthode de travail : GitHub Flow

1. Partir d'une issue. Proposer les nouvelles issues et milestones à
   l'utilisateur, et attendre son accord avant de les créer.
2. Créer une branche courte depuis `main` à jour : `<préfixe>/<numéro>-<sujet>`
   (voir les conventions ci-dessous).
3. Lancer `make test`, et `make test-pages` si les pages ou le serveur changent, puis ouvrir une PR avec `Closes #<numéro>`, qui dit ce qui a été vérifié, et si
   c'était sur le vrai hub ou en simulation.
4. L'utilisateur relit et fusionne (squash). Claude ne fusionne jamais et ne
   pousse jamais sur `main`.

### Conventions de nommage

Commits au format [Conventional Commits](https://www.conventionalcommits.org/fr/v1.0.0/) :
`<type>(<portée facultative>): <description>`, type en anglais, description en
français. Le titre de la PR suit le même format, car il peut devenir celui du
commit sur `main` lors du squash.

| Branche | Types de commit | Usage |
|---|---|---|
| `feature/` | `feat` | nouvelle fonctionnalité |
| `bugfix/` | `fix` | correction |
| `docs/` | `docs` | documentation seule |
| `refactor/` | `refactor` | réorganisation, même comportement |
| `chore/` | `chore`, `test`, `ci`, `build` | configuration, tests, outillage |

Exemple : branche `bugfix/42-arret-moteurs`, commit
`fix(car): arrête les moteurs quand la liaison se coupe`.

Le dépôt est public : ni secret, ni adresse Bluetooth, ni donnée personnelle.

Toute information utile à la suite va dans un fichier versionné ou une issue,
jamais dans la mémoire locale de Claude : le projet se travaille sur plusieurs
ordinateurs.

## Ce que l'on sait du hub

Protocole : [LEGO Wireless Protocol 3](https://github.com/lego/lego-ble-wireless-protocol-docs),
utilisé directement avec `bleak`.

| Port | Rôle |
|---|---|
| `0x32`, `0x33` | propulsion |
| `0x34` | direction |
| `0x35` | 6 LED blanches : un bit par LED, puis l'intensité en % ; emplacements dans `LIGHTS_MAP` |
| `0x36` | `PLAYVM`, commande groupée à étudier (issue #12) |
| `0x37` | température, en dixièmes de degré |
| `0x38` | accéléromètre, en mg : x vers l'avant, y vers la gauche, z vers le haut |
| `0x39` | gyroscope, en degrés par seconde, mêmes axes |
| `0x3a` | inclinaison : toujours à zéro, la calculer avec `tilt()` |
| `0x3b` | orientation, non étudiée |
| `0x3c` | tension de la batterie |
| `0x3f` | LED du hub : couleurs 0 (éteinte) à 10 |

- Une connexion réussie prend moins de 2 s, mais elle se bloque parfois à la
  découverte des services. Cause inconnue ; `connect()` réessaie.
- Le hub exige un appairage, créé automatiquement. Le conserver : les
  connexions sont plus fiables avec.
- Le zéro des moteurs peut changer quand le hub s'éteint : recalibrer la
  direction à chaque session.
- Le hub n'envoie la position d'un moteur que si elle a changé depuis son
  dernier envoi, même d'une session à l'autre : la demander explicitement.
- Lire les capteurs à la demande (`select_mode()` puis `request_value()`), 10
  fois par seconde : la liaison a tenu 2 min ainsi. S'abonner à tous les
  capteurs dès la connexion l'a coupée en 3 s environ, 4 fois sur 4. Cause
  inconnue : en les ajoutant un par un, elle a tenu.
- Si le programme s'interrompt, la liaison se ferme et les roues s'arrêtent tout
  de suite. Elles s'arrêtent aussi presque aussitôt si la radio du PC est coupée
  (`rfkill`), sans déconnexion envoyée par Linux.
- Vraie sortie de portée : non testée. À la connexion, la liaison est déclarée
  perdue après 0,42 s de silence, mais le hub fait passer ce délai à 6 s environ
  6 s plus tard : les roues pourraient tourner jusque-là. À la coupure de la radio,
  la puce du PC a pu prévenir le hub, ce que l'essai ne permet pas de savoir.
- Après une coupure de la radio, le hub avait perdu la position de ses moteurs.
- Le hub déclare certaines sorties en lecture seule alors qu'elles se pilotent
  (sa LED, par exemple).
