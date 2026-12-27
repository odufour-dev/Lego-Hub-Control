"""Pilotage du modèle au clavier."""

import asyncio
import os
import re
import signal
import sys
import termios
import tty

from car.profiles import SPEED_STEP, Garage, Profile
from car.steering import Steering
from lego_hub.connection import connect
from lego_hub.protocol import set_power

STEER_STEPS = 4  # crans par côté
# Un terminal ne signale pas le relâchement d'une touche : on coupe quand les
# répétitions cessent. La première tarde (~0,5 s), les suivantes sont rapides.
FIRST_HOLD, REPEAT_GAP, REPEAT_HOLD = 0.8, 0.15, 0.3
IDLE_QUIT = 300  # secondes sans touche avant de libérer le hub

KEYS = re.compile(rb"\x1b[\[O][A-D]|[^\x1b]")
HELP = """
  haut / bas       avancer / reculer (maintenir)
  gauche / droite  braquer d'un cran      c  roues droites
  + / -            vitesse                espace  stop      q  quitter
"""


class Controls:
    def __init__(self, now: float, profile: Profile):
        self.profile = profile
        self.direction = self.steps = 0
        self.speed = profile.speed_start
        self.last_key, self.hold = now, FIRST_HOLD
        self.quit = False

    def press(self, key: bytes, now: float) -> None:
        if self.power(now) == 0:  # à tester avant de changer le délai
            self.direction = 0  # une autre touche ne doit pas relancer les moteurs
        self.hold = REPEAT_HOLD if now - self.last_key < REPEAT_GAP else FIRST_HOLD
        self.last_key = now
        arrow = key[-1:] if key[:1] == b"\x1b" else b""
        if arrow == b"A":
            self.direction = 1
        elif arrow == b"B":
            self.direction = -1
        elif arrow == b"C":
            self.steps = min(self.steps + 1, STEER_STEPS)
        elif arrow == b"D":
            self.steps = max(self.steps - 1, -STEER_STEPS)
        elif key == b"c":
            self.steps = 0
        elif key == b"+":
            self.speed = min(self.speed + SPEED_STEP, self.profile.speed_max)
        elif key == b"-":
            self.speed = max(self.speed - SPEED_STEP, self.profile.speed_min)
        elif key == b" ":
            self.direction = 0
        elif key == b"q":
            self.direction, self.quit = 0, True

    def power(self, now: float) -> int:
        if now - self.last_key > self.hold:
            return 0
        return self.direction * self.speed

    def steer(self) -> float:
        return self.steps / STEER_STEPS * self.profile.steer_limit / 100 * self.profile.right_sign


async def drive(client, steering: Steering, profile: Profile) -> None:
    loop = asyncio.get_running_loop()
    fd = sys.stdin.fileno()
    controls = Controls(loop.time(), profile)

    def on_input() -> None:
        data = os.read(fd, 1024)
        if not data:
            controls.quit = True
        for key in KEYS.findall(data):
            controls.press(key, loop.time())

    await steering.turn(0)
    print(HELP)
    termios.tcflush(fd, termios.TCIFLUSH)  # oublie les touches d'avant
    loop.add_reader(fd, on_input)
    power, ratio, shown = 0, 0.0, None
    try:
        while not controls.quit:
            if not client.is_connected:
                print("\nLiaison perdue avec le hub.")
                return
            now = loop.time()
            if now - controls.last_key > IDLE_QUIT:
                print("\nInactif, je libère le hub.")
                return
            if (wanted := controls.power(now)) != power:
                power = wanted
                for port, value in profile.propulsion_power(power).items():
                    await steering.send(set_power(port, value))
            if (wanted_ratio := controls.steer()) != ratio:
                ratio = wanted_ratio
                await steering.turn(ratio)
            state = (power, controls.speed, controls.steps)
            if state != shown:
                shown = state
                print(
                    f"\r  moteurs {power:+4d} %   vitesse {controls.speed} %"
                    f"   direction {controls.steps:+d}/{STEER_STEPS}  ",
                    end="",
                    flush=True,
                )
            await asyncio.sleep(0.03)
    finally:
        loop.remove_reader(fd)
        print()


async def main() -> int:
    if not sys.stdin.isatty():
        print("Le pilotage a besoin d'un terminal (docker run -it).")
        return 1
    loop, task = asyncio.get_running_loop(), asyncio.current_task()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, task.cancel)

    settings = termios.tcgetattr(sys.stdin)
    tty.setcbreak(sys.stdin)
    try:
        profile = Garage().active
        print(f"Profil : {profile.name}")
        steering = Steering(profile)
        async with connect(steering.on_notify) as client:
            if client is None:
                return 1
            steering.client = client
            try:
                print("Calibration de la direction...")
                if not await steering.calibrate():
                    return 1
                await drive(client, steering, profile)
            finally:
                if client.is_connected:
                    for port in profile.propulsion:
                        await steering.send(set_power(port, 0))
                    await steering.release()
                    await asyncio.sleep(0.3)
                    print("Moteurs arrêtés.")
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except (KeyboardInterrupt, asyncio.CancelledError):
        sys.exit(130)
