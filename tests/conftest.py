import asyncio
import os
import pty
import select
import sys

import pytest
from fake_hub import FakeHub
from fast_loop import FastLoop

from car import profiles
from lego_hub import connection


@pytest.fixture(autouse=True)
def profile_file(monkeypatch, tmp_path):
    """Fichier de profils vide : les tests ne dépendent pas de ceux de l'utilisateur."""
    path = tmp_path / "voitures.json"
    monkeypatch.setattr(profiles, "PATH", path)
    return path


@pytest.fixture
def hub(monkeypatch):
    """Hub simulé, branché à la place du Bluetooth."""
    fake = FakeHub()
    monkeypatch.setattr(connection, "BleakScanner", fake)
    monkeypatch.setattr(connection, "BleakClient", fake.client)
    return fake


@pytest.fixture
def run():
    """Exécute une coroutine avec l'horloge simulée."""

    def runner(coroutine):
        with asyncio.Runner(loop_factory=FastLoop) as loop:
            return loop.run(coroutine)

    return runner


@pytest.fixture
def keyboard(monkeypatch):
    """Faux terminal ; renvoie une fonction qui tape des touches."""
    master, slave = pty.openpty()
    stdin = os.fdopen(slave, "r")
    monkeypatch.setattr(sys, "stdin", stdin)

    def press(keys: bytes) -> None:
        os.write(master, keys)
        # le terminal livre les touches en temps réel, pas en temps simulé
        assert select.select([slave], [], [], 5)[0], "touche non reçue"

    yield press
    stdin.close()
    os.close(master)
