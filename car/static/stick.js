// Pavé de conduite, à la manière d'un joystick : le pointeur ou le doigt s'éloigne du
// point neutre, à la verticale pour la puissance et à l'horizontale pour le braquage.

import { byId } from "../../dashboard/static/dom.js";

// À la souris ou au touchpad, Maj active le pavé ; au doigt, il suffit de le toucher.
// Maj et non Espace : beaucoup de PC coupent le touchpad tant qu'une touche de
// frappe, comme Espace, est enfoncée, mais pas pour Maj, Ctrl ou Alt.
export const STICK_KEYS = ["ShiftLeft", "ShiftRight"];
const REACH = 90; // pixels à parcourir pour aller à fond
const DEAD = 0.12; // part de cette course sans effet, pour ne pas partir au moindre tremblement
const zone = byId("stick");

// Pavé actif : { pointer, x, y, finger }. x et y donnent le point neutre : celui touché
// par le doigt, ou le premier mouvement de la souris après l'appui sur Maj.
let stick = null;
let tilt = { forward: 0, right: 0 }; // de -1 à 1
let onChange; // prévenu quand le pavé est saisi ou lâché

export const isStickHeld = () => stick !== null;
export const isFingerDriving = () => Boolean(stick?.finger);

/** De -1 à 1 selon la distance parcourue, 0 près du point neutre. */
function axis(distance) {
  const ratio = Math.abs(distance) / REACH;
  return ratio <= DEAD ? 0 : (Math.sign(distance) * (ratio - DEAD)) / (1 - DEAD);
}

/** L'ordre voulu, ou null si le pointeur est au neutre : les touches gardent alors la main. */
export function stickOrder({ min, value }) {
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

/** Active le pavé ; sans `origin`, le prochain mouvement de la souris donnera le point neutre. */
export function holdStick(origin = {}) {
  stick = origin;
  zone.classList.add("held");
  onChange();
}

/** Dessine le socle sous le doigt. */
function placeBase() {
  const box = zone.getBoundingClientRect();
  zone.style.setProperty("--x", `${stick.x - box.left - zone.clientLeft}px`);
  zone.style.setProperty("--y", `${stick.y - box.top - zone.clientTop}px`);
}

/** Remet le pavé au repos ; vrai s'il était actif. */
export function dropStick() {
  if (!stick) return false;
  stick = null;
  lean(0, 0);
  zone.classList.remove("held");
  zone.removeAttribute("style");
  return true;
}

/** Met le pavé en service ; `isReady` dit si la voiture peut rouler. */
export function startStick({ isReady, onChange: changed }) {
  onChange = changed;
  zone.addEventListener("pointerdown", (event) => {
    if (event.pointerType === "mouse" || !isReady() || isFingerDriving()) return;
    holdStick({ pointer: event.pointerId, x: event.clientX, y: event.clientY, finger: true });
    placeBase();
  });
  addEventListener("pointermove", (event) => {
    if (!stick) return;
    // l'autre pouce peut régler la vitesse ou les lumières sans toucher à la conduite
    if (stick.finger ? event.pointerId !== stick.pointer : event.pointerType !== "mouse") return;
    if (stick.pointer !== event.pointerId) stick = { pointer: event.pointerId, x: event.clientX, y: event.clientY };
    const clamp = (distance) => Math.max(-REACH, Math.min(REACH, distance));
    const [dx, dy] = [clamp(event.clientX - stick.x), clamp(event.clientY - stick.y)];
    // au-delà de la course, le neutre suit : revenir en arrière agit aussitôt
    stick.x = event.clientX - dx;
    stick.y = event.clientY - dy;
    lean(dx, dy);
    if (stick.finger) placeBase();
  });
  for (const name of ["pointerup", "pointercancel"]) {
    addEventListener(name, (event) => {
      if (stick?.finger && stick.pointer === event.pointerId && dropStick()) onChange();
    });
  }
  zone.addEventListener("contextmenu", (event) => event.preventDefault());
}
