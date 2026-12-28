// Levier d'un panneau de moteur.

import { create } from "./dom.js";
import { hold, isHeld, releaseWith, renewNow } from "./hold.js";

const GRAB = 16; // px autour du centre où l'on saisit la poignée

/** Levier à ressort : le moteur suit sa position, et s'arrête quand on le lâche. */
export function createLever(panel, { ports, setting, disabled, refresh }) {
  const lever = create(panel, "input", {
    type: "range", className: "lever", min: -100, max: 100, step: 5, disabled,
  });
  lever.value = 0;
  lever.setAttribute("aria-label", "Levier : puissance et sens");
  const scale = create(panel, "div", { className: "line scale" });
  for (const text of ["−100 %", "Levier (maintenir)", "+100 %"]) create(scale, "span", { textContent: text });

  const start = () => {
    setting.power = 0;
    hold(lever, { ports, setting, lever });
    refresh();
  };
  lever.addEventListener("pointerdown", (event) => {
    const box = lever.getBoundingClientRect();
    const distance = Math.abs(event.clientX - box.left - box.width / 2);
    // un clic au bout de la piste ne doit pas lancer le moteur à fond
    if (event.button === 0 && distance <= GRAB) start();
  });
  lever.addEventListener("keydown", (event) => {
    if (event.key === "Tab") return;
    if (!event.key.startsWith("Arrow")) event.preventDefault();
    else if (!isHeld(lever)) start();
  });
  lever.addEventListener("input", () => {
    if (!isHeld(lever)) {
      lever.value = 0; // poignée non saisie, ou déjà lâchée
      return;
    }
    const position = Number(lever.value);
    setting.power = Math.abs(position);
    if (position) setting.sign = Math.sign(position);
    refresh();
    renewNow();
  });
  releaseWith(lever);
  lever.addEventListener("contextmenu", (event) => event.preventDefault());
  return lever;
}
