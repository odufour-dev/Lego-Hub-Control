// Liaison entre la page et le serveur : envoie les ordres, reçoit l'état du hub, et
// tient à jour l'en-tête commun à toutes les pages.

import { byId, create } from "./dom.js";
import { refreshPhone } from "./phone.js";

/** ms entre deux envois d'un ordre de moteur maintenu : le serveur arrête tout après 500 ms. */
export const RENEW = 150;

const STATES = {
  offline: ["Serveur injoignable", "Relance-le dans le terminal : la page se reconnectera toute seule."],
  denied: ["Accès refusé", "L'accès a été coupé. Sur le PC, clique sur « Ouvrir sur un téléphone » et scanne le nouveau QR code."],
  disconnected: ["Déconnecté", "Clique sur « Connecter », puis appuie sur le bouton vert du hub."],
  searching: ["Recherche du hub…", "Appuie sur le bouton vert du hub."],
  connected: ["Connecté", ""],
  not_found: ["Hub introuvable", "Clique sur « Connecter », puis appuie sur le bouton vert du hub."],
  lost: ["Liaison perdue", "Le hub s'est éteint ou est hors de portée."],
  failed: ["Erreur de liaison", "Le détail est affiché dans le terminal."],
};
const RETRY = 1000; // ms avant de retenter de joindre le serveur

let socket;
let show; // affichage propre à la page, donné à startLink()
let linkStatus = ""; // état déjà affiché

/** Envoie un ordre au serveur ; sans liaison, il est perdu. */
export function order(message) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

function showLink(status) {
  if (status === linkStatus) return;
  linkStatus = status;
  const [label, hint] = STATES[status];
  byId("status").textContent = label;
  byId("status").dataset.status = status;
  byId("hint").textContent = hint;

  const active = status === "connected" || status === "searching";
  byId("toggle").textContent =
    status === "connected" ? "Déconnecter" : status === "searching" ? "Annuler" : "Connecter";
  byId("toggle").dataset.action = active ? "disconnect" : "connect";
  byId("toggle").disabled = status === "offline" || status === "denied";
}

/** Demande la main sur les moteurs : une seule page à la fois les commande. */
function takeControl() {
  if (document.visibilityState === "visible") order({ action: "control", page: location.pathname });
}

/** Liens vers les autres pages du serveur, s'il en a. */
async function showPages() {
  const pages = await (await fetch("/pages")).json();
  if (pages.length < 2) return;
  for (const { path, title } of pages) {
    const link = create(byId("pages"), "a", { href: path, textContent: title });
    if (path === location.pathname) link.setAttribute("aria-current", "page");
  }
}

function receive(state) {
  showLink(state.status);
  show(state);
}

function openLink() {
  socket = new WebSocket(`ws://${location.host}/live`);
  socket.onopen = () => {
    takeControl();
    refreshPhone();
  };
  socket.onmessage = (event) => receive(JSON.parse(event.data));
  socket.onclose = () => {
    receive({ status: "offline" });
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
    const answer = await fetch("/", { method: "HEAD", cache: "no-store", signal: AbortSignal.timeout(2000) });
    if (answer.ok) return openLink();
    receive({ status: "denied" }); // accès coupé depuis le PC, ou serveur relancé
    setTimeout(reopen, RETRY);
  } catch {
    setTimeout(reopen, RETRY);
  }
}

/** À appeler une fois par page ; `showState` reçoit chaque état envoyé par le serveur. */
export function startLink(showState) {
  show = showState;
  byId("toggle").addEventListener("click", () => order({ action: byId("toggle").dataset.action }));
  addEventListener("focus", takeControl);
  document.addEventListener("visibilitychange", takeControl);
  showPages();
  openLink();
}
