IMAGE := lego-hub
DBUS := /run/dbus/system_bus_socket

.PHONY: build run ports motors steering

build:
	docker build -t $(IMAGE) .

run: build
	docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE)

ports: build
	docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE) python ports.py

motors: build
	docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE) python motors.py

steering: build
	docker run --rm -it -v $(DBUS):$(DBUS) $(IMAGE) python steering.py
