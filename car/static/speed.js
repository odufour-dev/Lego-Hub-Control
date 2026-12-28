// Vitesse choisie, entre les limites du profil : curseur et boutons − et +.

import { byId } from "../../dashboard/static/dom.js";
import { onPress } from "./press.js";

let speed = null; // { name, min, max, start, step, value }, selon le profil
let onChange; // prévenu à chaque changement, pour l'appliquer aussi en roulant

export const currentSpeed = () => speed;

function setSpeed(value) {
  speed.value = Math.min(speed.max, Math.max(speed.min, value));
  byId("speed-slider").value = speed.value;
  byId("speed-value").textContent = `${speed.value} %`;
  onChange();
}

/** Un cran plus vite (1) ou moins vite (-1). */
export const changeSpeed = (sign) => setSpeed(speed.value + sign * speed.step);

/** Reprend les limites du profil ; la vitesse choisie est gardée tant qu'elles ne changent pas. */
export function showSpeed({ active, profiles, speed_step }) {
  const { name, speed_min: min, speed_max: max, speed_start: start } = profiles.find((profile) => profile.name === active);
  if (speed?.name === name && speed.min === min && speed.max === max && speed.start === start) return;
  speed = { name, min, max, start, step: speed_step, value: start };
  Object.assign(byId("speed-slider"), { min, max });
  setSpeed(start);
}

export function startSpeed(changed) {
  onChange = changed;
  onPress(byId("slower"), () => changeSpeed(-1));
  onPress(byId("faster"), () => changeSpeed(1));
  byId("speed-slider").addEventListener("input", (event) => setSpeed(Number(event.target.value)));
}
