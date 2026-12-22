// Einstieg: alle Bereiche verdrahten und Daten laden
import { $ } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { initTheme } from "./theme.js";
import { initAccordion } from "./accordion.js";
import { initTable, loadTable } from "./table.js";
import { initAttributes, renderAttributeCount } from "./attributes.js";
import { initLeaper } from "./leaper.js";
import { initReleases } from "./releases.js";
import { initViews } from "./views.js";
import { clearNotice, showError } from "./notice.js";

initTheme();
initTable();
initAttributes();

try {
  const info = await api.info();
  state.portalUrl = info.portal_url;
  $("portal-link").href = info.portal_url;
  $("version").textContent = `v${info.version}`;

  const me = state.me = await api.me();
  $("user-name").textContent = me.name;
  $("user-role").textContent = me.admin ? "Admin" : "";
  initReleases(info, me.admin);
  await loadTable();
  initViews();
  initLeaper();
  $("partners").hidden = false;
  if (me.admin) {
    renderAttributeCount();
    $("admin").hidden = false;
    initAccordion();   // erst nach dem Laden, damit ein aufgeklappter Abschnitt gefüllt wird
  }
  clearNotice();
} catch (err) {
  showError(err);
}
