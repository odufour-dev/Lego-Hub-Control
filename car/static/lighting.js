// Section « Lumières » : phares, feux arrière et feux automatiques.

import { byId } from "../../dashboard/static/dom.js";
import { order } from "../../dashboard/static/link.js";
import { onPress } from "./press.js";

const lamps = [...document.querySelectorAll("[data-light]")];

export function showLighting(connected, { lighting, rear_now } = {}) {
  byId("lighting").hidden = !connected;
  if (!connected) return;
  for (const item of lamps) {
    const value = lighting[item.dataset.light];
    if (item.tagName === "BUTTON") item.setAttribute("aria-pressed", String(value));
    else if (item.tagName === "OUTPUT") item.textContent = `${value} %`;
    else if (!item.matches(":active")) item.value = value; // ne pas gêner un réglage en cours
  }
  byId("rear-now").textContent = `Feux arrière : ${rear_now ? `${rear_now} %` : "éteints"}`;
}

for (const item of lamps) {
  const send = (value) => order({ action: "lighting", settings: { [item.dataset.light]: value } });
  if (item.tagName === "BUTTON") {
    onPress(item, () => send(item.getAttribute("aria-pressed") !== "true"));
  } else if (item.tagName === "INPUT") {
    item.addEventListener("input", () => send(Number(item.value)));
  }
}
