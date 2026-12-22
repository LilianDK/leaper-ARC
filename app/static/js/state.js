// Gemeinsamer Zustand der Oberfläche

export const TYPES = { text: "Text", number: "Zahl", date: "Datum", boolean: "Ja/Nein", select: "Auswahl", multi: "Mehrfachauswahl", links: "Links", contacts: "Personen" };

/** Typen mit mehreren Einträgen aus Bezeichnung und Ziel. key: Feld des Ziels */
export const PAIRS = {
  links: { key: "url", label: "Bezeichnung", target: "https://…" },
  contacts: { key: "email", label: "Name", target: "E-Mail" },
};

export const state = {
  revision: 0,      // Stand der Attribute, geht beim Speichern mit
  attributes: [],   // Spalten der Tabelle
  removed: [],      // entfernte Attribute, nur für Admins gefüllt
  partners: [],
  shares: [],       // Beteiligungen: { parent, child, percent }, percent = null bei unbekanntem Anteil
  me: { name: "", admin: false },
  notes: [],
  documents: [],    // Angaben zu den Dateien der Dokumentenablage
  portalUrl: "/",
};
