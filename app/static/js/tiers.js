// Stufe eines Geschäftspartners. Sie folgt allein aus seinen gültigen Dokumenten, dieselbe Regel steht in tiers.py.
import { state } from "./state.js";
import { isValid } from "./documents.js";

export const TIERS = ["Platin", "Gold", "Silber", "Stein"];  // höchste zuerst

/** Stufe je Partner-ID: { rank, name, reason }. Einmal je Zeichnen berechnen, nicht je Zeile. */
export const tiers = () => tiersOf(state.documents.filter(isValid));

/** Stufen, wenn genau diese Dokumente gelten. */
export function tiersOf(documents) {
  const counts = new Map(state.partners.map((p) => [p.id, { nda: 0, cooperation: 0, other: 0 }]));
  for (const d of documents) if (counts.has(d.partner_id)) counts.get(d.partner_id)[d.kind] += 1;
  return new Map([...counts].map(([id, { nda, cooperation }]) => {
    const rank = cooperation ? 0 : nda >= 3 ? 1 : nda ? 2 : 3;
    const reason = cooperation ? "Gültiger Kooperationsvertrag" : nda ? `${nda} ${nda === 1 ? "gültiges NDA" : "gültige NDAs"}` : "Kein gültiges NDA und kein gültiger Kooperationsvertrag";
    return [id, { rank, name: TIERS[rank], reason }];
  }));
}

export const tierHtml = ({ name, reason }) => `<span class="tier ${name.toLowerCase()}" title="${reason}">${name}</span>`;
