"""Wortvektoren für den Radar erzeugen: app/vectors/words.txt und vectors.npy. Nur nötig, wenn sie sich ändern sollen.

Quelle: „Explosion fastText Vectors“ (CC0) aus dem spaCy-Paket de_core_news_lg 3.8.0. Behalten werden die 50.000 häufigsten
Wörter ohne Füllwörter, auf 100 Dimensionen und ein Byte je Zahl verkleinert.

  pip install spacy==3.8.* https://github.com/explosion/spacy-models/releases/download/de_core_news_lg-3.8.0/de_core_news_lg-3.8.0-py3-none-any.whl
  python tools/vectors.py
"""
import re
from pathlib import Path

import numpy as np
import spacy
from spacy.lang.de.stop_words import STOP_WORDS

WORDS, DIMENSIONS = 50_000, 100
TARGET = Path(__file__).parent.parent / "app" / "vectors"

vocab = spacy.load("de_core_news_lg").vocab
rows: dict[str, int] = {}
for row, key in sorted((int(r), int(k)) for k, r in vocab.vectors.key2row.items()):  # häufigste zuerst
    word = vocab.strings[key].lower()
    if word not in STOP_WORDS and word not in rows and re.fullmatch(r"[a-zäöüß][a-zäöüß0-9-]*[a-zäöüß0-9]", word):
        rows[word] = row
    if len(rows) == WORDS:
        break


def unit(x):
    return x / np.linalg.norm(x, axis=1, keepdims=True)


x = unit(vocab.vectors.data[list(rows.values())])
_, _, axes = np.linalg.svd(x[:30_000], full_matrices=False)
x = np.round(unit(x @ axes[:DIMENSIONS].T) * 254).clip(-127, 127).astype(np.int8)
TARGET.mkdir(exist_ok=True)
np.save(TARGET / "vectors.npy", x)
(TARGET / "words.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
print(f"{len(rows)} Wörter, {x.nbytes / 1e6:.1f} MB")
