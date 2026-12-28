// Panneau de commande d'un moteur : puissance, sens, inversion, levier et bouton.

import { create, hex } from "./dom.js";
import { hold, isFollowing, release, releaseWith } from "./hold.js";
import { createLever } from "./lever.js";
import { order } from "./link.js";

const settings = new Map(); // port -> réglage, gardé quand les panneaux sont redessinés

/** Réglage d'un moteur, ou du couple dont il est le premier port. */
export function settingOf(port) {
  if (!settings.has(port)) settings.set(port, { power: 25, sign: 1, inverted: false });
  return settings.get(port);
}

/** Bouton à maintenir pour tourner à la puissance choisie. */
function runButton(panel, { ports, setting, lever, disabled, refresh }) {
  const start = () => {
    if (!setting.power) return;
    hold(button, { ports, setting, lever });
    refresh();
  };
  const button = create(panel, "button", {
    type: "button", className: "run", disabled, textContent: disabled ? "Moteur absent" : "Tourner (maintenir)",
  });
  button.addEventListener("pointerdown", (event) => {
    if (event.button === 0) start();
  });
  button.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) start();
  });
  releaseWith(button);
  button.addEventListener("contextmenu", (event) => event.preventDefault());
}

/** Panneau d'un moteur, ou de deux moteurs couplés. */
export function motorPanel({ ports, opposite, ready }) {
  const [port, partner] = ports;
  const setting = settingOf(port);
  const title = `${partner ? "Moteurs" : "Moteur"} ${ports.map(hex).join(" + ")}`;
  const panel = document.createElement("div");
  panel.className = "panel";
  panel.setAttribute("role", "group");
  panel.setAttribute("aria-label", title);

  const heading = create(panel, "div", { className: "line" });
  create(heading, "h3", { textContent: title });
  if (partner) {
    const button = create(heading, "button", { type: "button", className: "quiet", textContent: "Découpler" });
    button.addEventListener("click", () => order({ action: "uncouple", port }));
    create(panel, "p", {
      textContent: opposite
        ? `Sens opposés : le sens choisi vaut pour ${hex(port)}.` : "Couplés dans le même sens.",
    });
  }

  const label = create(panel, "label");
  const line = create(label, "span", { className: "line", textContent: "Puissance" });
  const chosen = create(line, "output", { textContent: `${setting.power} %` });
  const slider = create(label, "input", { type: "range", min: 0, max: 100, step: 5 });
  slider.addEventListener("input", () => {
    setting.power = Number(slider.value);
    refresh();
  });

  const senses = create(panel, "div", { className: "line", textContent: "Sens" });
  const choices = create(senses, "span");
  const radios = new Map();
  for (const [sign, text] of [[-1, " −  "], [1, " +"]]) {
    const choice = create(choices, "label");
    const radio = create(choice, "input", { type: "radio", name: `sens-${port}` });
    radios.set(sign, radio);
    radio.setAttribute("aria-label", sign < 0 ? "Sens moins" : "Sens plus");
    choice.append(text);
    radio.addEventListener("change", () => {
      release(); // ne pas inverser un moteur lancé
      setting.sign = sign;
    });
  }

  const inversion = create(panel, "label");
  const invert = create(inversion, "input", { type: "checkbox", className: "invert" });
  inversion.append(" Inverser le sens");
  invert.addEventListener("change", () => {
    release();
    order({ action: "invert", ports, inverted: invert.checked });
  });

  // tous les contrôles montrent le même réglage, quel que soit celui utilisé
  function refresh() {
    slider.value = setting.power;
    chosen.textContent = `${setting.power} %`;
    radios.get(setting.sign).checked = true;
    if (isFollowing(lever)) lever.value = setting.sign * setting.power;
  }
  const lever = createLever(panel, { ports, setting, disabled: !ready, refresh });
  refresh();

  const sent = create(panel, "div", { className: "line", textContent: "Envoyé au hub" });
  create(sent, "output", { className: "sent" });
  runButton(panel, { ports, setting, lever, disabled: !ready, refresh });
  return panel;
}
