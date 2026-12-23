"""Datenmodelle der API (werden von FastAPI automatisch geprüft)."""
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

AttributeType = Literal["text", "number", "date", "boolean", "select", "multi", "links", "contacts"]
DocumentKind = Literal["nda", "cooperation", "other"]


class AttributeIn(BaseModel):
    id: int | None = None  # None = neues Attribut
    name: str = Field(min_length=1, max_length=100)
    type: AttributeType = "text"
    required: bool = False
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
    attributes: list[AttributeIn] = Field(max_length=100)


class PartnerIn(BaseModel):
    values: dict[int, Any]  # Attribut-ID -> Wert


class DocumentIn(BaseModel):
    kind: DocumentKind
    valid_until: date | None = None  # None = unbefristet


class DocumentNew(DocumentIn):
    partner_id: int
    url: str = Field(max_length=2000)  # Link oder Pfad


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)

    @field_validator("text", mode="before")
    @classmethod
    def strip(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class NoteNew(NoteIn):
    partner_id: int


class NoteUpdate(NoteIn):
    revision: int  # Stand, auf dem die Änderung beruht


class ReleaseIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)  # Versionsnummer oder Titel
    released_on: date
    text: str = Field(min_length=1, max_length=10_000)

    @field_validator("title", "text", mode="before")
    @classmethod
    def strip(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class ReleaseUpdate(ReleaseIn):
    revision: int  # Stand, auf dem die Änderung beruht


class LinkRef(BaseModel):
    attribute: int  # ID eines Attributs vom Typ Links
    label: str


class ContactsExport(BaseModel):
    links: list[LinkRef] = Field(min_length=1, max_length=10_000)


class ContactRef(BaseModel):
    """Eine Person bei einem Geschäftspartner, benannt durch ihre Angaben: So trifft es nie eine andere."""
    partner_id: int
    attribute: int  # ID eines Attributs vom Typ Personen
    label: str
    email: str


class ReviewIn(BaseModel):
    months: int = Field(ge=1, le=120)  # so lange gilt eine Prüfung


class ShareIn(BaseModel):
    percent: float | None = Field(default=None, gt=0, le=100, allow_inf_nan=False)  # None = Anteil unbekannt


class PartnerUpdate(PartnerIn):
    version: int  # Stand, auf dem die Änderung beruht
