"""Moteurs du tableau de bord : couplage, inversion, et ordres qui expirent."""

from dashboard.app import clock, deadline
from lego_hub.hub import CONNECTED, Hub

MAX_POWER = 100  # %


class Motors:
    """Un groupe est un moteur seul, ou deux moteurs couplés, désigné par ses ports."""

    def __init__(self, hub: Hub):
        self._hub = hub
        # (port, port, sens opposés) : gardé tant que le serveur tourne, car une
        # liaison perdue ne doit pas séparer deux moteurs liés mécaniquement
        self._couplings: list[tuple[int, int, bool]] = []
        self._inverted: set[int] = set()  # premier port des groupes inversés
        self._orders: dict[int, tuple[int, float]] = {}  # port -> puissance, échéance

    def snapshot(self) -> list[dict]:
        return [
            {
                "ports": list(group),
                "opposite": -1 in group.values(),
                "inverted": min(group) in self._inverted,
                "power": self._hub.powers.get(min(group), 0),
                "ready": all(map(self._hub.is_motor, group)),
            }
            for group in self._groups()
        ]

    def _group(self, port: int) -> dict[int, int]:
        """Sens (1 ou -1) du moteur et de celui qui lui est couplé, par port."""
        for first, second, opposite in self._couplings:
            if port in (first, second):
                return {first: 1, second: -1 if opposite else 1}
        return {port: 1}

    def _groups(self) -> list[dict[int, int]]:
        motors = filter(self._hub.is_motor, self._hub.ports)
        groups = {min(group): group for group in map(self._group, motors)}
        return [groups[first] for first in sorted(groups)]

    # Réglages

    def couple(self, ports: object, opposite: object) -> None:
        """Commande désormais deux moteurs ensemble."""
        if type(ports) is not list or type(opposite) is not bool:
            return
        if len(ports) != 2 or any(type(port) is not int for port in ports):
            return
        first, second = sorted(ports)
        free = all(self._hub.is_motor(p) and len(self._group(p)) == 1 for p in ports)
        if first != second and free:
            self._couplings.append((first, second, opposite))
            self._inverted -= {first, second}
            self._halt(first, second)

    def uncouple(self, port: object) -> None:
        for coupling in self._couplings:
            if type(port) is int and port in coupling[:2]:
                self._couplings.remove(coupling)
                self._inverted -= set(coupling[:2])
                self._halt(*coupling[:2])
                return

    def invert(self, ports: object, inverted: object) -> None:
        """Échange le + et le − d'un moteur, ou de deux moteurs couplés."""
        group = next((g for g in self._groups() if ports == list(g)), None)
        if group is None or type(inverted) is not bool:
            return
        if inverted:
            self._inverted.add(min(group))
        else:
            self._inverted.discard(min(group))
        self._halt(*group)

    def _halt(self, *ports: int) -> None:
        """Annule les ordres en cours : ils valaient pour l'ancien réglage."""
        for port in ports:
            if port in self._orders:
                self._orders[port] = (0, 0)
        self._hub.wake()
        self._hub.changed()

    # Ordres

    def order(self, ports: object, power: object, inverted: object) -> None:
        """Fait tourner un moteur, et celui qui lui est couplé, pour un court délai.

        `power` vaut pour le premier port du couple ; l'autre suit son sens.
        `inverted` est l'inversion connue de la page.
        """
        if type(power) is not int or abs(power) > MAX_POWER:
            return
        if type(ports) is not list or not ports or type(ports[0]) is not int:
            return
        group = self._group(ports[0])
        if ports != list(group) or inverted is not (min(group) in self._inverted):
            return  # ordre donné avant un changement de couplage ou d'inversion
        if self._hub.status != CONNECTED or not all(map(self._hub.is_motor, group)):
            return
        if inverted:
            power = -power
        end = deadline()
        self._orders.update({p: (power * sign, end) for p, sign in group.items()})
        self._hub.wake()

    def forget_orders(self) -> None:
        """N'envoie rien : ce qui tourne est arrêté par ailleurs."""
        self._orders.clear()

    async def apply(self) -> None:
        """Transmet les ordres, et arrête les moteurs à leur échéance."""
        now = clock()
        for port, (power, end) in list(self._orders.items()):
            await self._hub.set_power(port, power if now < end else 0)
