"""Datenmodelle der API (werden von FastAPI automatisch geprüft)."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

AttributeType = Literal["text", "number", "date", "boolean", "select", "multi", "links", "contacts"]
DocumentKind = Literal["nda", "cooperation", "other"]


class AttributeIn(BaseModel):
    id: int | None = None  # None = neues Attribut
    name: str = Field(min_length=1, max_length=100)  # Name des Attributs, zugleich Spaltenüberschrift
    type: AttributeType = "text"  # Typ der Werte, z. B. Text, Datum oder Auswahl
    required: bool = False  # Pflichtangabe
    options: list[str] = []  # nur bei Typ "select" und "multi"
    depends_on: int | None = None  # ID eines Ja/Nein-Attributs: nur ausfüllbar, wenn dort „Ja“ steht

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v

    @field_validator("options")
    @classmethod
    def clean_options(cls, v: list[str]) -> list[str]:
        if any(";" in o for o in v):
            raise ValueError("Auswahlwerte dürfen kein Semikolon enthalten.")
        return list(dict.fromkeys(o.strip() for o in v if o.strip()))

    @model_validator(mode="after")
    def check_options(self):
        if self.type not in ("select", "multi"):
            self.options = []
        elif not self.options:
            raise ValueError(f"„{self.name}“: Für eine Auswahl mindestens einen Wert angeben.")
        return self


class AttributesIn(BaseModel):
    revision: int  # Stand, auf dem die Änderung beruht
    attributes: list[AttributeIn] = Field(max_length=100)  # alle aktiven Attribute in ihrer Reihenfolge


class PartnerIn(BaseModel):
    values: dict[int, Any]  # Attribut-ID -> Wert


class DocumentIn(BaseModel):
    kind: DocumentKind  # Art: Geheimhaltungsvereinbarung (nda), Kooperationsvertrag (cooperation) oder anderes
    valid_until: date | None = None  # None = unbefristet


class DocumentNew(DocumentIn):
    partner_id: int  # ID des Geschäftspartners
    url: str = Field(max_length=2000)  # Link oder Pfad


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)  # Text der Notiz

    @field_validator("text", mode="before")
    @classmethod
    def strip(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class NoteNew(NoteIn):
    partner_id: int  # ID des Geschäftspartners


class NoteUpdate(NoteIn):
    revision: int  # Stand, auf dem die Änderung beruht


class ReleaseIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)  # Versionsnummer oder Titel
    released_on: date  # Tag der Veröffentlichung
    text: str = Field(min_length=1, max_length=10_000)  # Text der Versionshinweise

    @field_validator("title", "text", mode="before")
    @classmethod
    def strip(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class ReleaseUpdate(ReleaseIn):
    revision: int  # Stand, auf dem die Änderung beruht


class LinkRef(BaseModel):
    attribute: int  # ID eines Attributs vom Typ Links
    label: str  # Bezeichnung des Links


class ContactsExport(BaseModel):
    links: list[LinkRef] = Field(min_length=1, max_length=10_000)  # Links, deren Kontakte exportiert werden


class ContactRef(BaseModel):
    """Eine Person bei einem Geschäftspartner, benannt durch ihre Angaben: So trifft es nie eine andere."""
    partner_id: int  # ID des Geschäftspartners
    attribute: int  # ID eines Attributs vom Typ Personen
    label: str  # Name der Person
    email: str  # E-Mail-Adresse der Person


class ReviewIn(BaseModel):
    months: int = Field(ge=1, le=120)  # so lange gilt eine Prüfung


class TopicIn(BaseModel):
    id: int | None = None  # None = neues Thema
    name: str = Field(min_length=1, max_length=40)  # Name des Themas im Radar
    words: list[str] = Field(max_length=50)  # Stichwörter, an denen ein Satz zum Thema erkannt wird

    @field_validator("name", mode="before")
    @classmethod
    def strip(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v

    @model_validator(mode="after")
    def check_words(self):
        self.words = list(dict.fromkeys(w.strip() for w in self.words if w.strip()))
        if not self.words or any(not 2 <= len(w) <= 60 for w in self.words):
            raise ValueError(f"„{self.name}“: Bitte Stichwörter mit 2 bis 60 Zeichen angeben, getrennt durch Kommas.")
        return self


class TopicsIn(BaseModel):
    revision: int  # Stand, auf dem die Änderung beruht
    topics: list[TopicIn] = Field(min_length=3, max_length=12)  # so viele Sektoren lassen sich noch lesen


class SentenceRef(BaseModel):
    partner_id: int  # ID des Geschäftspartners
    key: str = Field(max_length=64)  # Kennung des Satzes, siehe topics.key


class CorrectionIn(SentenceRef):
    topic: int | None  # None = gehört nicht in den Radar
    caveat: bool = False  # der Satz enthält einen Vorbehalt


class ShareIn(BaseModel):
    percent: float | None = Field(default=None, gt=0, le=100, allow_inf_nan=False)  # None = Anteil unbekannt


class PartnerUpdate(PartnerIn):
    version: int  # Stand, auf dem die Änderung beruht
