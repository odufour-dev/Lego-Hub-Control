IMAGE := lego-hub
DBUS := /run/dbus/system_bus_socket

.PHONY: build run ports

build:
	docker build -t $(IMAGE) .

run: build
	docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE)

ports: build
	docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE) python ports.py
