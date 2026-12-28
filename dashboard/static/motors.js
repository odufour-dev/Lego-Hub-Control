// Liste des panneaux de moteur, et formulaire qui en couple deux.

import { byId, hex } from "./dom.js";
import { release } from "./hold.js";
import { order } from "./link.js";
import { motorPanel, settingOf } from "./motor-panel.js";

let panels = ""; // panneaux déjà affichés

/** Affiche les moteurs, d'après le dernier état envoyé par le serveur. */
export function showMotors(motors) {
  const wanted = JSON.stringify(motors.map(({ ports, opposite, ready }) => [ports, opposite, ready]));
  const fresh = wanted !== panels;
  if (fresh) {
    panels = wanted;
    release(); // les boutons vont être remplacés
    byId("motors").hidden = !motors.length;
    byId("panels").replaceChildren(...motors.map(motorPanel));
    const free = motors.filter(({ ports }) => ports.length === 1).map(({ ports }) => ports[0]);
    byId("coupling").hidden = free.length < 2;
    for (const id of ["first", "second"]) {
      byId(id).replaceChildren(...free.map((port) => new Option(hex(port), port)));
    }
    byId("second").selectedIndex = 1;
    checkCoupling();
  }
  document.querySelectorAll("#panels .panel").forEach((panel, index) => {
    const { ports, power, inverted } = motors[index];
    panel.querySelector(".sent").textContent = `${power} %`;
    const setting = settingOf(ports[0]);
    if (setting.inverted === inverted && !fresh) return;
    release(); // changée depuis une autre page, peut-être pendant un appui
    setting.inverted = inverted;
    panel.querySelector(".invert").checked = inverted;
  });
}

function checkCoupling() {
  const same = byId("first").value === byId("second").value;
  byId("second").setCustomValidity(same ? "Choisis deux moteurs différents." : "");
}

byId("coupling").addEventListener("change", checkCoupling);
byId("coupling").addEventListener("submit", (event) => {
  event.preventDefault();
  const ports = [byId("first"), byId("second")].map((select) => Number(select.value));
  order({ action: "couple", ports, opposite: byId("opposite").value === "1" });
});
