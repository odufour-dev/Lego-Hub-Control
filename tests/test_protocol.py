import pytest

from lego_hub import commands, messages, protocol


def test_commandes():
    assert commands.request_property(protocol.PROP_BATTERY).hex() == "0500010605"
    assert commands.set_led(0x3F, 9).hex() == "0800813f11510009"
    assert commands.set_lights(0x35, range(6), 100).hex() == "090081351151003f64"
    assert commands.set_lights(0x35, [4], 0).hex() == "090081351151001000"
    assert commands.set_power(0x32, 25).hex() == "0800813211510019"
    assert commands.set_power(0x32, -25).hex() == "08008132115100e7"
    assert commands.go_to(0x34, -30).hex() == "0e008134110de2ffffff1e287f00"
    assert commands.watch_position(0x34).hex() == "0a004134020100000001"
    assert commands.select_mode(0x3A, 0).hex() == "0a00413a000100000000"
    assert commands.request_value(0x34).hex() == "0500213400"


def test_description():
    def describe(frame):
        return messages.describe(bytes.fromhex(frame))

    assert describe("060001060664") == "Batterie : 100 %"
    assert describe("090001030600000218") == "Firmware : 1.8.02.0000"
    assert describe("0f0004000101000000001000000010") == "Port 0x00 : moteur moyen"
    assert describe("0500040100") == "Port 0x01 : débranché"
    assert describe("0500058105") == "Erreur du hub : 05 00 05 81 05"
    assert describe("0500823f0a") is None


def test_lecture():
    position = bytes.fromhex("0800453488ffffff")
    branche = bytes.fromhex("0f0004340157000000000000000000")
    debranche = bytes.fromhex("0500043400")
    assert messages.position(position) == (0x34, -120)
    assert messages.position(branche) is None
    assert messages.sensor_values(bytes.fromhex("0a0045389cff0000ec03")) == (-100, 0, 1004)
    assert messages.attached_device(branche) == (0x34, 0x57)
    assert messages.attached_device(debranche) is None


def test_batterie():
    assert messages.battery_level(bytes.fromhex("060001060638")) == 56
    assert messages.battery_level(bytes.fromhex("0800453488ffffff")) is None


@pytest.mark.parametrize(
    "acceleration, attendu",
    [  # relevé sur le vrai hub, modèle tenu à la main
        ((-28, -79, 1007), (-2, -4)),  # à plat
        ((477, -54, 889), (28, -3)),  # avant levé
        ((-543, -31, 850), (-33, -2)),  # avant baissé
        ((-52, 611, 797), (-3, 37)),  # penché à droite
        ((-101, -531, 852), (-6, -32)),  # penché à gauche
        ((17, 28, -990), (1, 178)),  # sur le toit
    ],
)
def test_inclinaison(acceleration, attendu):
    assert messages.tilt(*acceleration) == attendu
