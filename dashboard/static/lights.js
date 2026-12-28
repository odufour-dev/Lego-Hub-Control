// Les 6 LED blanches du hub, disposées comme sur le boîtier.

import { byId, create } from "./dom.js";
import { order } from "./link.js";

let layout = ""; // disposition déjà affichée
let lights = []; // dernier état reçu, une entrée par LED

function lightsOrder(leds, intensity) {
  if (leds.length) order({ action: "lights", leds, intensity });
}

const chosenIntensity = () => Number(byId("intensity").value);

function lightButton({ led }, row, index) {
  const button = document.createElement("button");
  button.type = "button";
  button.dataset.name = `LED ${led}, ${row.name.toLowerCase()}, n° ${index + 1} depuis la gauche`;
  create(button, "span", { textContent: `LED ${led}` });
  create(button, "b");
  button.addEventListener("click", () => {
    const lit = lights.find((light) => light.led === led).intensity > 0;
    lightsOrder([led], lit ? 0 : chosenIntensity());
  });
  return button;
}

/** Affiche les LED selon la disposition donnée par le serveur, vue de dessus. */
export function showLights(rows) {
  byId("lights").hidden = !rows;
  if (!rows) return;
  lights = rows.flatMap((row) => row.leds);
  const wanted = JSON.stringify(rows.map(({ name, leds }) => [name, leds.map(({ led }) => led)]));
  if (wanted !== layout) {
    layout = wanted;
    byId("lights-map").replaceChildren(...rows.map((row) => {
      const line = document.createElement("div");
      create(line, "span", { className: "row-name", textContent: row.name });
      const buttons = create(line, "div", { className: "row" });
      buttons.append(...row.leds.map((light, index) => lightButton(light, row, index)));
      return line;
    }));
  }
  document.querySelectorAll("#lights-map button").forEach((button, index) => {
    const { intensity } = lights[index];
    const text = intensity ? `${intensity} %` : "éteinte";
    button.setAttribute("aria-pressed", String(intensity > 0));
    button.setAttribute("aria-label", `${button.dataset.name} : ${text}`);
    button.style.setProperty("--intensity", `${intensity}%`);
    button.querySelector("b").textContent = text;
  });
}

byId("intensity").addEventListener("input", () => {
  byId("intensity-value").textContent = `${chosenIntensity()} %`;
  lightsOrder(lights.filter(({ intensity }) => intensity > 0).map(({ led }) => led), chosenIntensity());
});
byId("lights-on").addEventListener("click", () => lightsOrder(lights.map(({ led }) => led), chosenIntensity()));
byId("lights-off").addEventListener("click", () => lightsOrder(lights.map(({ led }) => led), 0));
