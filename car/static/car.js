// Point d'entrée de la page voiture : répartit l'état du hub entre ses sections.

import { byId } from "../../dashboard/static/dom.js";
import { startLink } from "../../dashboard/static/link.js";
import { showCalibration } from "./calibration.js";
import { showDriving } from "./driving.js";
import { showLighting } from "./lighting.js";
import { showProfiles } from "./profiles.js";
import { showSpeed } from "./speed.js";

startLink(({ status, telemetry, motors = [], car }) => {
  const connected = status === "connected";
  if (car) showSpeed(car); // absent si le serveur ne répond plus
  showLighting(connected, car);
  showProfiles(car, motors.flatMap(({ ports }) => ports));
  showDriving(connected && car.calibration === "ready");
  showCalibration(connected ? car : null);
  if (!connected) return;
  byId("power").textContent = `${car.power} %`;
  byId("battery").textContent = telemetry.battery === null ? "–" : `${telemetry.battery} %`;
});
