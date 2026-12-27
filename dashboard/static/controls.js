"use strict";

const RENEW = 150; // ms entre deux ordres : le serveur coupe le moteur après 500 ms
const COLORS = [ // numéro attendu par le hub, nom, teinte affichée
  [0, "éteinte", "linear-gradient(45deg, transparent 46%, currentcolor 46% 54%, transparent 54%)"], [1, "rose", "#ff7ac0"], [2, "violet", "#9141ff"],
  [3, "bleu", "#1f5bff"], [4, "bleu clair", "#5ab4ff"], [5, "cyan", "#35e0d0"],
  [6, "vert", "#1fb83a"], [7, "jaune", "#ffd91f"], [8, "orange", "#ff8a1f"],
  [9, "rouge", "#e8202a"], [10, "blanc", "#ffffff"],
];

const settings = new Map(); // port -> { power, sign }, gardés d'un affichage à l'autre
let held = null; // bouton maintenu : { button, ports, timer }
let panels = ""; // panneaux déjà affichés

const byId = (id) => document.getElementById(id);
const portName = (port) => "0x" + port.toString(16).padStart(2, "0");

function order(message) {
  if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

function release() {
  if (!held) return;
  clearInterval(held.timer);
  held.button.classList.remove("held");
  order({ action: "motor", ports: held.ports, power: 0 });
  held = null;
}

function press(button, ports) {
  release();
  const [port] = ports;
  const { power, sign } = settings.get(port);
  const renew = () => order({ action: "motor", ports, power: sign * settings.get(port).power });
  if (!power) return;
  button.classList.add("held");
  held = { button, ports, timer: setInterval(renew, RENEW) };
  renew();
}

function create(parent, name, properties = {}) {
  const node = Object.assign(document.createElement(name), properties);
  parent.append(node);
  return node;
}

function runButton(panel, ports, disabled) {
  const button = create(panel, "button", {
    type: "button", className: "run", disabled, textContent: disabled ? "Moteur absent" : "Tourner (maintenir)",
  });
  button.addEventListener("pointerdown", (event) => {
    if (event.button === 0) press(button, ports);
  });
  button.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) press(button, ports);
  });
  button.addEventListener("keyup", release);
  button.addEventListener("blur", release);
  button.addEventListener("contextmenu", (event) => event.preventDefault());
}

function motorPanel({ ports, opposite, ready }) {
  const [port, partner] = ports;
  if (!settings.has(port)) settings.set(port, { power: 25, sign: 1 });
  const setting = settings.get(port);
  const title = `${partner ? "Moteurs" : "Moteur"} ${ports.map(portName).join(" + ")}`;
  const panel = document.createElement("div");
  panel.className = "panel";
  panel.setAttribute("role", "group");
  panel.setAttribute("aria-label", title);

  const heading = create(panel, "div", { className: "line" });
  create(heading, "h3", { textContent: title });
  if (partner) {
    const button = create(heading, "button", { type: "button", className: "quiet", textContent: "Découpler" });
    button.addEventListener("click", () => order({ action: "uncouple", port }));
    create(panel, "p", {
      textContent: opposite
        ? `Sens opposés : le sens choisi vaut pour ${portName(port)}.` : "Couplés dans le même sens.",
    });
  }

  const label = create(panel, "label");
  const line = create(label, "span", { className: "line", textContent: "Puissance" });
  const chosen = create(line, "output", { textContent: `${setting.power} %` });
  const slider = create(label, "input", { type: "range", min: 0, max: 100, step: 5 });
  slider.value = setting.power;
  slider.addEventListener("input", () => {
    setting.power = Number(slider.value);
    chosen.textContent = `${setting.power} %`;
  });

  const senses = create(panel, "div", { className: "line", textContent: "Sens" });
  const choices = create(senses, "span");
  for (const [sign, text] of [[-1, " −  "], [1, " +"]]) {
    const choice = create(choices, "label");
    const radio = create(choice, "input", { type: "radio", name: `sens-${port}`, checked: setting.sign === sign });
    radio.setAttribute("aria-label", sign < 0 ? "Sens moins" : "Sens plus");
    choice.append(text);
    radio.addEventListener("change", () => {
      release(); // ne pas inverser un moteur lancé
      setting.sign = sign;
    });
  }

  const sent = create(panel, "div", { className: "line", textContent: "Envoyé au hub" });
  create(sent, "output", { className: "sent" });
  runButton(panel, ports, !ready);
  return panel;
}

function showMotors(motors) {
  const wanted = JSON.stringify(motors.map(({ ports, opposite, ready }) => [ports, opposite, ready]));
  if (wanted !== panels) {
    panels = wanted;
    release(); // les boutons vont être remplacés
    byId("motors").hidden = !motors.length;
    byId("panels").replaceChildren(...motors.map(motorPanel));
    const free = motors.filter(({ ports }) => ports.length === 1).map(({ ports }) => ports[0]);
    byId("coupling").hidden = free.length < 2;
    for (const id of ["first", "second"]) {
      byId(id).replaceChildren(...free.map((port) => new Option(portName(port), port)));
    }
    byId("second").selectedIndex = 1;
    checkCoupling();
  }
  document.querySelectorAll("#panels .sent").forEach((output, index) => {
    output.textContent = `${motors[index].power} %`;
  });
}

function checkCoupling() {
  const same = byId("first").value === byId("second").value;
  byId("second").setCustomValidity(same ? "Choisis deux moteurs différents." : "");
}

function showLed(led) {
  byId("led").hidden = !led;
  document.querySelectorAll("#colors button").forEach((button, index) => {
    button.setAttribute("aria-pressed", String(led?.color === COLORS[index][0]));
  });
}

/** Affiche les commandes disponibles, d'après le dernier message du serveur. */
function showControls({ motors = [], led = null }) {
  showMotors(motors);
  showLed(led);
}

for (const [color, name, shade] of COLORS) {
  const button = create(byId("colors"), "button", { type: "button", title: name });
  button.setAttribute("aria-label", name);
  button.style.background = shade;
  button.addEventListener("click", () => order({ action: "led", color }));
}
byId("coupling").addEventListener("change", checkCoupling);
byId("coupling").addEventListener("submit", (event) => {
  event.preventDefault();
  const ports = [byId("first"), byId("second")].map((select) => Number(select.value));
  order({ action: "couple", ports, opposite: byId("opposite").value === "1" });
});
for (const event of ["pointerup", "pointercancel", "blur", "pagehide"]) addEventListener(event, release);
document.addEventListener("visibilitychange", release);
