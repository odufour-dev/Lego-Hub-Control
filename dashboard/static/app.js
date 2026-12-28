// Point d'entrée du tableau de bord : répartit l'état du hub entre ses sections.

import { showLed } from "./led.js";
import { showLights } from "./lights.js";
import { startLink } from "./link.js";
import { showMotors } from "./motors.js";
import { showPorts } from "./ports.js";
import { showTelemetry } from "./telemetry.js";

startLink(({ status, ports = [], telemetry, motors = [], led = null, lights = null }) => {
  showMotors(motors);
  showLed(led);
  showLights(lights);
  showTelemetry(status === "connected" ? telemetry : null);
  showPorts(ports);
});
