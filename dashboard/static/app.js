"use strict";

const hex = (number) => "0x" + number.toString(16).padStart(2, "0");
let shownPorts = ""; // ports déjà affichés

function show({ status, ports = [], telemetry, motors, led, lights = null }) {
  showControls({ motors, led });
  showLights(lights);
  showTelemetry(status === "connected" ? telemetry : null);
  // dix messages par seconde : ne redessiner les ports que s'ils ont changé
  const wanted = JSON.stringify(ports);
  if (wanted === shownPorts) return;
  shownPorts = wanted;
  byId("ports").hidden = ports.length === 0;
  byId("count").textContent = `(${ports.length})`;
  byId("rows").replaceChildren(...ports.map(row));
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

openLink();
