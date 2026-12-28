IMAGE := lego-hub
DBUS := /run/dbus/system_bus_socket
PROFILS := $(CURDIR)/profils:/app/profils
# Adresse de ce PC sur le réseau local ; à préciser si besoin : make dashboard LAN_IP=…
LAN_IP = $(shell ip -4 route get 192.0.2.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p')
PYTHON := docker run --rm -it -v $(DBUS):$(DBUS) -v $(PROFILS):ro $(IMAGE) python -m

.PHONY: build test test-pages dashboard drive run ports sensors scan motors steering range

build:
	docker build --target app -t $(IMAGE) .

# Tests automatiques, avec un hub simulé
test:
	docker build --target test -t $(IMAGE)-test .
	docker run --rm $(IMAGE)-test

# Essais des pages dans un vrai navigateur, avec un hub simulé
test-pages:
	docker build --target test-pages -t $(IMAGE)-test-pages .
	docker run --rm --shm-size=1g $(IMAGE)-test-pages

# Tableau de bord et page voiture. Les moteurs ne tournent que sur ordre donné dans la page.
# Le port 8000 du conteneur n'est publié que sur ce PC. Le 8001, publié sur le réseau local,
# refuse tout tant que l'accès d'un téléphone n'est pas ouvert depuis la page.
dashboard: build
	docker run --rm -it -p 127.0.0.1:8000:8000 $(if $(LAN_IP),-p $(LAN_IP):8000:8001 -e LAN_IP=$(LAN_IP)) \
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
