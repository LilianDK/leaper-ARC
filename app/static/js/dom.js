// Kleine Hilfsfunktionen für DOM, Texte und Browser-Speicher

export const $ = (id) => document.getElementById(id);

/** Text für die Ausgabe in HTML entschärfen. */
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** Base64 aus der API in Bytes umwandeln. */
export const base64ToBytes = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));

/** Fehlermeldung in einem Meldungsfeld anzeigen. */
export const errorHtml = (text) => `<span class="status-err">${esc(text)}</span>`;

// Einstellungen im Browser merken. Kann in privaten Fenstern fehlen, daher immer abgesichert.
// Texte werden unverändert gespeichert (das Farbschema liest index.html direkt), alles andere als JSON.
export const settings = {
  get(key, fallback = null) {
    let raw;
    try { raw = localStorage.getItem(key); } catch { return fallback; }
    if (raw === null) return fallback;
    try { return JSON.parse(raw); } catch { return raw; }
  },
  set(key, value) {
    try { localStorage.setItem(key, typeof value === "string" ? value : JSON.stringify(value)); } catch { /* ohne Speicher weiterarbeiten */ }
  },
};
