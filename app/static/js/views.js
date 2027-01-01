// Umschalten zwischen Tabelle, Graph, Dokumenten, Radar und der Prüfung von Personendaten
import { $ } from "./dom.js";
import { closePartner } from "./partner-window.js";
import { openPanel } from "./shares.js";
import { renderTable } from "./table.js";
import { isEditing } from "./table-edit.js";
import { filterDocuments, initDocuments, renderDue } from "./documents.js";
import { initNotes } from "./notes.js";
import { initGraph, renderGraph } from "./graph.js";
import { initReview, openReview } from "./review.js";
import { initRadar, openRadar } from "./radar.js";

const NAMES = ["table", "graph", "documents", "radar", "review"];
let current = "table";

function show(name) {
  current = name;
  NAMES.forEach((n) => {
    $(`view-${n}`).hidden = n !== name;
    $(`tab-${n}`).setAttribute("aria-pressed", String(n === name));
  });
  if (name === "review") openReview();
  if (name === "radar") openRadar();
  if (name === "graph") {
    renderGraph();
    document.querySelector(".tabs").scrollIntoView({ block: "start" });  // der Graph braucht die ganze Höhe
  }
}

function showPartner(id) {
  if (!isEditing()) openPanel(id);
  show("table");
  renderTable();
  document.querySelector("tr.open")?.scrollIntoView({ block: "center" });
}

function showDocuments(partnerId) { filterDocuments(partnerId); show("documents"); }

/** Nach geänderten Attributen neu geladene Daten auch in der gerade offenen Ansicht zeigen. */
export function refreshView() {
  if (current === "graph") renderGraph();
  if (current === "documents") filterDocuments(null);
  if (current === "review") openReview();
  if (current === "radar") openRadar();
}

export function initViews() {
  $("tab-table").addEventListener("click", () => show("table"));
  $("tab-graph").addEventListener("click", () => show("graph"));
  $("tab-documents").addEventListener("click", () => showDocuments(null));
  $("tab-radar").addEventListener("click", () => show("radar"));
  $("tab-review").addEventListener("click", () => show("review"));
  initReview(renderTable);
  initDocuments(renderTable);
  initNotes(renderTable);
  initGraph(showPartner);
  initRadar(showPartner);
  for (const root of [$("partner-rows"), $("partner-fields")]) {
    root.addEventListener("click", (e) => {
      const button = e.target.closest("[data-documents]");
      if (!button) return;
      closePartner();
      showDocuments(Number(button.dataset.documents));
    });
  }
  renderDue();
}
