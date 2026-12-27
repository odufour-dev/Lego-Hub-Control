"use strict";

const RENEW = 150; // ms entre deux ordres : le serveur arrête la voiture après 500 ms
// Touches désignées par leur place : WASD sur un clavier QWERTY, ZQSD en AZERTY
const KEYS = {
  ArrowUp: "forward", KeyW: "forward", ArrowDown: "backward", KeyS: "backward",
  ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right",
};
const STEERING = {
  absent: "Ce hub n'a pas les moteurs attendus : vérifie les réglages de la voiture.",
  needed: "À calibrer à chaque connexion : les roues avant vont tourner d'une butée à l'autre.",
  running: "Calibration en cours…",
  ready: "Calibrée.",
  preparing: "Lecture de la position…",
  manual: "Mets les roues bien droites, par petits appuis sur les boutons ou en les tournant doucement avec les doigts, puis valide.",
  centered: "Enregistrement du centre…",
  failed: "La calibration a échoué : le détail est affiché dans le terminal. Réessaie, ou calibre à la main.",
};

const held = new Map(); // touche ou pointeur maintenu -> mouvement
let speed = null; // { value, min, max, step, start }, selon le profil
let ready = false;
let timer = null;

function send() {
  const moves = new Set(held.values());
  const axis = (plus, minus) => Number(moves.has(plus)) - Number(moves.has(minus));
  order({
    action: "drive", direction: axis("forward", "backward"), steer: axis("right", "left"), speed: speed.value,
  });
}

let nudging = null; // réglage à la main : { button, timer }

function stopNudge() {
  if (!nudging) return;
  clearInterval(nudging.timer);
  nudging.button.classList.remove("held");
  nudging = null;
  order({ action: "nudge", steer: 0 });
}

function startNudge(button) {
  stopNudge();
  const renew = () => order({ action: "nudge", steer: Number(button.dataset.nudge) });
  button.classList.add("held");
  nudging = { button, timer: setInterval(renew, RENEW) };
  renew();
}

/** À appeler après chaque changement de `held`. */
function update() {
  clearInterval(timer);
  timer = held.size ? setInterval(send, RENEW) : null;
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
  update();
}

function changeSpeed(sign) {
  speed.value = Math.min(speed.max, Math.max(speed.min, speed.value + sign * speed.step));
  byId("speed-value").textContent = `${speed.value} %`;
  if (held.size) send();
}

function showSpeed({ active, profiles, speed_step }) {
  const { name, speed_min: min, speed_max: max, speed_start: start } = profiles.find((profile) => profile.name === active);
  if (speed?.name === name && speed.min === min && speed.max === max && speed.start === start) return;
  speed = { name, min, max, start, step: speed_step, value: start };
  changeSpeed(0);
}

function show({ status, telemetry, motors = [], car }) {
  const connected = status === "connected";
  if (car) showSpeed(car);
  showProfiles(car, motors.flatMap(({ ports }) => ports));
  const wasReady = ready;
  ready = connected && car.calibration === "ready";
  if (wasReady && !ready) stop();

  const manual = connected && car.calibration === "manual";
  if (!manual) stopNudge();
  byId("manual-tools").hidden = !manual;

  byId("steering").hidden = !connected;
  byId("driving").hidden = !ready;
  if (!connected) return;
  const text = STEERING[car.present ? car.calibration : "absent"];
  // zone annoncée par les lecteurs d'écran : ne l'écrire que si elle change
  if (byId("steering-text").textContent !== text) byId("steering-text").textContent = text;
  byId("calibrate").textContent = ready ? "Recalibrer" : "Calibrer la direction";
  const busy = !car.present || ["running", "preparing", "centered"].includes(car.calibration);
  byId("calibrate").disabled = busy;
  byId("manual").disabled = busy || manual;
  byId("power").textContent = `${car.power} %`;
  byId("battery").textContent = telemetry.battery === null ? "–" : `${telemetry.battery} %`;
}

addEventListener("keydown", (event) => {
  if (event.target.closest?.("#settings")) return; // saisie dans les réglages
  if (!ready || event.ctrlKey || event.altKey || event.metaKey) return;
  const move = KEYS[event.code];
  if (move) {
    if (!event.repeat) hold(event.code, move);
  } else if (event.code === "Space") {
    stop();
  } else if (event.key === "+" || event.key === "-") {
    changeSpeed(event.key === "+" ? 1 : -1);
  } else {
    return;
  }
  event.preventDefault(); // ni défilement, ni clic sur le bouton sélectionné
});
addEventListener("keyup", (event) => {
  if (ready && event.code === "Space" && !event.target.closest?.("#settings")) event.preventDefault();
  release(event.code);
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
  if (held.size) stop();
  stopNudge();
};
for (const name of ["blur", "pagehide"]) addEventListener(name, leave);
document.addEventListener("visibilitychange", leave);

for (const button of document.querySelectorAll("[data-nudge]")) {
  button.addEventListener("pointerdown", (event) => event.button === 0 && startNudge(button));
  button.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) startNudge(button);
  });
  for (const name of ["keyup", "blur"]) {
    button.addEventListener(name, () => nudging?.button === button && stopNudge());
  }
  button.addEventListener("contextmenu", (event) => event.preventDefault());
}
for (const name of ["pointerup", "pointercancel"]) addEventListener(name, stopNudge);
byId("manual").addEventListener("click", () => order({ action: "manual" }));
byId("center").addEventListener("click", () => order({ action: "center" }));
byId("calibrate").addEventListener("click", () => order({ action: "calibrate" }));
byId("slower").addEventListener("click", () => changeSpeed(-1));
byId("faster").addEventListener("click", () => changeSpeed(1));
openLink();
