"use strict";

const RENEW = 150; // ms entre deux ordres : le serveur coupe le moteur après 500 ms
const COLORS = [ // numéro attendu par le hub, nom, teinte affichée
  [0, "éteinte", "linear-gradient(45deg, transparent 46%, currentcolor 46% 54%, transparent 54%)"], [1, "rose", "#ff7ac0"], [2, "violet", "#9141ff"],
  [3, "bleu", "#1f5bff"], [4, "bleu clair", "#5ab4ff"], [5, "cyan", "#35e0d0"],
  [6, "vert", "#1fb83a"], [7, "jaune", "#ffd91f"], [8, "orange", "#ff8a1f"],
  [9, "rouge", "#e8202a"], [10, "blanc", "#ffffff"],
];

let held = null; // bouton maintenu : { button, port, timer }
let drawn = ""; // commandes déjà affichées

const portName = (port) => "0x" + port.toString(16).padStart(2, "0");

function order(message) {
  if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

function release() {
  if (!held) return;
  clearInterval(held.timer);
  held.button.classList.remove("held");
  order({ action: "motor", port: held.port, power: 0 });
  held = null;
}

function press(button, port, sign) {
  release();
  const renew = () =>
    order({ action: "motor", port, power: sign * Number(document.getElementById("power").value) });
  button.classList.add("held");
  held = { button, port, timer: setInterval(renew, RENEW) };
  renew();
}

function motorButton(port, sign) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = sign < 0 ? "◀ Sens −" : "Sens + ▶";
  button.addEventListener("pointerdown", (event) => {
    if (event.button === 0) press(button, port, sign);
  });
  button.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) press(button, port, sign);
  });
  button.addEventListener("keyup", release);
  button.addEventListener("blur", release);
  button.addEventListener("contextmenu", (event) => event.preventDefault());
  return button;
}

function motorRow({ ports }) {
  const item = document.createElement("li");
  const name = document.createElement("span");
  const names = ports.map(portName).join(" + ");
  name.textContent = ports.length > 1 ? `Moteurs liés ${names}` : `Moteur ${names}`;
  const power = document.createElement("output");
  const buttons = [motorButton(ports[0], -1), motorButton(ports[0], 1)];
  buttons.forEach((button) => button.setAttribute("aria-label", `${name.textContent}, ${button.textContent}`));
  item.append(name, power, ...buttons);
  return item;
}

function colorButton([color, name, shade]) {
  const button = document.createElement("button");
  button.type = "button";
  button.title = name;
  button.setAttribute("aria-label", name);
  button.style.background = shade;
  button.addEventListener("click", () => order({ action: "led", color }));
  return button;
}

/** Affiche les commandes disponibles ; `state` est le dernier message du serveur. */
function showControls({ motors = [], led = null }) {
  const wanted = JSON.stringify([motors.map(({ ports }) => ports), led !== null]);
  if (wanted !== drawn) {
    drawn = wanted;
    release(); // les boutons vont être remplacés
    document.getElementById("controls").hidden = !motors.length && !led;
    document.getElementById("motors-block").hidden = !motors.length;
    document.getElementById("motors").replaceChildren(...motors.map(motorRow));
    const label = document.createElement("span");
    label.textContent = "LED du hub";
    document.getElementById("led").replaceChildren(...(led ? [label, ...COLORS.map(colorButton)] : []));
  }
  document.querySelectorAll("#motors output").forEach((output, index) => {
    output.textContent = `${motors[index].power} %`;
  });
  document.querySelectorAll("#led button").forEach((button, index) => {
    button.setAttribute("aria-pressed", String(led.color === COLORS[index][0]));
  });
}

function showPower() {
  document.getElementById("power-value").textContent = `${document.getElementById("power").value} %`;
}

document.getElementById("power").addEventListener("input", showPower);
showPower();
for (const event of ["pointerup", "pointercancel", "blur", "pagehide"]) addEventListener(event, release);
document.addEventListener("visibilitychange", release);
