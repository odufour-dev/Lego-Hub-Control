// Un moteur tourne tant qu'un contrôle est maintenu, bouton ou levier. Un seul à la
// fois sur la page : en saisir un autre lâche le premier.

import { RENEW, order } from "./link.js";

let held = null; // contrôle maintenu : { control, lever, send, renew, timer }

/** Arrête le moteur du contrôle maintenu, s'il y en a un. */
export function release() {
  if (!held) return;
  clearInterval(held.timer);
  held.control.classList.remove("held");
  held.lever.value = 0;
  held.send(0);
  held = null;
}

/** Arrêt quand la touche est lâchée ou que le contrôle perd le focus. */
export function releaseWith(control) {
  for (const event of ["keyup", "blur"]) {
    control.addEventListener(event, () => {
      // le focus peut partir vers le contrôle que l'on vient de saisir
      if (isHeld(control)) release();
    });
  }
}

/** Fait tourner le moteur au réglage de son panneau, relu à chaque envoi, jusqu'à release(). */
export function hold(control, { ports, setting, lever }) {
  release();
  const { inverted } = setting; // le serveur ignore l'ordre si elle a changé
  const send = (power) => order({ action: "motor", ports, power, inverted });
  const renew = () => send(setting.sign * setting.power);
  control.classList.add("held");
  held = { control, lever, send, renew, timer: setInterval(renew, RENEW) };
  renew();
}

export const isHeld = (control) => held?.control === control;

/** Vrai si le bouton du même panneau que ce levier est maintenu : le levier le suit. */
export const isFollowing = (lever) => held?.lever === lever && held.control !== lever;

/** Transmet un changement de réglage sans attendre le prochain envoi. */
export const renewNow = () => held?.renew();

for (const event of ["pointerup", "pointercancel", "blur", "pagehide"]) addEventListener(event, release);
document.addEventListener("visibilitychange", release);
