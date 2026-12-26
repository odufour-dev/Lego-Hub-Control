IMAGE := lego-hub
DBUS := /run/dbus/system_bus_socket

.PHONY: build run

build:
	docker build -t $(IMAGE) .

run: build
	docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE)
