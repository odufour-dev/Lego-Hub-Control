"""Appareils du hub : leur type, leur nom, et ce qu'il faut savoir pour s'en servir."""

LED_DEVICE = 0x17
LED_COLORS = range(11)  # 0 : éteinte ; toutes vérifiées sur le vrai hub
COLORS = {"rouge": 9, "vert": 6, "bleu": 3}

DEVICES = {
    0x01: "moteur moyen",
    0x02: "moteur de train",
    0x08: "lumières",
    0x14: "tension",
    0x15: "courant",
    0x17: "LED du hub",
    0x25: "capteur couleur/distance",
    0x26: "moteur Boost (encodeur)",
    0x27: "moteur interne Move Hub",
    0x28: "inclinaison Move Hub",
    0x2E: "grand moteur Technic",
    0x2F: "très grand moteur Technic",
    # Hub Technic Move : noms déduits de la description de ses ports
    0x39: "accéléromètre",
    0x3A: "gyroscope",
    0x3B: "inclinaison",
    0x3C: "température",
    0x56: "moteur",
    0x57: "moteur",
    0x58: "6 LED",
    0x59: "commande groupée PLAYVM",
    0x5C: "compteurs d'activité",
    0x5D: "orientation",
    0x5E: "gestes",
    0x5F: "gestes génériques",
}

# Les 6 LED blanches du Technic Move, vues de dessus, l'avant en haut. Chaque
# rangée donne les numéros des LED de gauche à droite : si une LED n'est pas à sa
# place dans le tableau de bord, échanger ici les numéros.
LIGHTS_DEVICE = 0x58
LIGHTS_MAP = {
    "Avant": (3, 2, 1, 0),
    "Arrière": (5, 4),
}

MOTORS = {0x01, 0x02, 0x26, 0x27, 0x2E, 0x2F, 0x56, 0x57}

# Capteurs du hub, qui envoient tous des entiers sur 16 bits.
# Axes : x vers l'avant, y vers la gauche, z vers le haut.
ACCELEROMETER = 0x39  # millièmes de g
GYROSCOPE = 0x3A  # degrés par seconde
TILT = 0x3B  # toujours à zéro sur le Technic Move : utiliser tilt()
TEMPERATURE = 0x3C  # dixièmes de degré Celsius
SENSORS = {ACCELEROMETER, GYROSCOPE, TILT, TEMPERATURE}
