// Tableau des ports du hub et des appareils qui y sont branchés.

import { byId, hex } from "./dom.js";

let shown = ""; // ports déjà affichés

export function showPorts(ports) {
  // dix messages par seconde : ne redessiner que si la liste a changé
  const wanted = JSON.stringify(ports);
  if (wanted === shown) return;
  shown = wanted;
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
