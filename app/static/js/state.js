// Gemeinsamer Zustand der Oberfläche

/** Attributtypen, wie sie heißen */
export const TYPES = {
  text: "Text", number: "Zahl", date: "Datum", boolean: "Ja/Nein",
  select: "Auswahl", multi: "Mehrfachauswahl", links: "Links", contacts: "Personen",
};

/** Attributtypen mit mehreren Einträgen aus Bezeichnung und Ziel. key: Feld des Ziels */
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
  documents: [],    // Dokumentenablage: Links und Pfade, dazu ältere Dateien
  notes: [],
  review_months: 12,  // so lange gilt die Prüfung einer Person
  me: { name: "", admin: false, may_delete: false },
  portalUrl: "/",
};

/** Spalten der Tabelle: ID, Stufe, alle Attribute, Konzern, Dokumente, Notizen, Geändert, Aktionen */
export const columnCount = () => state.attributes.length + 7;
export const attributeOf = (id) => state.attributes.find((a) => a.id === id);
