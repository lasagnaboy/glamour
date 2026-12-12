"""Look up LSJ's Attic inscription citations in Attic Inscriptions Online (AIO).

Writes ``aio.json`` (config ``aio_cache``), which ``build`` reads; nothing here
runs during a normal build, so the site deploys even when AIO is down.

* Records come from AIO's REST API (``/inscription/{volume}/{id}.json``),
  never its HTML pages. The API has no date field, so a year is taken from the
  translation title when the title carries one ("Decrees for Mytilene,
  369-367 BC"); otherwise the record links out but leaves the citation undated.
* AIO answers a missing record with HTTP 500, not 404, so any 4xx/5xx except
  429 means "not in AIO" and is cached as ``null``. Only network failures and
  429 are retried; a reference that still fails is left out of the cache so the
  next run tries it again.
* AIO ids are not always bare numbers ("IGI3/78a", "IGI3/1-add-p-935"). The
  bare number is tried first, then ids with that leading number from AIO's
  index (``list_all_inscriptions``), then the number with an "a". The index
  lists each record only under its canonical source, so it can't stand in for
  the direct request (IG I³ 14 is reachable but is listed under another source).
* AIO does not accept IG I² numbers, which is what LSJ cites. They are mapped
  to IG I³ through the IG concordance of the Berlin-Brandenburg Academy
  (telota.bbaw.de/ig, CC BY 4.0), cached in ``ig_concordance.json``. That
  concordance has gaps; ``ig_i2_to_i3`` in inscriptions.yaml fills them.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from .inscriptions import InscriptionInfo

log = logging.getLogger(__name__)

AIO_BASE = "https://www.atticinscriptions.com"
IG_CONCORDANCE_BASE = "https://telota.bbaw.de/ig/api/concordance"
USER_AGENT = "glamour-pipeline (+https://github.com/lasagnaboy/glamour)"
SCHEMA_VERSION = 1

# IG volume labels as the BBAW concordance writes them.
_CONCORDANCE_VOLUME = {"IGI2": "IG I²"}
_I3_NUMBER = re.compile(r"^IG I³(?:,\s*\d+)?\s+(\d+)\s*$")
_LEADING_NUMBER = re.compile(r"^(\d+)")


class NetworkError(Exception):
    """The request never got an HTTP answer (or was rate limited) after retries."""


Fetch = Callable[[str], "tuple[int, object | None]"]


def http_get_json(url: str, *, attempts: int = 4, backoff: float = 2.0, timeout: float = 30.0) -> tuple[int, object | None]:
    """GET ``url``; return (status, parsed JSON or None). Retries network errors and 429 only."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    delay = backoff
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code != 429:
                return exc.code, None
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
            reason: object = "HTTP 429"
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as exc:
            # A 200 with a truncated or non-JSON body counts as a network failure too.
            wait, reason = delay, exc
        if attempt == attempts:
            raise NetworkError(f"{url}: {reason}")
        log.debug("retrying %s in %.0fs (%s)", url, wait, reason)
        time.sleep(wait)
        delay *= 2
    raise AssertionError("unreachable")


def lookup_key(ins: InscriptionInfo) -> str | None:
    """Key into aio.json for an LSJ inscription citation: "IGII2/107" for "IG 22.107.14".

    LSJ runs line numbers and faces into the number ("223B4" is no. 223, face B,
    line 4), so only the leading digits name the inscription.
    """
    if not (ins.aio_code and ins.number):
        return None
    m = _LEADING_NUMBER.match(ins.number)
    return f"{ins.aio_code}/{m.group(1)}" if m else None


# A date phrase ending in BC: "369-367 BC", "418/7 BC", "410/9 and ca. 407 BC".
_BC_DATE = re.compile(r"\b(?:c(?:a)?\.\s*)?(\d{2,4})(?:/\d{1,4})?(?:[^,;()]{0,30}?)\s*B\.?\s?C\b")
_AD_DATE = re.compile(r"\b(?:A\.?\s?D\.?\s*(\d{1,4})|(\d{1,4})\s*A\.?\s?D\b)")


def parse_title_date(title: str | None) -> tuple[int | None, str | None]:
    """Year and date text from an AIO translation title, if it has one.

    The first year named is used, since glamour plots first attestations:
    "…, 369-367 BC" → (-369, "369-367 BC"); "…, 418/7 BC" → (-418, "418/7 BC").
    """
    if not title:
        return None, None
    m = _BC_DATE.search(title)
    if m:
        return -int(m.group(1)), m.group(0).strip()
    m = _AD_DATE.search(title)
    if m:
        return int(m.group(1) or m.group(2)), m.group(0).strip()
    return None, None


def record_from_api(data: dict) -> dict:
    title = data.get("translation_title") or None
    year, date = parse_title_date(title)
    url = data.get("url") or ""
    if url and not url.startswith("http"):
        url = "https://" + url
    return {"aioKey": data.get("aio_key"), "url": url or None, "title": title, "date": date, "year": year}


@dataclass
class LookupReport:
    requested: int = 0
    cached: int = 0
    found: int = 0
    via_concordance: int = 0
    not_in_aio: int = 0
    failed: list[str] = field(default_factory=list)


class AioLookup:
    def __init__(self, aio_path: Path, concordance_path: Path, fetch: Fetch = http_get_json, pause: float = 0.5,
                 overrides: dict[str, list[str]] | None = None):
        self.overrides = {str(k): [str(n) for n in (v if isinstance(v, list) else [v])] for k, v in (overrides or {}).items()}
        self.aio_path = aio_path
        self.concordance_path = concordance_path
        self.fetch = fetch
        self.pause = pause
        self.records: dict[str, dict | None] = _load(aio_path).get("records", {})
        conc = _load(concordance_path)
        self.concordance: dict[str, dict[str, list[str]]] = conc.get("volumes", {})
        self._concordance_index: dict[str, dict[str, int]] | None = None
        self._api_cache: dict[str, dict | None] = {}
        self._aio_index: dict[str, dict[str, list[str]]] | None = None

    # -- AIO -----------------------------------------------------------------

    def _listed_ids(self, volume: str, number: str) -> list[str]:
        """Ids AIO's index lists in ``volume`` with leading number ``number``: "15" -> ["15b-and-c"]."""
        if self._aio_index is None:
            index: dict[str, dict[str, list[str]]] = {}
            url: str | None = f"{AIO_BASE}/inscription/list_all_inscriptions.json?page=1"
            while url:
                status, data = self.fetch(url)
                if status != 200 or not isinstance(data, dict):
                    raise NetworkError(f"AIO index {url}: HTTP {status}")
                for item in data.get("inscriptions", []):
                    vol, _, ident = item.get("url", "").rpartition("/inscription/")[2].partition("/")
                    if (m := _LEADING_NUMBER.match(ident)):
                        index.setdefault(vol, {}).setdefault(m.group(1), []).append(ident)
                nxt = data.get("next")
                url = ("https://" + nxt.split("://", 1)[-1]) if nxt else None
                if url and self.pause:
                    time.sleep(self.pause)
            self._aio_index = index
        return sorted((i for i in self._aio_index.get(volume, {}).get(number, []) if i != number), key=lambda i: (len(i), i))

    def _aio(self, key: str) -> dict | None:
        """AIO record for "IGI3/476", or None if AIO has no such record. Raises NetworkError."""
        if key in self._api_cache:
            return self._api_cache[key]
        if self.pause:
            time.sleep(self.pause)
        status, data = self.fetch(f"{AIO_BASE}/inscription/{key}.json")
        if status == 200 and isinstance(data, dict):
            rec = record_from_api(data)
        else:
            if status not in (404,) and status < 500:
                log.warning("AIO %s: unexpected HTTP %s, treating as not in AIO", key, status)
            rec = None
        self._api_cache[key] = rec
        return rec

    # -- IG concordance ------------------------------------------------------------

    def _ig_concordance(self, code: str, number: str) -> list[str] | None:
        """IG I³ numbers that the BBAW concordance gives for IG I² ``number`` ([] if none)."""
        volume = _CONCORDANCE_VOLUME.get(code)
        if volume is None:
            return None
        cached = self.concordance.setdefault(volume, {})
        if number in cached:
            return cached[number]
        if self._concordance_index is None:
            status, data = self.fetch(f"{IG_CONCORDANCE_BASE}")
            if status != 200 or not isinstance(data, dict):
                raise NetworkError(f"IG concordance index: HTTP {status}")
            self._concordance_index = {
                vol: {item["text"].removeprefix(vol).strip(): item["value"] for item in items}
                for vol, items in data.items() if vol in _CONCORDANCE_VOLUME.values()
            }
        item_id = self._concordance_index.get(volume, {}).get(number)
        if item_id is None:
            cached[number] = []
            return []
        status, data = self.fetch(f"{IG_CONCORDANCE_BASE}/{item_id}")
        if status != 200 or not isinstance(data, dict):
            raise NetworkError(f"IG concordance {volume} {number}: HTTP {status}")
        i3 = [m.group(1) for ig in data.get("ig", []) if (m := _I3_NUMBER.match(ig.get("number", "")))]
        cached[number] = i3
        return i3

    # -- one reference ---------------------------------------------------------

    def _first_record(self, volume: str, number: str) -> tuple[str, dict, list[str]] | None:
        """(AIO key, record, other AIO ids for the number) for the first id that AIO serves."""
        if (rec := self._aio(f"{volume}/{number}")):
            return f"{volume}/{number}", rec, []
        listed = self._listed_ids(volume, number)
        for ident in listed:
            if (rec := self._aio(f"{volume}/{ident}")):
                return f"{volume}/{ident}", rec, [i for i in listed if i != ident]
        if number + "a" not in listed and (rec := self._aio(f"{volume}/{number}a")):
            return f"{volume}/{number}a", rec, []
        return None

    def resolve(self, key: str) -> dict | None:
        code, number = key.split("/", 1)
        if code == "IGI2":
            i3 = self.overrides.get(number) or self._ig_concordance(code, number) or []
            for n in i3:
                if (hit := self._first_record("IGI3", n)):
                    return _with_via(*hit, key)
            # AIO lists a couple of texts under IG I² itself.
        hit = self._first_record(code, number)
        return _with_via(*hit, key) if hit else None

    def run(self, keys: Iterable[str], refresh: bool = False) -> LookupReport:
        report = LookupReport()
        for key in sorted(set(keys)):
            report.requested += 1
            if key in self.records and not refresh:
                report.cached += 1
                continue
            try:
                rec = self.resolve(key)
            except NetworkError as exc:
                log.warning("AIO lookup for %s failed, will retry next run: %s", key, exc)
                report.failed.append(key)
                continue
            self.records[key] = rec
            if rec is None:
                report.not_in_aio += 1
            else:
                report.found += 1
                report.via_concordance += key.startswith("IGI2/") and rec.get("via", "").startswith("IGI3/")
            log.info("%s: %s", key, f"{rec['title']} ({rec.get('via', key)})" if rec else "not in AIO")
        self.save()
        return report

    def save(self) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _write(self.aio_path, {
            "schema": SCHEMA_VERSION,
            "updatedAt": now,
            "source": {"name": "Attic Inscriptions Online", "url": AIO_BASE, "license": "CC BY-SA 3.0"},
            "note": ("Keys are LSJ's IG volume and inscription number. null: not in AIO. 'via': the AIO record linked, "
                     "when it differs (IG I² -> IG I³, or an id such as 78a). 'alternatives': other AIO ids for that number."),
            "records": dict(sorted(self.records.items())),
        })
        _write(self.concordance_path, {
            "schema": SCHEMA_VERSION,
            "updatedAt": now,
            "source": {"name": "Inscriptiones Graecae, IG-Konkordanz (BBAW)", "url": "https://telota.bbaw.de/ig/konkordanz",
                       "license": "CC BY 4.0"},
            "note": "IG I² number -> IG I³ numbers. [] means the concordance gives no IG I³ equivalent.",
            "volumes": {v: dict(sorted(m.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0))
                        for v, m in sorted(self.concordance.items())},
        })


def _with_via(aio_key: str, rec: dict, others: list[str], lsj_key: str) -> dict:
    out = dict(rec)
    if aio_key != lsj_key:
        out["via"] = aio_key
    if others:
        # LSJ's number covers several AIO records (fragments, addenda); the first is linked.
        out["alternatives"] = [f"{aio_key.split('/')[0]}/{i}" for i in others]
    return out


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
