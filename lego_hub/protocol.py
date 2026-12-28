"""Vocabulaire du protocole LWP3 : les numéros communs aux trames envoyées et reçues.

Les trames se construisent dans commands.py et se décodent dans messages.py.
"""

# Types de messages
HUB_PROPERTY, HUB_ATTACHED_IO, ERROR = 0x01, 0x04, 0x05
PORT_INFO, MODE_INFO, INPUT_FORMAT = 0x21, 0x22, 0x41
PORT_INFO_REPLY, MODE_INFO_REPLY, PORT_VALUE = 0x43, 0x44, 0x45
PORT_OUTPUT = 0x81
# Propriétés du hub
PROP_FIRMWARE, PROP_BATTERY = 0x03, 0x06
# Modes des moteurs
MODE_POWER, MODE_POS = 0, 2
