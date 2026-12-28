// Accès d'un téléphone, ouvert et coupé depuis le PC : bouton de l'en-tête et fenêtre
// du QR code. Le téléphone, lui, n'a pas ce bouton.

import { byId, create } from "./dom.js";

const phoneButton = create(document.querySelector("header"), "button", {
  id: "phone", type: "button", className: "outline", hidden: true,
});
byId("toggle").before(phoneButton);
const phoneDialog = create(document.body, "dialog", { id: "phone-dialog" });
phoneDialog.setAttribute("aria-labelledby", "phone-title");
create(phoneDialog, "h2", { id: "phone-title", textContent: "Ouvrir sur un téléphone" });
create(phoneDialog, "p", { textContent: "Avec un téléphone connecté au même Wi-Fi, scanne ce QR code :" });
const phoneQr = create(phoneDialog, "img", { alt: "QR code du lien ci-dessous" });
const phoneLink = create(phoneDialog, "p", { className: "link" });
create(phoneDialog, "p", {
  className: "note",
  textContent: "Ce lien permet de commander les moteurs : ne le partage pas. Il reste valable jusqu'à ce que tu coupes l'accès ou arrêtes le serveur.",
});
const phoneMessage = create(phoneDialog, "p", { className: "note" });
phoneMessage.setAttribute("role", "status");
const phoneActions = create(phoneDialog, "div", { className: "actions" });
const phoneCut = create(phoneActions, "button", { type: "button", className: "outline", textContent: "Couper l'accès" });
const phoneClose = create(phoneActions, "button", { type: "button", textContent: "Fermer", autofocus: true });

function showPhone({ available, open, link = "", qr = "" }) {
  phoneButton.hidden = !available;
  phoneButton.textContent = open ? "Téléphone : accès ouvert" : "Ouvrir sur un téléphone";
  phoneMessage.textContent = "";
  phoneLink.textContent = link;
  if (open) phoneQr.src = qr;
  else phoneDialog.close();
}

/** Lit l'état de l'accès, ou le change si `open` est donné. */
async function phoneAccess(open) {
  const change = { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ open }) };
  const answer = await fetch("/phone", open === undefined ? {} : change);
  if (!answer.ok) throw new Error(`réponse ${answer.status}`);
  showPhone(await answer.json());
}

/** Rappelé à chaque liaison : un serveur relancé a refermé l'accès. */
export const refreshPhone = () => phoneAccess().catch(() => { phoneButton.hidden = true; });

phoneButton.addEventListener("click", async () => {
  try {
    await phoneAccess(true);
    phoneDialog.showModal();
  } catch {
    refreshPhone();
  }
});
phoneCut.addEventListener("click", () =>
  phoneAccess(false).catch(() => {
    phoneMessage.textContent = "Le serveur ne répond pas : l'accès n'est peut-être pas coupé.";
  }));
phoneClose.addEventListener("click", () => phoneDialog.close());
