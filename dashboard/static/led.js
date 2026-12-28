// Couleur de la LED du hub.

import { byId, create } from "./dom.js";
import { order } from "./link.js";

const COLORS = [ // numéro attendu par le hub, nom, teinte affichée
  [0, "éteinte", "linear-gradient(45deg, transparent 46%, currentcolor 46% 54%, transparent 54%)"], [1, "rose", "#ff7ac0"], [2, "violet", "#9141ff"],
  [3, "bleu", "#1f5bff"], [4, "bleu clair", "#5ab4ff"], [5, "cyan", "#35e0d0"],
  [6, "vert", "#1fb83a"], [7, "jaune", "#ffd91f"], [8, "orange", "#ff8a1f"],
  [9, "rouge", "#e8202a"], [10, "blanc", "#ffffff"],
];

export function showLed(led) {
  byId("led").hidden = !led;
  document.querySelectorAll("#colors button").forEach((button, index) => {
    button.setAttribute("aria-pressed", String(led?.color === COLORS[index][0]));
  });
}

for (const [color, name, shade] of COLORS) {
  const button = create(byId("colors"), "button", { type: "button", title: name });
  button.setAttribute("aria-label", name);
  button.style.background = shade;
  button.addEventListener("click", () => order({ action: "led", color }));
}
