// Meldung oben auf der Seite. Sichtbar nur, wenn es etwas zu sagen gibt.
import { $, esc } from "./dom.js";
import { state } from "./state.js";

export function showError(err) {
  const box = $("notice");
  box.hidden = false;
  box.className = "notice warn";
  box.innerHTML = esc(err.message) + (err.status === 401 ? ` <a href="${esc(state.portalUrl)}">Zum Portal</a>` : "");
}

export function clearNotice() { $("notice").hidden = true; }
