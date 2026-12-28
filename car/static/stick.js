"use strict";

const REACH = 90; // pixels à parcourir depuis l'appui pour aller à fond
const DEAD = 0.12; // part de cette course sans effet, pour ne pas partir au moindre tremblement
const zone = byId("stick");

let stick = null; // pavé maintenu : { pointer, x, y }, le point d'appui
let tilt = { forward: 0, right: 0 }; // de -1 à 1

/** De -1 à 1 selon la distance parcourue, 0 près du point d'appui. */
function axis(distance) {
  const ratio = Math.min(1, Math.abs(distance) / REACH);
  return ratio <= DEAD ? 0 : (Math.sign(distance) * (ratio - DEAD)) / (1 - DEAD);
}

/** L'ordre voulu : la puissance va de la limite basse du profil à la vitesse réglée. */
function stickOrder({ min, value }) {
  return {
    direction: Math.sign(tilt.forward),
    speed: Math.round(min + (value - min) * Math.abs(tilt.forward)),
    steer: Math.round(tilt.right * 20) / 20, // par pas de 5 %, pour ne pas inonder le hub
  };
}

/** Remet le pavé au repos ; vrai s'il était maintenu. */
function dropStick() {
  if (!stick) return false;
  stick = null;
  tilt = { forward: 0, right: 0 };
  zone.classList.remove("held");
  zone.removeAttribute("style");
  return true;
}

function place(name, value) {
  zone.style.setProperty(name, `${value}px`);
}

zone.addEventListener("pointerdown", (event) => {
  if (!ready || stick || event.button !== 0) return;
  zone.setPointerCapture(event.pointerId); // suivre le pointeur même hors du pavé
  stick = { pointer: event.pointerId, x: event.clientX, y: event.clientY };
  const box = zone.getBoundingClientRect();
  place("--x", event.clientX - box.left - zone.clientLeft);
  place("--y", event.clientY - box.top - zone.clientTop);
  zone.classList.add("held");
  update();
});
zone.addEventListener("pointermove", (event) => {
  if (stick?.pointer !== event.pointerId) return;
  const clamp = (distance) => Math.max(-REACH, Math.min(REACH, distance));
  const [dx, dy] = [clamp(event.clientX - stick.x), clamp(event.clientY - stick.y)];
  tilt = { forward: axis(-dy), right: axis(dx) }; // transmis au prochain envoi régulier
  place("--dx", dx);
  place("--dy", dy);
});
for (const name of ["pointerup", "pointercancel", "lostpointercapture"]) {
  zone.addEventListener(name, (event) => {
    if (stick?.pointer === event.pointerId && dropStick()) update();
  });
}
zone.addEventListener("contextmenu", (event) => event.preventDefault());
