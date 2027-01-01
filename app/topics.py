"""Sätze aus Beschreibung und Notizen den Themen des Radars zuordnen.

Läuft ganz in der App: Die Wortvektoren liegen als Datei bei (app/vectors, erzeugt mit tools/vectors.py), es geht kein Text nach
außen. Verglichen wird jedes Wort eines Satzes mit den Stichwörtern der Themen. Themen sind fest und werden nicht gelernt, damit sich
nichts verschiebt, nur weil eine Notiz dazukommt.
"""
import hashlib
import re
from functools import cache
from pathlib import Path

import numpy as np

VECTORS = Path(__file__).parent / "vectors"
# Sätze, die am ehesten hierzu passen, sind Absprachen und keine Kompetenz
ORGANISATION = ["Termin", "Telefonat", "Vertrag", "Rechnung", "Angebot", "Ansprechpartner", "Besuch", "Messe", "Januar", "Freitag",
                "Unterschrift", "E-Mail", "Geschäftsführer", "zurückrufen", "nachfassen", "Adresse", "Büro", "Einkauf"]
CAVEAT = re.compile(
    r"\b(leider|schlecht\w*|schwach(e[nrsm]?)?|mangelhaft\w*|unzuverlässig\w*|enttäusch\w*|zu spät|können (sie|die) nicht|"
    r"kein\w* (\w+ )?(know-how|erfahrung\w*|kompetenz\w*|kenntnis\w*|eigen\w* \w+))\b", re.I)
# Kritik in Notizen, zusätzlich zu CAVEAT. Beschreibungen sind Eigenwerbung, dort bleibt es bei CAVEAT
TROUBLE = (r"probleme?n?|problematisch\w*|fehlern?|mängeln?|ausf[aä]lle?n?|ärger|streit\w*|verzug|verzögerung\w*|verspätung\w*|reklamation\w*|"
           r"beschwerden?|mahnung\w*|kritik")
UNFIT = (r"schlecht\w*|schlampig\w*|ärgerlich\w*|verspätet\w*|verzögert\w*|chaotisch\w*|arrogant\w*|mühsam\w*|beschädigt\w*|falsch\w*|(zu|sehr|so|war|waren|ist|sind) langsam|"
         r"zu (spät|teuer|wenig)|un(zuverlässig|pünktlich|freundlich|höflich|professionell|zufrieden|brauchbar|sauber|seriös|organisiert|genau|vollständig)\w*")
CRITICISM = re.compile(
    rf"\b({TROUBLE}|{UNFIT}|beschwert|fehlerhaft\w*|katastroph\w*|miserab\w*|miese?[nrsm]?|überfordert\w*|gescheitert\w*|insolvent|insolvenz|"
    r"kaputt\w*|defekt\w*|abgebrochen|gekündigt|abgestürzt|stürz(t|en) .*\bab|vorsicht|nie wieder|abzuraten|raten ab|zu wünschen übrig|"
    r"(war|waren|ist|sind|läuft|gestaltet\w*) (\w+ )?schwierig|erst nach (\w+ )?(tagen|wochen|monaten)|nachbessern|nachgebessert|"
    r"(nicht|nie) (\w+ )?(gut|zufrieden|zuverlässig|pünktlich|empfehl\w*|überzeug\w*|eingehalten|funktioniert|geklappt|geliefert|geantwortet|"
    r"reagiert|gemeldet|erreichbar)|hängen lassen|hängen gelassen)\b", re.I)
# „Keine Probleme“ und „nicht schlecht“ sind keine Kritik, „finden Fehler schnell“ auch nicht
NEGATED = re.compile(rf"\b(kein\w*|nie|ohne|nicht|weder)\s+((grund zur|\w+e[nrsm]?|an|mit|zu)\s+)?({TROUBLE}|{UNFIT})\b", re.I)
SOLVED = re.compile(r"\b((ge)?lös(t|en|te|ten)|behoben|beheben|behebt|finden|findet|gefunden|erkenn(en|t)|erkannt|hilf\w*|helfen|geholfen|prüf(en|t)|"
                    r"suchen|sucht|vermeide[nt]|verhinder[nt])\b", re.I)
WORD = re.compile(r"\w[\w-]*\w")
# Satzende: Zeilenumbruch oder Satzzeichen vor einem Großbuchstaben, aber nicht nach „z. B.“, „Dr.“ oder „12.“
SENTENCE_END = re.compile(r"\n+|(?<=[.!?])(?<!\b\w\.)(?<!\b\d\d\.)(?<!\bDr\.)(?<!\bca\.)(?<!\bNr\.)(?<!\bbzw\.)(?<!\binkl\.)\s+(?=[A-ZÄÖÜ])")

LEAST = 0.12   # darunter passt kein Thema
LEAST_NOTE = 0.28  # Notizen handeln oft von anderem als Kompetenzen, deshalb muss ein Thema dort deutlicher passen
CLOSE = 0.05   # so knapp vor dem zweitbesten Thema gilt die Zuordnung als unsicher
LITERAL = 0.25  # Zuschlag, wenn ein Stichwort wörtlich im Satz steht


def sentences(text: str) -> list[str]:
    parts = (p.strip(" \t\r-–•*") for p in SENTENCE_END.split(text))
    return list(dict.fromkeys(p for p in parts if p))


def key(sentence: str) -> str:
    """Kennung eines Satzes. Korrekturen merken sich nur sie, nicht den Text."""
    return hashlib.sha256(sentence.encode()).hexdigest()[:32]


def has_caveat(sentence: str) -> bool:
    return bool(CAVEAT.search(sentence))


def is_critical(sentence: str) -> bool:
    """Negative Aussage in einer Notiz. Eine Wortliste, kein Sprachverständnis: Ironie und Umschreibungen erkennt sie nicht."""
    rest = NEGATED.sub(" ", sentence)
    if SOLVED.search(rest):
        rest = re.sub(rf"\b({TROUBLE})\b", " ", rest, flags=re.I)
    return bool(CAVEAT.search(rest) or CRITICISM.search(rest))


@cache
def _vectors() -> tuple[dict[str, int], np.ndarray]:
    """Erst beim ersten Öffnen des Radars laden. Die Zeile eines Wortes ist zugleich sein Rang nach Häufigkeit."""
    words = (VECTORS / "words.txt").read_text(encoding="utf-8").split()
    return {w: i for i, w in enumerate(words)}, np.load(VECTORS / "vectors.npy")


def _find(word: str) -> list[int]:
    """Zeilen eines Wortes. Unbekannte Zusammensetzungen zerfallen: „Kartendaten“ in „karten“ und „daten“."""
    index = _vectors()[0]
    if word in index:
        return [index[word]]
    if "-" in word:
        return [i for part in word.split("-") if part for i in _find(part)]
    for n in range(4, len(word) - 3):
        if word[n:] in index:
            start = word[:n] if word[:n] in index else word[:n].rstrip("s")
            return [index[word[n:]]] + ([index[start]] if start in index else [])
    return []


def _unit(rows: list[int]) -> np.ndarray:
    x = _vectors()[1][rows].astype(np.float32)
    return x / np.linalg.norm(x, axis=1, keepdims=True)


class Matcher:
    """topics: [{"id", "name", "words"}]"""

    def __init__(self, topics: list[dict]):
        self.ids = [t["id"] for t in topics] + [None]  # None = Absprache
        lists = [t["words"] for t in topics] + [ORGANISATION]
        rows = [[i for w in WORD.findall(" ".join(words).lower()) for i in _find(w)] for words in lists]
        self.vectors = [_unit(r) if r else None for r in rows]
        # Kurze Stichwörter wie „KI“ nur am Wortanfang, längere auch mitten in Zusammensetzungen
        self.literal = [re.compile("|".join((r"\b" if len(w) < 4 else "") + re.escape(w) for w in words), re.I) for words in lists]

    def match(self, sentence: str, names: frozenset[str] = frozenset(), least: float = LEAST) -> tuple[int | None, bool]:
        """(Thema oder None, unsicher?). names: Namen von Personen, sie zählen nicht mit. least: So gut muss das Thema mindestens passen."""
        sentence = WORD.sub(lambda m: "" if m[0].lower() in names else m[0], sentence)
        rows, weights = [], []
        for word in WORD.findall(sentence):
            for row in _find(word.lower()):
                rows.append(row)
                weights.append((1.5 if word[0].isupper() else 0.5) * np.log(2 + row))  # Hauptwörter und seltene Wörter zählen mehr
        scores = np.array([LITERAL * bool(p.search(sentence)) for p in self.literal])
        if rows:
            x, w = _unit(rows), np.array(weights) / sum(weights)
            scores += [0 if v is None else (w * np.maximum(x @ v.T, 0).max(axis=1) ** 3).sum() for v in self.vectors]
        order = np.argsort(scores)
        best, second = scores[order[-1]], scores[order[-2]]
        if best < least:
            return None, False
        return self.ids[order[-1]], bool(best - second < CLOSE)
