// Kleine Hilfsfunktionen für DOM, Texte und Browser-Speicher

export const $ = (id) => document.getElementById(id);

/** Text für die Ausgabe in HTML entschärfen. */
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** Eintrag eines Link-Attributs. Das Backend lässt nur http- und https-Links zu. */
export const linkHtml = ({ label, url }) => (url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>` : esc(label));

/** Ansprechpartner mit seiner Adresse. Das Backend prüft die Adresse. */
export function contactHtml({ label, email }) {
  const mail = email && `<a href="mailto:${esc(encodeURIComponent(email).replace("%40", "@"))}">${esc(email)}</a>`;
  return label === email ? mail : [esc(label), mail].filter(Boolean).join(" ");
}

/** Text in die Zwischenablage legen. Ohne https gibt es navigator.clipboard nicht, dann über ein Hilfsfeld. */
export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* weiter mit dem Hilfsfeld */ }
  const field = Object.assign(document.createElement("textarea"), { value: text });
  field.style.cssText = "position:fixed;opacity:0";
  document.body.append(field);
  field.select();
  const done = document.execCommand("copy");
  field.remove();
  return done;
}

/** Heruntergeladene Datei { blob, name } speichern. */
export function saveFile({ blob, name }) {
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  a.click();
  URL.revokeObjectURL(a.href);
}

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
