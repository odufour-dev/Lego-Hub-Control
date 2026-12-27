"""Câblage et réglages propres au modèle (set 42239)."""

PROPULSION = (0x32, 0x33)  # liés mécaniquement : toujours la même consigne
STEERING = 0x34
# Sens de marche et de braquage : changer le signe si le modèle part à l'envers
FORWARD_SIGN, RIGHT_SIGN = -1, 1

SPEED, SPEED_MIN, SPEED_MAX, SPEED_STEP = 30, 20, 50, 5  # en %
STEER_HALF = 94  # demi-course mesurée, en degrés : sert à la calibration à la main
STEER_LIMIT = 0.85  # part de la demi-course utilisée, pour ne pas forcer en butée
