IMAGE := lego-hub
DBUS := /run/dbus/system_bus_socket
PYTHON := docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE) python -m

.PHONY: build test dashboard car drive run ports sensors scan motors steering

build:
	docker build --target app -t $(IMAGE) .

# Tests automatiques, avec un hub simulé
test:
	docker build --target test -t $(IMAGE)-test .
	docker run --rm $(IMAGE)-test

# Tableau de bord, accessible seulement depuis ce PC. Les moteurs ne tournent
# que sur ordre donné dans la page.
dashboard: build
	docker run --rm -it -p 127.0.0.1:8000:8000 -v $(DBUS):$(DBUS) $(IMAGE) python -m dashboard.server

# Application (fait tourner les moteurs)
car: build
	docker run --rm -it -p 127.0.0.1:8000:8000 -v $(DBUS):$(DBUS) $(IMAGE) python -m car.server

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
