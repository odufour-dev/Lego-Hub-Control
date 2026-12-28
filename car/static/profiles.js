// Section « Réglages de la voiture » : choisir, modifier, créer ou supprimer un profil.

import { byId, create, hex } from "../../dashboard/static/dom.js";
import { order } from "../../dashboard/static/link.js";

const form = byId("settings-form");
const field = form.elements;
const NUMBERS = ["steer_limit", "steer_half", "speed_min", "speed_start", "speed_max"];
const SWITCHES = ["opposite", "reversed", "steering_reversed"];

let current = null; // profil actif, tel qu'enregistré
let shownProfiles = ""; // profils et moteurs déjà affichés
let edited = false; // saisie en cours, pas encore enregistrée
let request = null; // demande en attente : { id, done }

function options(select, choices, value) {
  select.replaceChildren(...choices.map(([key, text]) => new Option(text, key)));
  select.value = value;
}

function fill(car, motors) {
  edited = false;
  current = car.profiles.find(({ name }) => name === car.active);
  byId("name").textContent = current.name;
  options(byId("profile"), car.profiles.map(({ name }) => [name, name]), current.name);
  byId("settings-delete").disabled = car.profiles.length < 2;

  field.name.value = current.name;
  for (const name of NUMBERS) field[name].value = current[name];
  for (const name of SWITCHES) field[name].checked = current[name];
  // les moteurs du hub ne sont connus qu'une fois connecté : garder ceux du profil
  const ports = [...new Set([...motors, ...current.propulsion, current.steering])].sort((a, b) => a - b);
  const choices = ports.map((port) => [port, hex(port)]);
  options(field.motor1, choices, current.propulsion[0]);
  options(field.motor2, [["", "aucun"], ...choices], current.propulsion[1] ?? "");
  options(field.steering, choices, current.steering);

  const lights = byId("settings-lights");
  lights.querySelectorAll("label").forEach((label) => label.remove());
  for (const led of car.lights) {
    const label = create(lights, "label", { textContent: `LED ${led} ` });
    const place = current.lights_front.includes(led) ? "front" : current.lights_rear.includes(led) ? "rear" : "";
    options(create(label, "select", { name: `led${led}` }), [["front", "avant"], ["rear", "arrière"], ["", "aucune"]], place);
  }
}

function read() {
  const places = (place) => [...byId("settings-lights").querySelectorAll("select")]
    .filter((select) => select.value === place).map((select) => Number(select.name.slice(3)));
  return {
    name: field.name.value.trim(),
    propulsion: [field.motor1, field.motor2].filter(({ value }) => value).map(({ value }) => Number(value)),
    steering: Number(field.steering.value),
    ...Object.fromEntries(NUMBERS.map((name) => [name, Number(field[name].value)])),
    ...Object.fromEntries(SWITCHES.map((name) => [name, field[name].checked])),
    lights_front: places("front"),
    lights_rear: places("rear"),
  };
}

function ask(action, details, done) {
  request = { id: Math.random(), done };
  byId("settings-message").textContent = "";
  order({ action, id: request.id, ...details });
}

/** Tient à jour les réglages, sans effacer une saisie en cours. */
export function showProfiles(car, motors) {
  if (!car) return;
  const saved = JSON.stringify([car.active, car.profiles]);
  const wanted = saved + motors;
  if (request && car.reply.id === request.id) {
    byId("settings-message").textContent = car.reply.error ?? request.done;
    byId("settings-message").classList.toggle("error", car.reply.error !== null);
    if (car.reply.error) byId("profile").value = car.active;
    request = null;
  }
  if (wanted === shownProfiles || (edited && shownProfiles.startsWith(saved))) return;
  shownProfiles = wanted;
  fill(car, motors);
}

byId("profile").addEventListener("change", () => {
  const name = byId("profile").value;
  ask("select_profile", { name }, `Profil « ${name} » choisi.`);
});
form.addEventListener("input", () => {
  edited = true;
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  ask("save_profile", { name: current.name, profile: read() }, "Enregistré.");
});
byId("settings-new").addEventListener("click", () => {
  if (form.reportValidity()) ask("save_profile", { name: null, profile: read() }, "Nouveau profil créé et choisi.");
});
byId("settings-delete").addEventListener("click", () => {
  if (confirm(`Supprimer le profil « ${current.name} » ?`)) {
    ask("delete_profile", { name: current.name }, `Profil « ${current.name} » supprimé.`);
  }
});
