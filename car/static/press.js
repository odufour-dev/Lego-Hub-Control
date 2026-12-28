// Boutons utilisables avec un pouce pendant que l'autre conduit. Quand deux doigts
// touchent l'écran, des navigateurs comme Chrome n'envoient pas de « click » : il
// faut alors réagir quand le doigt se lève.

import { isFingerDriving } from "./stick.js";

const ECHO = 700; // ms pendant lesquelles un « click » répète un appui déjà traité

/** Appelle `action` à chaque appui sur le bouton : doigt, souris ou clavier. */
export function onPress(button, action) {
  let handled = -Infinity;
  button.addEventListener("pointerup", (event) => {
    const alone = event.isPrimary && !isFingerDriving();
    if (event.pointerType !== "touch" || alone) return; // un « click » va suivre
    // doigt levé ailleurs : appui annulé
    if (!button.contains(document.elementFromPoint(event.clientX, event.clientY))) return;
    handled = event.timeStamp;
    action();
  });
  button.addEventListener("click", (event) => {
    if (event.timeStamp - handled > ECHO) action();
  });
}
