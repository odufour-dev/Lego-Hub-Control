# Lego Hub Control

Piloter un hub LEGO Technic Move depuis un PC Linux, en Bluetooth, avec Docker.

Le projet est développé avec le hub du set 42239. Il permet aujourd'hui de lire
l'état du hub, de décrire ses ports et de conduire le modèle au clavier. Un
tableau de bord web est en construction (voir les
[milestones](https://github.com/odufour-dev/Lego-Hub-Control/milestones)).

Projet personnel, sans lien avec le groupe LEGO.

## Installation

Testé sous Debian 12. Il faut un PC avec Bluetooth, Docker, Git et Make :

```bash
sudo apt install docker.io git make bluez
sudo usermod -aG docker "$USER"   # puis fermer et rouvrir la session
sudo systemctl enable --now bluetooth
```

Puis récupérer le projet et construire l'image :

```bash
git clone https://github.com/odufour-dev/Lego-Hub-Control.git
cd Lego-Hub-Control
make build
```

Python et ses bibliothèques restent dans le conteneur.

## Première connexion

1. Fermer l'application LEGO sur le téléphone : le hub n'accepte qu'une
   connexion à la fois.
2. Lancer `make run`.
3. Appuyer sur le bouton vert du hub : son voyant clignote en blanc.

Le programme affiche les ports, le firmware et la batterie, puis la LED du hub
passe au rouge, au vert et au bleu. L'appairage se fait tout seul, une fois par
PC.

## Commandes

| Commande | Effet | Moteurs |
|---|---|---|
| `make test` | tests automatiques, sans hub | non |
| `make test-pages` | essais des pages dans un navigateur, sans hub | non |
| `make dashboard` | tableau de bord web et page voiture | **sur ordre** |
| `make run` | informations du hub et test de sa LED | non |
| `make ports` | description détaillée des ports | non |
| `make sensors` | mesures brutes des capteurs | non |
| `make scan` | liste des appareils Bluetooth visibles | non |
| `make motors` | essai des moteurs un par un | **oui** |
| `make steering` | calibration de la direction | **oui** |
| `make range` | roues qui tournent jusqu'à la perte de la liaison : les garder en l'air | **oui** |
| `make drive` | conduite au clavier | **oui** |

> **Attention :** avant une commande qui fait tourner les moteurs, poser le
> modèle sur un support, roues en l'air. `make drive` commence par calibrer la
> direction ; le modèle peut être posé au sol une fois l'aide des touches
> affichée.

### Tableau de bord

`make dashboard`, puis ouvrir <http://localhost:8000>. La page n'est accessible
que depuis ce PC, sauf si on l'[ouvre à un téléphone](#depuis-un-téléphone). Elle affiche l'état de la liaison, les ports du hub et ses mesures
en direct : batterie, température, rotation, inclinaison et accélération.
Survoler une courbe donne les valeurs passées.

Elle règle aussi la couleur de la LED du hub et l'intensité de chacune des 6 LED
blanches. Si l'une d'elles n'est pas au bon endroit sur la page, corriger
`LIGHTS_MAP` dans `lego_hub/devices.py`.

Elle commande enfin les moteurs, avec un panneau par moteur :
puissance de 0 à 100 %, sens, et bouton à maintenir pour tourner. Un levier
règle les deux à la fois : saisir sa poignée au centre, puis la déplacer ; il
revient au centre et arrête le moteur quand on le lâche. Le moteur
s'arrête en une demi-seconde environ si la page se ferme ou se fige.

Deux moteurs peuvent être couplés, dans le même sens ou en sens opposés.
« Inverser le sens » échange le + et le − d'un panneau, donc des deux moteurs
s'ils sont couplés. Ces réglages sont à refaire à chaque lancement de
`make dashboard`, et (dé)coupler deux moteurs annule leur inversion.

> **Attention :** sur le set 42239, les moteurs `0x32` et `0x33` sont liés
> mécaniquement. Les coupler dans le même sens avant de les faire tourner.

Garder les roues en l'air pour les essais.

### Page voiture

Le lien « Voiture », en haut du tableau de bord, mène à la page de conduite. Le
hub reste connecté et la direction calibrée quand on passe d'une page à l'autre.
Une seule page à la fois commande les moteurs : en changer les arrête.

À chaque connexion, cliquer d'abord sur « Calibrer la direction » : les roues avant tournent d'une butée à
l'autre, puis se redressent. La conduite n'est possible qu'ensuite.

Si cela échoue, « Calibrer à la main » : mettre les roues droites avec les deux
boutons, ou avec les doigts, puis valider.

| Touche | Action |
|---|---|
| flèches ou ZQSD (maintenir) | avancer, reculer, braquer |
| `E` ou `+` / `A` ou `-` | accélérer / ralentir |
| `Maj` (maintenir) et déplacer le pointeur | conduite progressive |
| espace | stop |

La vitesse se règle aussi avec un curseur, entre les limites du profil (20 et 50 %
pour « Batmobile »). Des boutons à l'écran font la même chose. Relâcher arrête la voiture et redresse
les roues. La voiture s'arrête aussi en une demi-seconde environ si la page se
ferme ou se fige.

La voiture se conduit aussi à la souris ou au touchpad : maintenir `Maj` et
déplacer le pointeur, sans cliquer. À la verticale, la puissance va de la limite
basse du profil à la vitesse réglée. À l'horizontale, les roues braquent
progressivement. Relâcher `Maj` arrête la voiture ; lever le doigt du touchpad ne
suffit pas, car le navigateur ne le voit pas.

Sur un écran tactile, appuyer dans le pavé puis glisser, sans `Maj` : lever le
doigt arrête la voiture. Sur un téléphone tenu à la verticale, le pavé remplace
les boutons.

La touche est `Maj` et non espace, car beaucoup de PC coupent le touchpad tant
qu'une touche de frappe est enfoncée.

Les phares et les feux arrière s'allument sur la même page. Avec les feux
automatiques, les feux arrière passent à 100 % pendant une seconde à l'arrêt, et
pendant toute la marche arrière.

#### Adapter la page à une autre voiture

« Réglages de la voiture », en bas de la page, contient les profils : moteurs de
propulsion et de direction, sens, vitesses, LED. Le profil « Batmobile » est
celui du set 42239. « Enregistrer comme nouveau profil » part des valeurs
affichées. Changer de profil arrête la voiture et demande une nouvelle
calibration.

Les profils sont enregistrés dans `profils/voitures.json`, à commiter pour les
retrouver sur un autre PC. `make drive` et `make steering` utilisent le profil
actif. Les engins à chenilles ne sont pas pris en charge.

### Depuis un téléphone

Sur la page du PC, « Ouvrir sur un téléphone » affiche un QR code, à scanner avec un
téléphone connecté au même Wi-Fi. Le PC reste allumé et à portée du hub, car c'est
lui qui lui parle. Le lien contient un code : quiconque l'a peut commander les
moteurs. « Couper l'accès » déconnecte les téléphones et rend le code inutilisable.
L'accès est toujours fermé au lancement.

N'ouvrir l'accès que sur un réseau de confiance : la liaison n'est pas chiffrée. Le
bouton n'apparaît que si le PC était sur un réseau au lancement ; après un changement
de réseau, relancer `make dashboard`. Si l'adresse trouvée n'est pas la bonne, à cause
d'un VPN par exemple : `make dashboard LAN_IP=<adresse du PC>`. Un réseau « invité »
empêche souvent les appareils de se joindre.

### Conduite au clavier, dans le terminal

| Touche | Action |
|---|---|
| haut / bas (maintenir) | avancer / reculer |
| gauche / droite | braquer d'un cran |
| `c` | roues droites |
| `+` / `-` | vitesse |
| espace | stop |
| `q` | quitter |

Les moteurs s'arrêtent peu après le relâchement de la touche. Ils se sont
aussi arrêtés presque aussitôt en coupant la radio du PC. Une vraie sortie de
portée n'a pas été essayée, et le hub pourrait alors mettre jusqu'à 6 s à réagir :
garder le modèle à proximité.

### Observer l'arrêt sans liaison

`make range` fait tourner les roues jusqu'à la perte de la liaison, 3 minutes au
plus : les garder en l'air. La portée dépassant souvent un logement, on peut
couper la radio du PC depuis un second terminal :
`/usr/sbin/rfkill list` donne le numéro de `hci0`, puis `rfkill block <numéro>`
la coupe et `rfkill unblock <numéro>` la rétablit. Tout le Bluetooth du PC est
coupé entre-temps. Vérifier la coupure avec `bluetoothctl show`, qui doit
indiquer `Powered: no` : sur un IdeaPad, l'interrupteur `ideapad_bluetooth` se
dit bloqué sans rien couper.

## En cas de problème

- **« Aucun hub LEGO trouvé »** : le hub s'est sans doute éteint. Relancer la
  commande, puis appuyer sur le bouton vert.
- **« Connexion 1/5 échouée »** : c'est un blocage occasionnel, le programme
  réessaie seul. Si le voyant s'éteint, rappuyer sur le bouton vert.
- **Tous les essais échouent** : supprimer l'appairage, il sera recréé à la
  connexion suivante. `bluetoothctl devices` donne l'adresse du hub, puis
  `bluetoothctl remove <adresse>`.
- **Le hub reste introuvable** : `make scan` liste tous les appareils Bluetooth
  visibles pendant 45 s.

## Contribuer

Le projet suit le GitHub Flow : une issue, une branche, une pull request. Les
conventions et l'organisation du code sont décrites dans [CLAUDE.md](CLAUDE.md),
qui sert aussi de contexte à Claude Code. [docs/architecture.md](docs/architecture.md)
explique le trajet d'un ordre, de la page au moteur, et comment ajouter une application.

Pour travailler sur un autre PC, trois choses sont à refaire, car elles ne sont
pas dans le dépôt : la connexion à GitHub (`gh auth login`, après
`sudo apt install gh`), l'appairage du hub, et les réglages personnels de Claude.
