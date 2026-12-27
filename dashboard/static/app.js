"use strict";

const STATES = {
  offline: ["Serveur injoignable", "Relance « make dashboard » : la page se reconnectera toute seule."],
  disconnected: ["Déconnecté", "Clique sur « Connecter », puis appuie sur le bouton vert du hub."],
  searching: ["Recherche du hub…", "Appuie sur le bouton vert du hub."],
  connected: ["Connecté", ""],
  not_found: ["Hub introuvable", "Clique sur « Connecter », puis appuie sur le bouton vert du hub."],
  lost: ["Liaison perdue", "Le hub s'est éteint ou est hors de portée."],
  failed: ["Erreur de liaison", "Le détail est affiché dans le terminal."],
};
const RETRY = 1000; // ms avant de retenter de joindre le serveur

const element = (id) => document.getElementById(id);
const hex = (number) => "0x" + number.toString(16).padStart(2, "0");
let socket;
let shown = ""; // état et ports déjà affichés

function show({ status, ports, telemetry, motors, led, lights = null }) {
  showControls({ motors, led });
  showLights(lights);
  showTelemetry(status === "connected" ? telemetry : null);
  // dix messages par seconde : ne redessiner le reste que s'il a changé
  const wanted = JSON.stringify([status, ports]);
  if (wanted === shown) return;
  shown = wanted;

  const [label, hint] = STATES[status];
  element("status").textContent = label;
  element("status").dataset.status = status;
  element("hint").textContent = hint;

  const active = status === "connected" || status === "searching";
  element("toggle").textContent =
    status === "connected" ? "Déconnecter" : status === "searching" ? "Annuler" : "Connecter";
  element("toggle").dataset.action = active ? "disconnect" : "connect";
  element("toggle").disabled = status === "offline";

  element("ports").hidden = ports.length === 0;
  element("count").textContent = `(${ports.length})`;
  element("rows").replaceChildren(...ports.map(row));
}

function row({ port, type, name }) {
  const line = document.createElement("tr");
  for (const [text, style] of [[hex(port), "code"], [name ?? "inconnu", ""], [hex(type), "code"]]) {
    const cell = document.createElement("td");
    cell.textContent = text;
    cell.className = style;
    line.append(cell);
  }
  return line;
}

function open() {
  socket = new WebSocket(`ws://${location.host}/live`);
  socket.onmessage = (event) => show(JSON.parse(event.data));
  socket.onclose = () => {
    show({ status: "offline", ports: [] });
    setTimeout(reopen, RETRY);
  };
}

/** Rouvre la liaison dès que le serveur répond.
 *
 * Firefox espace les WebSocket après des échecs, jusqu'à une minute : on
 * vérifie donc d'abord la présence du serveur par une simple requête.
 */
async function reopen() {
  try {
    await fetch("/", { method: "HEAD", cache: "no-store", signal: AbortSignal.timeout(2000) });
    open();
  } catch {
    setTimeout(reopen, RETRY);
  }
}

element("toggle").addEventListener("click", () => {
  socket.send(JSON.stringify({ action: element("toggle").dataset.action }));
});
open();
