"use strict";

const GRAB = 16; // px autour du centre où l'on saisit la poignée du levier
const RENEW = 150; // ms entre deux ordres : le serveur coupe le moteur après 500 ms
const COLORS = [ // numéro attendu par le hub, nom, teinte affichée
  [0, "éteinte", "linear-gradient(45deg, transparent 46%, currentcolor 46% 54%, transparent 54%)"], [1, "rose", "#ff7ac0"], [2, "violet", "#9141ff"],
  [3, "bleu", "#1f5bff"], [4, "bleu clair", "#5ab4ff"], [5, "cyan", "#35e0d0"],
  [6, "vert", "#1fb83a"], [7, "jaune", "#ffd91f"], [8, "orange", "#ff8a1f"],
  [9, "rouge", "#e8202a"], [10, "blanc", "#ffffff"],
];

const settings = new Map(); // port -> { power, sign, inverted }, gardés d'un affichage à l'autre
let held = null; // contrôle maintenu : { control, lever, send, renew, timer }
let panels = ""; // panneaux déjà affichés

const byId = (id) => document.getElementById(id);
const portName = (port) => "0x" + port.toString(16).padStart(2, "0");

function order(message) {
  if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

function release() {
  if (!held) return;
  clearInterval(held.timer);
  held.control.classList.remove("held");
  held.lever.value = 0;
  held.send(0);
  held = null;
}

/** Arrêt quand la touche est lâchée ou que le contrôle perd le focus. */
function releaseWith(control) {
  for (const event of ["keyup", "blur"]) {
    control.addEventListener(event, () => {
      // le focus peut partir vers le contrôle que l'on vient de saisir
      if (held?.control === control) release();
    });
  }
}

/** Fait tourner le moteur, au réglage de son panneau, jusqu'à release(). */
function hold(control, ports, lever) {
  release();
  const setting = settings.get(ports[0]);
  const { inverted } = setting; // le serveur ignore l'ordre si elle a changé
  const send = (power) => order({ action: "motor", ports, power, inverted });
  const renew = () => send(setting.sign * setting.power);
  control.classList.add("held");
  held = { control, lever, send, renew, timer: setInterval(renew, RENEW) };
  renew();
}

function create(parent, name, properties = {}) {
  const node = Object.assign(document.createElement(name), properties);
  parent.append(node);
  return node;
}

function runButton(panel, ports, disabled, lever, refresh) {
  const start = () => {
    if (!settings.get(ports[0]).power) return;
    hold(button, ports, lever);
    refresh();
  };
  const button = create(panel, "button", {
    type: "button", className: "run", disabled, textContent: disabled ? "Moteur absent" : "Tourner (maintenir)",
  });
  button.addEventListener("pointerdown", (event) => {
    if (event.button === 0) start();
  });
  button.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) start();
  });
  releaseWith(button);
  button.addEventListener("contextmenu", (event) => event.preventDefault());
}

/** Levier à ressort : le moteur suit sa position, et s'arrête quand on le lâche. */
function createLever(panel, ports, disabled, refresh) {
  const setting = settings.get(ports[0]);
  const lever = create(panel, "input", {
    type: "range", className: "lever", min: -100, max: 100, step: 5, disabled,
  });
  lever.value = 0;
  lever.setAttribute("aria-label", "Levier : puissance et sens");
  const scale = create(panel, "div", { className: "line scale" });
  for (const text of ["−100 %", "Levier (maintenir)", "+100 %"]) create(scale, "span", { textContent: text });

  const start = () => {
    setting.power = 0;
    hold(lever, ports, lever);
    refresh();
  };
  lever.addEventListener("pointerdown", (event) => {
    const box = lever.getBoundingClientRect();
    const distance = Math.abs(event.clientX - box.left - box.width / 2);
    // un clic au bout de la piste ne doit pas lancer le moteur à fond
    if (event.button === 0 && distance <= GRAB) start();
  });
  lever.addEventListener("keydown", (event) => {
    if (event.key === "Tab") return;
    if (!event.key.startsWith("Arrow")) event.preventDefault();
    else if (held?.control !== lever) start();
  });
  lever.addEventListener("input", () => {
    if (held?.control !== lever) {
      lever.value = 0; // poignée non saisie, ou déjà lâchée
      return;
    }
    const position = Number(lever.value);
    setting.power = Math.abs(position);
    if (position) setting.sign = Math.sign(position);
    refresh();
    held.renew();
  });
  releaseWith(lever);
  lever.addEventListener("contextmenu", (event) => event.preventDefault());
  return lever;
}

function motorPanel({ ports, opposite, ready }) {
  const [port, partner] = ports;
  if (!settings.has(port)) settings.set(port, { power: 25, sign: 1, inverted: false });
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
  slider.addEventListener("input", () => {
    setting.power = Number(slider.value);
    refresh();
  });

  const senses = create(panel, "div", { className: "line", textContent: "Sens" });
  const choices = create(senses, "span");
  const radios = new Map();
  for (const [sign, text] of [[-1, " −  "], [1, " +"]]) {
    const choice = create(choices, "label");
    const radio = create(choice, "input", { type: "radio", name: `sens-${port}` });
    radios.set(sign, radio);
    radio.setAttribute("aria-label", sign < 0 ? "Sens moins" : "Sens plus");
    choice.append(text);
    radio.addEventListener("change", () => {
      release(); // ne pas inverser un moteur lancé
      setting.sign = sign;
    });
  }

  const inversion = create(panel, "label");
  const invert = create(inversion, "input", { type: "checkbox", className: "invert" });
  inversion.append(" Inverser le sens");
  invert.addEventListener("change", () => {
    release();
    order({ action: "invert", ports, inverted: invert.checked });
  });

  // tous les contrôles montrent le même réglage, quel que soit celui utilisé
  function refresh() {
    slider.value = setting.power;
    chosen.textContent = `${setting.power} %`;
    radios.get(setting.sign).checked = true;
    if (held?.lever === lever && held.control !== lever) lever.value = setting.sign * setting.power;
  }
  const lever = createLever(panel, ports, !ready, refresh);
  refresh();

  const sent = create(panel, "div", { className: "line", textContent: "Envoyé au hub" });
  create(sent, "output", { className: "sent" });
  runButton(panel, ports, !ready, lever, refresh);
  return panel;
}

function showMotors(motors) {
  const wanted = JSON.stringify(motors.map(({ ports, opposite, ready }) => [ports, opposite, ready]));
  const fresh = wanted !== panels;
  if (fresh) {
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
  document.querySelectorAll("#panels .panel").forEach((panel, index) => {
    const { ports, power, inverted } = motors[index];
    panel.querySelector(".sent").textContent = `${power} %`;
    const setting = settings.get(ports[0]);
    if (setting.inverted === inverted && !fresh) return;
    release(); // changée depuis une autre page, peut-être pendant un appui
    setting.inverted = inverted;
    panel.querySelector(".invert").checked = inverted;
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
