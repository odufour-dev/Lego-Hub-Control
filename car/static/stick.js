"use strict";

// Maj active le pavé : beaucoup de PC coupent le touchpad tant qu'une touche de
// frappe, comme Espace, est enfoncée, mais pas pour Maj, Ctrl ou Alt.
const STICK_KEYS = ["ShiftLeft", "ShiftRight"];
const REACH = 90; // pixels à parcourir pour aller à fond
const DEAD = 0.12; // part de cette course sans effet, pour ne pas partir au moindre tremblement
const zone = byId("stick");

let stick = null; // Maj maintenue : { pointer, x, y }, le point neutre, connu au premier mouvement
let tilt = { forward: 0, right: 0 }; // de -1 à 1

/** De -1 à 1 selon la distance parcourue, 0 près du point neutre. */
function axis(distance) {
  const ratio = Math.abs(distance) / REACH;
  return ratio <= DEAD ? 0 : (Math.sign(distance) * (ratio - DEAD)) / (1 - DEAD);
}

/** L'ordre voulu, ou null si le pointeur est au neutre : les touches gardent alors la main. */
function stickOrder({ min, value }) {
  if (!tilt.forward && !tilt.right) return null;
  return {
    direction: Math.sign(tilt.forward),
    // de la limite basse du profil à la vitesse réglée
    speed: Math.round(min + (value - min) * Math.abs(tilt.forward)),
    steer: Math.round(tilt.right * 20) / 20, // par pas de 5 %, pour ne pas inonder le hub
  };
}

/** Place la poignée et règle l'ordre, transmis au prochain envoi régulier. */
function lean(dx, dy) {
  tilt = { forward: axis(-dy), right: axis(dx) };
  zone.style.setProperty("--dx", `${dx}px`);
  zone.style.setProperty("--dy", `${dy}px`);
}

function holdStick() {
  stick = {};
  zone.classList.add("held");
  update();
}

/** Remet le pavé au repos ; vrai s'il était actif. */
function dropStick() {
  if (!stick) return false;
  stick = null;
  lean(0, 0);
  zone.classList.remove("held");
  return true;
}

addEventListener("pointermove", (event) => {
  if (!stick) return;
  // au doigt, seulement dans le pavé : ailleurs, le geste fait défiler la page
  if (event.pointerType === "touch" && !zone.contains(event.target)) return;
  if (stick.pointer !== event.pointerId) stick = { pointer: event.pointerId, x: event.clientX, y: event.clientY };
  const clamp = (distance) => Math.max(-REACH, Math.min(REACH, distance));
  const [dx, dy] = [clamp(event.clientX - stick.x), clamp(event.clientY - stick.y)];
  // au-delà de la course, le neutre suit : revenir en arrière agit aussitôt
  stick.x = event.clientX - dx;
  stick.y = event.clientY - dy;
  lean(dx, dy);
});
for (const name of ["pointerup", "pointercancel"]) {
  addEventListener(name, (event) => {
    if (event.pointerType !== "touch" || stick?.pointer !== event.pointerId) return;
    stick = {}; // doigt levé : neutre, jusqu'au prochain contact
    lean(0, 0);
    update();
  });
}
zone.addEventListener("contextmenu", (event) => event.preventDefault());
