// Conduite : réunit clavier, boutons et pavé en un seul ordre, renouvelé tant que l'un
// d'eux est maintenu. Si la page se ferme ou se fige, le serveur arrête la voiture.

import { byId } from "../../dashboard/static/dom.js";
import { RENEW, order } from "../../dashboard/static/link.js";
import { changeSpeed, currentSpeed, startSpeed } from "./speed.js";
import { STICK_KEYS, dropStick, holdStick, isFingerDriving, isStickHeld, startStick, stickOrder } from "./stick.js";

const FOLLOW = 50; // ms entre deux ordres quand le pavé est actif, pour suivre le pointeur
// Touches désignées par leur place : WASD sur un clavier QWERTY, ZQSD en AZERTY
const KEYS = {
  ArrowUp: "forward", KeyW: "forward", ArrowDown: "backward", KeyS: "backward",
  ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right",
};
// Autour du Z en AZERTY : A ralentit, E accélère (Q et E en QWERTY)
const SPEED_KEYS = { KeyQ: -1, NumpadSubtract: -1, KeyE: 1, NumpadAdd: 1 };

const held = new Map(); // touche ou pointeur maintenu -> mouvement
let ready = false; // direction calibrée : la voiture peut rouler
let timer = null;

const isMoving = () => isStickHeld() || held.size > 0;

function send() {
  const moves = new Set(held.values());
  const way = (plus, minus) => Number(moves.has(plus)) - Number(moves.has(minus));
  const keys = { direction: way("forward", "backward"), steer: way("right", "left"), speed: currentSpeed().value };
  order({ action: "drive", ...(stickOrder(currentSpeed()) ?? keys) }); // le pavé l'emporte sur les touches
}

/** À appeler après chaque changement des touches ou du pavé. */
function update() {
  clearInterval(timer);
  timer = isMoving() ? setInterval(send, isStickHeld() ? FOLLOW : RENEW) : null;
  const moves = new Set(held.values());
  for (const button of byId("pad").children) button.classList.toggle("held", moves.has(button.dataset.move));
  if (ready) send();
}

function hold(source, move) {
  if (!ready) return;
  held.set(source, move);
  update();
}

function release(source) {
  if (held.delete(source)) update();
}

function stop() {
  held.clear();
  dropStick();
  update();
}

/** Autorise ou interdit la conduite ; l'interdire arrête la voiture. */
export function showDriving(allowed) {
  const wasReady = ready;
  ready = allowed;
  if (wasReady && !ready) stop();
  byId("driving").hidden = !ready;
}

addEventListener("keydown", (event) => {
  if (event.target.closest?.("#settings")) return; // saisie dans les réglages
  if (!ready || event.ctrlKey || event.altKey || event.metaKey) return;
  // curseur atteint avec Tab : lui laisser les flèches
  if (event.target.type === "range" && event.code.startsWith("Arrow")) return;
  const move = KEYS[event.code];
  const faster = SPEED_KEYS[event.code] ?? { "+": 1, "-": -1 }[event.key];
  if (move) {
    if (!event.repeat) hold(event.code, move);
  } else if (STICK_KEYS.includes(event.code)) {
    if (!event.repeat && !isStickHeld()) holdStick();
  } else if (event.code === "Space") {
    stop();
  } else if (faster) {
    changeSpeed(faster);
  } else {
    return;
  }
  event.preventDefault(); // ni défilement, ni clic sur le bouton sélectionné
});
addEventListener("keyup", (event) => {
  if (ready && event.code === "Space" && !event.target.closest?.("#settings")) event.preventDefault();
  release(event.code);
  if (STICK_KEYS.includes(event.code) && !isFingerDriving() && dropStick()) update();
});
for (const button of byId("pad").children) {
  button.addEventListener("pointerdown", (event) => {
    if (event.button === 0) hold(event.pointerId, button.dataset.move);
  });
  button.addEventListener("contextmenu", (event) => event.preventDefault());
}
for (const name of ["pointerup", "pointercancel"]) addEventListener(name, (event) => release(event.pointerId));
// sans rien de maintenu, se taire : une autre page conduit peut-être
const leave = () => {
  if (isMoving()) stop();
};
for (const name of ["blur", "pagehide"]) addEventListener(name, leave);
document.addEventListener("visibilitychange", leave);

// curseur réglé à la souris : rendre aussitôt les flèches à la conduite
addEventListener("pointerup", (event) => event.target.type === "range" && event.target.blur());

startStick({ isReady: () => ready, onChange: update });
startSpeed(() => isMoving() && send());
