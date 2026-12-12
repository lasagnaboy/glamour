"""Inscriptions cited in LSJ: reference normalization, LSJ's own dates and places, dialects."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12}
_CENTURY = re.compile(r"\b(?:(early|late|mid\.?)\s+)?([ivx]+)(?:\s*/\s*([ivx]+))?\s*(B\.\s?C\.|A\.\s?D\.)", re.I)
_YEAR = re.compile(r"\b(?:c\.\s*)?(\d{2,4})(?:\s*/\s*\d{1,4})?\s*(B\.\s?C\.|A\.\s?D\.)", re.I)
_IG_REF = re.compile(r"^(\d+(?:\(\d+\))?)\.?(.*)$")


def parse_lsj_date(text: str) -> int | None:
    """Turn LSJ date notes into a representative year (negative = BC).

    "iv B.C." → -350, "iv/iii B.C." → -300, "late v B.C." → -420, "c. 230 B.C." → -230.
    """
    t = text.strip(" ()")
    m = _YEAR.search(t)
    if m:
        y = int(m.group(1))
        return -y if m.group(2).upper().startswith("B") else y
    m = _CENTURY.search(t)
    if not m:
        return None
    qual, c1, c2, era = m.groups()
    a = _ROMAN.get(c1.lower())
    if a is None:
        return None
    bc = era.upper().startswith("B")
    if c2 and (b := _ROMAN.get(c2.lower())):
        # Boundary between two centuries: "iv/iii B.C." → 300 BC.
        boundary = min(a, b) * 100 if bc else max(a, b) * 100 - 100
        return -boundary if bc else boundary
    mid = a * 100 - 50
    if qual:
        q = qual.lower().rstrip(".")
        shift = 30 if q in ("early", "late") else 0
        # "early v B.C." is c. 480; "late v B.C." is c. 420 (BC counts down).
        if bc:
            mid += shift if q == "early" else -shift
        else:
            mid += -shift if q == "early" else shift
    return -mid if bc else mid


@dataclass
class InscriptionInfo:
    corpus: str                 # "IG", "SIG", ...
    ref: str                    # as LSJ prints it, e.g. "IG 12(5).653.56"
    label: str                  # normalized, e.g. "IG XII 5 653"
    volume: str | None = None   # LSJ volume token, e.g. "12(5)"
    number: str | None = None   # inscription number, e.g. "653"
    region: str | None = None
    place: str | None = None
    date_label: str | None = None
    year: int | None = None
    dialect: str | None = None
    aio_code: str | None = None  # AIO source code for Attic volumes, e.g. "IGII2"
    extra: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return {
            "corpus": self.corpus, "ref": self.ref, "label": self.label, "region": self.region,
            "place": self.place, "dateLabel": self.date_label,
        }


class InscriptionRegistry:
    def __init__(self, volumes: dict[str, dict], places: dict[str, str | None], abbreviations: dict[str, str] | None = None,
                 ig_i2_to_i3: dict | None = None):
        self.ig_i2_to_i3 = ig_i2_to_i3 or {}
        self.volumes = volumes
        self.places = places
        self.abbreviations = abbreviations or {}

    @classmethod
    def load(cls, path: Path) -> "InscriptionRegistry":
        if not path.exists():
            return cls({}, {})
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls(data.get("ig_volumes", {}), data.get("places", {}), data.get("place_abbreviations", {}),
                   data.get("ig_i2_to_i3", {}))

    def describe(self, corpus: str, scope: str, place: str | None, date_text: str | None) -> InscriptionInfo:
        scope = scope.replace(" ", "")
        info = InscriptionInfo(corpus=corpus, ref=f"{corpus} {scope}".strip(), label=f"{corpus} {scope}".strip())
        if corpus == "IG" and (m := _IG_REF.match(scope)):
            vol, rest = m.group(1), m.group(2)
            spec = self.volumes.get(vol)
            number = re.split(r"[.\s]", rest, maxsplit=1)[0] if rest else None
            info.volume, info.number = vol, number or None
            if spec:
                info.label = f"{spec['label']} {number}".strip() if number else spec["label"]
                info.region = spec.get("region")
                info.dialect = spec.get("dialect")
                info.aio_code = spec.get("aio")
        if place:
            key = place.strip().rstrip(",")
            key = self.abbreviations.get(key, key.rstrip("."))
            info.place = key
            if key in self.places and (self.places[key] or not info.dialect):
                info.dialect = self.places[key]
        if date_text:
            info.date_label = " ".join(date_text.strip(" ()").split())
            info.year = parse_lsj_date(date_text)
        return info
