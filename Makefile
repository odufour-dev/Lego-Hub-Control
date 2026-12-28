IMAGE := lego-hub
DBUS := /run/dbus/system_bus_socket
PROFILS := $(CURDIR)/profils:/app/profils
# Adresse de ce PC sur le réseau local ; à préciser si besoin : make phone LAN_IP=…
LAN_IP = $(shell ip -4 route get 192.0.2.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')
PYTHON := docker run --rm -it -v $(DBUS):$(DBUS) -v $(PROFILS):ro $(IMAGE) python -m

.PHONY: build test dashboard phone drive run ports sensors scan motors steering range

build:
	docker build --target app -t $(IMAGE) .

# Tests automatiques, avec un hub simulé
test:
	docker build --target test -t $(IMAGE)-test .
	docker run --rm $(IMAGE)-test

# Tableau de bord et page voiture, accessibles seulement depuis ce PC. Les moteurs ne tournent
# que sur ordre donné dans la page.
dashboard: build
	docker run --rm -it -p 127.0.0.1:8000:8000 -v $(DBUS):$(DBUS) -v $(PROFILS) $(IMAGE) python -m car.server

# Les mêmes pages, ouvertes aussi aux appareils du Wi-Fi qui ont le code affiché
phone: build
	@test -n "$(LAN_IP)" || { echo "Adresse du PC introuvable : make phone LAN_IP=…"; exit 1; }
	@docker run --rm -it -p 127.0.0.1:8000:8000 -p $(LAN_IP):8000:8000 -e LAN_IP=$(LAN_IP) \
		-v $(DBUS):$(DBUS) -v $(PROFILS) $(IMAGE) python -m car.server

# Application (fait tourner les moteurs)
drive: build
	$(PYTHON) car.drive

# Outils de test et de debug, sans moteurs
run: build
	$(PYTHON) tools.info

ports: build
	$(PYTHON) tools.ports

sensors: build
	$(PYTHON) tools.sensors

scan: build
	$(PYTHON) tools.scan

# Outils de test et de debug, qui font tourner les moteurs
motors: build
	$(PYTHON) tools.motors

steering: build
	$(PYTHON) tools.steering

range: build
	$(PYTHON) tools.range
