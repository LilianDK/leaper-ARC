// Kleiner Leaper: hüpft der Maus hinterher, solange jemand etwas pflegt. Nur Zierde, fängt keine Klicks ab.
// Bleibt weg, wenn das System „weniger Bewegung“ verlangt oder es keine Maus gibt.

const EDITING = "tr.editing, .partner-fields.editing, tr.panel-row, .release-form, .note-form:focus-within, #doc-form:focus-within, #attr-box:focus-within, #topic-list:focus-within";
const SIZE = 46;       // Breite und Höhe in Pixeln
const BESIDE = 22;     // Abstand zum Mauszeiger, damit er nichts verdeckt
const REACH = 220;     // so weit kommt er mit einem Sprung
const PAUSE = 90;      // Millisekunden zwischen zwei Sprüngen

const allowed = matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)");
const mouse = { x: 0, y: 0, known: false };
const at = { x: 0, y: 0 };
let el = null;
let active = false;

function create() {
  const box = document.createElement("div");
  box.className = "leaper";
  box.setAttribute("aria-hidden", "true");
  box.innerHTML = `<svg viewBox="0 0 64 64">
    <path class="fill" d="M6 42 Q8 33 20 33 H38 V47 H16 Q8 47 6 42 Z"/><path d="M17 33.500 V47 M25 33 V47"/>
    <path d="M12 41 L21 20 L33 40 M12 41 L7 57 H14"/><circle class="fill" cx="21" cy="20" r="3"/><circle class="fill" cx="32" cy="40" r="3"/>
    <path d="M33 47 L30 52 L33 57 H38 M40 47 L44 52 L42 57 H47"/>
    <path d="M43 20 Q41 10 34 7 M51 20 Q52 10 59 8"/><circle class="solid" cx="33.500" cy="7" r="2.200"/><circle class="solid" cx="59.500" cy="8" r="2.200"/>
    <rect class="fill" x="34" y="20" width="26" height="25" rx="9"/>
    <circle class="solid" cx="43" cy="30" r="3.200"/><circle class="solid" cx="53" cy="30" r="3.200"/><circle class="shine" cx="44" cy="29" r="1"/><circle class="shine" cx="54" cy="29" r="1"/>
    <path d="M45 37 Q48 40 51 37"/></svg>`;
  return box;
}

const place = ({ x, y }) => `translate(${x}px, ${y}px)`;
const inside = (value, size) => Math.max(0, Math.min(value, size - SIZE));

/** Platz rechts unter dem Mauszeiger, am Rand auf der anderen Seite. */
function goal() {
  const beside = (m, size) => (m + BESIDE + SIZE > size ? m - BESIDE - SIZE : m + BESIDE);
  return { x: inside(beside(mouse.x, innerWidth), innerWidth), y: inside(beside(mouse.y, innerHeight), innerHeight) };
}

async function hop(to) {
  const far = Math.hypot(to.x - at.x, to.y - at.y), part = Math.min(1, REACH / far);
  const next = { x: at.x + (to.x - at.x) * part, y: at.y + (to.y - at.y) * part };
  const flip = next.x < at.x - 1 ? "scaleX(-1)" : "";
  const height = 16 + Math.min(far, REACH) * 0.2, duration = 240 + Math.min(far, REACH) * 0.7;
  el.firstElementChild.animate([
    { transform: `${flip} scale(1.1, 0.84)`, easing: "ease-out" },
    { transform: `translateY(${-height}px) ${flip} rotate(-10deg) scale(0.95, 1.08)`, offset: 0.45, easing: "ease-in" },
    { transform: `${flip} rotate(6deg)`, offset: 0.88 },
    { transform: `${flip} scale(1.08, 0.88)` },
  ], { duration });
  el.firstElementChild.style.transform = flip;
  const move = el.animate([{ transform: place(at) }, { transform: place(next) }], { duration });
  Object.assign(at, next);
  el.style.transform = place(at);
  await move.finished;
}

const wait = (ms) => new Promise((done) => { setTimeout(done, ms); });

async function follow() {
  active = true;
  el ??= create();
  Object.assign(at, { x: inside(mouse.x - 200, innerWidth), y: goal().y });
  el.style.transform = place(at);
  while (allowed.matches && document.querySelector(EDITING)) {
    // Ein offenes Fenster liegt über der Seite, dann muss er darin sitzen
    const home = [...document.querySelectorAll("dialog[open]")].at(-1) ?? document.body;
    if (el.parentElement !== home) home.append(el);
    const to = goal();
    if (Math.hypot(to.x - at.x, to.y - at.y) > 12) await hop(to);
    await wait(PAUSE);
  }
  await el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 200 }).finished;
  el.remove();
  active = false;
}

export function initLeaper() {
  const check = () => { if (!active && mouse.known && allowed.matches && document.querySelector(EDITING)) follow(); };
  addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse") return;
    Object.assign(mouse, { x: e.clientX, y: e.clientY, known: true });
    check();
  });
  // Nach dem Klick zeichnet die Tabelle erst neu
  for (const type of ["click", "focusin"]) addEventListener(type, () => setTimeout(check));
}
