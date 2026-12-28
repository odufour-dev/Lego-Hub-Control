// Petites fonctions partagées par toutes les pages pour lire et construire le HTML.

export const byId = (id) => document.getElementById(id);

export function create(parent, name, properties = {}) {
  const node = Object.assign(document.createElement(name), properties);
  parent.append(node);
  return node;
}

/** Nombre en hexadécimal, comme dans la documentation du hub : 0x32. */
export const hex = (number) => "0x" + number.toString(16).padStart(2, "0");
