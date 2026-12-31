// Werte als Text, wie sie in der Oberfläche stehen

export const isEmpty = (v) => v === null || v === undefined || v === "";

/** Zahl ohne Tausenderpunkte, in beiden Sprachen mit Komma, weil derselbe Text in Eingabefeldern steht. digits: höchstens so viele Nachkommastellen */
export const numberText = (n, digits = 15) => n.toLocaleString("de-DE", { useGrouping: false, maximumFractionDigits: digits });

/** JJJJ-MM-TT als TT.MM.JJJJ, englisch als TT/MM/JJJJ */
export const dateText = (iso) => iso.split("-").reverse().join(Lang.current === "en" ? "/" : ".");

const DAY = { day: "2-digit", month: "2-digit", year: "numeric" };
/** Zeitpunkt aus dem Backend (UTC) in der Zeitzone des Browsers. */
export const dayText = (iso) => new Date(iso).toLocaleDateString(Lang.locale, DAY);
export const momentText = (iso) => new Date(iso).toLocaleString(Lang.locale, { ...DAY, hour: "2-digit", minute: "2-digit" });

/** Tag eines Zeitpunkts in der Zeitzone des Browsers als JJJJ-MM-TT. */
export function dayOf(moment) {
  const d = new Date(moment);
  return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
}
export const today = () => dayOf(Date.now());

/** JJJJ-MM-TT um so viele Tage verschoben. */
export const shiftDay = (day, days) => new Date(Date.parse(day) + days * 864e5).toISOString().slice(0, 10);

/** Wert eines Attributs als Text, "" wenn leer. */
export function plain(value, type) {
  if (isEmpty(value)) return "";
  if (type === "boolean") return value ? "Ja" : "Nein";
  if (type === "multi") return value.join(", ");
  if (type === "links") return value.map((l) => l.label).join(", ");
  if (type === "contacts") return value.map((c) => (c.email && c.email !== c.label ? `${c.label} (${c.email})` : c.label)).join(", ");
  if (type === "date") return dateText(value);
  if (type === "number") return numberText(value);
  return String(value);
}
