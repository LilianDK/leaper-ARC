// Alle Aufrufe an das Backend an einer Stelle

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

async function send(path, options) {
  let r;
  try { r = await fetch(path, options); } catch { throw new ApiError("Backend nicht erreichbar.", 0); }
  if (r.ok) return r;
  const body = await r.json().catch(() => ({}));
  throw new ApiError(detailText(body.detail) || `Fehler ${r.status}`, r.status);
}

async function request(path, options = {}) {
  const r = await send(path, options);
  return r.status === 204 ? null : r.json();
}

// FastAPI liefert Fehler als Text oder als Liste von Prüffehlern
function detailText(detail) {
  if (Array.isArray(detail)) return detail.map((d) => d.msg.replace(/^Value error, /, "")).join("; ");
  return detail;
}

const json = (method, data) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

/** Datei als { blob, name }. Den Namen legt das Backend fest. */
async function file(path, options) {
  const r = await send(path, options);
  return { name: r.headers.get("Content-Disposition").match(/filename="(.+)"/)[1], blob: await r.blob() };
}

export const api = {
  info: () => request("api/info"),
  me: () => request("api/me"),
  table: () => request("api/table"),
  saveAttributes: (revision, attributes) => request("api/attributes", json("PUT", { revision, attributes })),
  createPartner: (values) => request("api/partners", json("POST", { values })),
  updatePartner: (id, version, values) => request(`api/partners/${id}`, json("PUT", { version, values })),
  deletePartner: (id, version) => request(`api/partners/${id}?version=${version}`, { method: "DELETE" }),
  saveShare: (parent, child, percent) => request(`api/shares/${parent}/${child}`, json("PUT", { percent })),
  deleteShare: (parent, child) => request(`api/shares/${parent}/${child}`, { method: "DELETE" }),

  /** contact: { partner_id, attribute, label, email } */
  confirmContact: (contact) => request("api/contacts/confirm", json("POST", contact)),
  deleteContact: (contact) => request("api/contacts/delete", json("POST", contact)),
  saveReviewMonths: (months) => request("api/review", json("PUT", { months })),

  createDocument: (data) => request("api/documents", json("POST", data)),
  updateDocument: (id, kind, valid_until) => request(`api/documents/${id}`, json("PUT", { kind, valid_until })),
  deleteDocument: (id) => request(`api/documents/${id}`, { method: "DELETE" }),

  createNote: (partner_id, text) => request("api/notes", json("POST", { partner_id, text })),
  updateNote: (id, revision, text) => request(`api/notes/${id}`, json("PUT", { revision, text })),
  deleteNote: (id, revision) => request(`api/notes/${id}?revision=${revision}`, { method: "DELETE" }),

  radar: () => request("api/radar"),
  /** correction: { partner_id, key, topic, caveat }, topic = null: nicht im Radar */
  correctRadar: (correction) => request("api/radar/correct", json("POST", correction)),
  undoRadar: (sentence) => request("api/radar/undo", json("POST", sentence)),
  saveTopics: (revision, topics) => request("api/radar/topics", json("PUT", { revision, topics })),

  releases: () => request("api/releases"),
  createRelease: (release) => request("api/releases", json("POST", release)),
  updateRelease: (id, release) => request(`api/releases/${id}`, json("PUT", release)),
  deleteRelease: (id, revision) => request(`api/releases/${id}?revision=${revision}`, { method: "DELETE" }),

  exportFile: (format) => file(`api/export?format=${format}`),
  /** links: [{ attribute, label }] */
  exportContacts: (links) => file("api/export/contacts", json("POST", { links })),
};
