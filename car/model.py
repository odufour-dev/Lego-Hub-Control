"""Câblage et réglages propres au modèle (set 42239)."""

PROPULSION = (0x32, 0x33)  # liés mécaniquement : toujours la même consigne
STEERING = 0x34
# Sens de marche et de braquage : changer le signe si le modèle part à l'envers
FORWARD_SIGN, RIGHT_SIGN = -1, 1
