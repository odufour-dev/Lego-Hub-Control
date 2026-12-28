"""Direction : cherche les deux butées, puis se place par rapport au centre."""

import asyncio

from car.profiles import Profile
from lego_hub import connection
from lego_hub.commands import go_to, request_value, set_power, watch_position
from lego_hub.messages import position
from lego_hub.protocol import ERROR

POWER = 25  # puissance de recherche des butées, en %
# Butée : moins de PROGRESS degrés gagnés en STALL secondes. La position peut y
# trembler un peu, donc ne pas attendre qu'elle soit parfaitement figée.
PROGRESS = 3
STALL, MAX_TIME = 0.4, 4.0  # secondes
MIN_RANGE = 20  # en degrés : en dessous, la mesure n'est pas crédible


class Steering:
    """Direction du modèle ; center et half (demi-course) après calibrate()."""

    def __init__(self, profile: Profile):
        self.port, self.default_half = profile.steering, profile.steer_half
        self.client = None  # à renseigner une fois connecté
        self.position: int | None = None
        self.center = self.half = 0

    async def send(self, data: bytes) -> None:
        await connection.send(self.client, data)

    def on_notify(self, _, data: bytearray) -> None:
        measure = position(data)
        if measure and measure[0] == self.port:
            self.position = measure[1]
        elif data[2] == ERROR:
            print("  Erreur du hub :", data.hex(" "))

    async def find_stop(self, power: int) -> int | None:
        """Avance jusqu'au blocage ; None si aucune butée avant MAX_TIME."""
        clock = asyncio.get_running_loop().time
        sign = 1 if power > 0 else -1
        start = moved = clock()
        farthest = mark = self.position  # extrême atteint ; dernier progrès net
        trace = []
        try:
            await self.send(set_power(self.port, power))
            while clock() - start < MAX_TIME:
                await asyncio.sleep(0.02)
                if not trace or trace[-1][1] != self.position:
                    trace.append((clock() - start, self.position))
                farthest = max(farthest, self.position, key=lambda angle: angle * sign)
                if (farthest - mark) * sign >= PROGRESS:
                    mark, moved = farthest, clock()
                elif clock() - moved > STALL:
                    return farthest
            steps = trace[:: max(1, len(trace) // 40)]
            print("Relevé (s : degrés) :", "  ".join(f"{t:.2f}:{angle}" for t, angle in steps))
            return None
        finally:
            await self.release()

    async def prepare(self) -> bool:
        """Demande au hub la position de la direction, sans rien faire bouger."""
        await self.send(watch_position(self.port))
        await self.send(request_value(self.port))
        await asyncio.sleep(0.5)
        if self.position is None:
            print("Le hub ne donne pas la position de la direction.")
            return False
        return True

    def set_center(self) -> None:
        """Calibration à la main : les roues sont droites en ce moment."""
        self.center, self.half = self.position, self.default_half
        print(f"Direction : centre {self.center} deg, réglé à la main")

    async def calibrate(self) -> bool:
        await asyncio.sleep(1)
        if not await self.prepare():
            return False
        stops = []
        for power in (POWER, -POWER):
            stop = await self.find_stop(power)
            if stop is None:
                print(f"Pas de butée trouvée à {power} %, arrêt.")
                return False
            stops.append(stop)
            await asyncio.sleep(0.5)
        high, low = stops
        if high - low < MIN_RANGE:
            print(f"Course de {high - low} deg, trop faible : arrêt.")
            return False
        self.center, self.half = (high + low) // 2, (high - low) // 2
        print(f"Direction : butées {low} et {high} deg, centre {self.center} deg")
        return True

    async def turn(self, ratio: float) -> None:
        """Braque de -1 (butée basse) à +1 (butée haute), 0 = tout droit."""
        await self.send(go_to(self.port, self.center + round(ratio * self.half)))

    async def release(self) -> None:
        await self.send(set_power(self.port, 0))
