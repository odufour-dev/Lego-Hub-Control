// Section « Direction » : calibration automatique, ou réglage des roues à la main.

import { byId } from "../../dashboard/static/dom.js";
import { RENEW, order } from "../../dashboard/static/link.js";

const STEERING = {
  absent: "Ce hub n'a pas les moteurs attendus : vérifie les réglages de la voiture.",
  needed: "À calibrer à chaque connexion : les roues avant vont tourner d'une butée à l'autre.",
  running: "Calibration en cours…",
  ready: "Calibrée.",
  preparing: "Lecture de la position…",
  manual: "Mets les roues bien droites, par petits appuis sur les boutons ou en les tournant doucement avec les doigts, puis valide.",
  centered: "Enregistrement du centre…",
  failed: "La calibration a échoué : le détail est affiché dans le terminal. Réessaie, ou calibre à la main.",
};

let nudging = null; // réglage à la main : { button, timer }

function stopNudge() {
  if (!nudging) return;
  clearInterval(nudging.timer);
  nudging.button.classList.remove("held");
  nudging = null;
  order({ action: "nudge", steer: 0 });
}

function startNudge(button) {
  stopNudge();
  const renew = () => order({ action: "nudge", steer: Number(button.dataset.nudge) });
  button.classList.add("held");
  nudging = { button, timer: setInterval(renew, RENEW) };
  renew();
}

/** Affiche l'étape en cours ; `car` n'est donné qu'une fois le hub connecté. */
export function showCalibration(car) {
  const manual = car?.calibration === "manual";
  if (!manual) stopNudge();
  byId("manual-tools").hidden = !manual;
  byId("steering").hidden = !car;
  if (!car) return;
  const text = STEERING[car.present ? car.calibration : "absent"];
  // zone annoncée par les lecteurs d'écran : ne l'écrire que si elle change
  if (byId("steering-text").textContent !== text) byId("steering-text").textContent = text;
  byId("calibrate").textContent = car.calibration === "ready" ? "Recalibrer" : "Calibrer la direction";
  const busy = !car.present || ["running", "preparing", "centered"].includes(car.calibration);
  byId("calibrate").disabled = busy;
  byId("manual").disabled = busy || manual;
}

for (const button of document.querySelectorAll("[data-nudge]")) {
  button.addEventListener("pointerdown", (event) => event.button === 0 && startNudge(button));
  button.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) startNudge(button);
  });
  for (const name of ["keyup", "blur"]) {
    button.addEventListener(name, () => nudging?.button === button && stopNudge());
  }
  button.addEventListener("contextmenu", (event) => event.preventDefault());
}
for (const name of ["pointerup", "pointercancel", "blur", "pagehide"]) addEventListener(name, stopNudge);
document.addEventListener("visibilitychange", stopNudge);
byId("manual").addEventListener("click", () => order({ action: "manual" }));
byId("center").addEventListener("click", () => order({ action: "center" }));
byId("calibrate").addEventListener("click", () => order({ action: "calibrate" }));
