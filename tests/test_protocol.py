from lego_hub import protocol


def test_commandes():
    assert protocol.request_property(protocol.PROP_BATTERY).hex() == "0500010605"
    assert protocol.set_led(0x3F, 9).hex() == "0800813f11510009"
    assert protocol.set_power(0x32, 25).hex() == "0800813211510019"
    assert protocol.set_power(0x32, -25).hex() == "08008132115100e7"
    assert protocol.go_to(0x34, -30).hex() == "0e008134110de2ffffff1e287f00"
    assert protocol.watch_position(0x34).hex() == "0a004134020100000001"
    assert protocol.request_value(0x34).hex() == "0500213400"


def test_description():
    def describe(frame):
        return protocol.describe(bytes.fromhex(frame))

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
    assert protocol.position(position) == (0x34, -120)
    assert protocol.position(branche) is None
    assert protocol.attached_device(branche) == (0x34, 0x57)
    assert protocol.attached_device(debranche) is None
