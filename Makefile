IMAGE := lego-hub
DBUS := /run/dbus/system_bus_socket
PYTHON := docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE) python -m

.PHONY: build test drive run ports scan motors steering

build:
	docker build --target app -t $(IMAGE) .

# Tests automatiques, avec un hub simulé
test:
	docker build --target test -t $(IMAGE)-test .
	docker run --rm $(IMAGE)-test

# Application (fait tourner les moteurs)
drive: build
	$(PYTHON) car.drive

# Outils de test et de debug, sans moteurs
run: build
	$(PYTHON) tools.info

ports: build
	$(PYTHON) tools.ports

scan: build
	$(PYTHON) tools.scan

# Outils de test et de debug, qui font tourner les moteurs
motors: build
	$(PYTHON) tools.motors

steering: build
	$(PYTHON) tools.steering
