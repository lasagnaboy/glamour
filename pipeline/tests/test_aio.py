import json
import urllib.error

import pytest

from glamour_pipeline import aio
from glamour_pipeline.aio import AioLookup, NetworkError, http_get_json, lookup_key, parse_title_date
from glamour_pipeline.inscriptions import InscriptionInfo

AIO = aio.AIO_BASE + "/inscription/"
CONC = aio.IG_CONCORDANCE_BASE


def record(path, title, key="AIO_1"):
    return 200, {"url": f"www.atticinscriptions.com/inscription/{path}", "aio_key": key, "translation_title": title}


class FakeAio:
    """Serves canned responses by URL; anything unknown is AIO's 500. Records every request."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        r = self.responses.get(url, (500, None))
        if isinstance(r, Exception):
            raise r
        return r


BASE = {
    AIO + "list_all_inscriptions.json?page=1": (200, {"count": 1, "next": None, "inscriptions": [
        {"aio_key": "AIO_9", "url": "www.atticinscriptions.com/inscription/IGI3/15b-and-c"}]}),
    CONC: (200, {"IG I²": [{"value": 4782, "text": "IG I² 39"}, {"value": 2608, "text": "IG I² 76"}]}),
    f"{CONC}/4782": (200, {"ig": [{"number": "IG I³ 40"}, {"number": "IG Is p. 10, n. 27a"}]}),
    f"{CONC}/2608": (200, {"ig": [{"number": "IG Is p. 59, n. 27b"}]}),
    AIO + "IGI3/40.json": record("IGI3/40", "Athenian relations with Chalkis"),
    AIO + "IGII2/107.json": record("IGII2/107", "Decrees for Mytilene, 369-367 BC", "AIO_808"),
    AIO + "IGI3/78a.json": record("IGI3/78a", "On the first-fruits at Eleusis"),
    AIO + "IGI3/15b-and-c.json": record("IGI3/15b-and-c", "Decrees"),
}


def lookup(tmp_path, responses=BASE, overrides=None):
    fake = FakeAio(responses)
    return AioLookup(tmp_path / "aio.json", tmp_path / "conc.json", fetch=fake, pause=0, overrides=overrides), fake


@pytest.mark.parametrize("title,expected", [
    ("Decrees for Mytilene, 369-367 BC", (-369, "369-367 BC")),
    ("Reaffirmed alliance with Egesta, 418/7 BC", (-418, "418/7 BC")),
    ("Decrees honouring Neapolis in Thrace, 410/9 and ca. 407 BC", (-410, "410/9 and ca. 407 BC")),
    ("Letters from Plotina and Hadrian (121 AD)", (121, "121 AD")),
    ("Honours for 300 men", (None, None)),
    (None, (None, None)),
])
def test_parse_title_date(title, expected):
    assert parse_title_date(title) == expected


def test_lookup_key_uses_leading_number():
    assert lookup_key(InscriptionInfo("IG", "IG 22.223B4", "", aio_code="IGII2", number="223B4")) == "IGII2/223"
    assert lookup_key(InscriptionInfo("IG", "IG 4.1", "", number="1")) is None


def test_direct_record_with_title_date(tmp_path):
    lk, _ = lookup(tmp_path)
    rec = lk.resolve("IGII2/107")
    assert rec == {"aioKey": "AIO_808", "url": "https://www.atticinscriptions.com/inscription/IGII2/107",
                   "title": "Decrees for Mytilene, 369-367 BC", "date": "369-367 BC", "year": -369}


def test_ig_i2_goes_through_concordance(tmp_path):
    lk, fake = lookup(tmp_path)
    rec = lk.resolve("IGI2/39")
    assert rec["via"] == "IGI3/40" and rec["year"] is None
    assert AIO + "IGI2/39.json" not in fake.calls  # AIO rejects IG I² numbers; don't ask


def test_override_fills_concordance_gap_and_suffix_fallback(tmp_path):
    lk, _ = lookup(tmp_path)
    assert lk.resolve("IGI2/76") is None          # concordance has no IG I³ number
    lk, _ = lookup(tmp_path, overrides={76: [78]})
    assert lk.resolve("IGI2/76")["via"] == "IGI3/78a"


def test_suffixed_id_from_index(tmp_path):
    lk, _ = lookup(tmp_path)
    assert lk.resolve("IGI3/15")["via"] == "IGI3/15b-and-c"


def test_run_caches_null_but_not_network_failures(tmp_path):
    responses = dict(BASE)
    responses[AIO + "IGII2/30.json"] = NetworkError("timed out")
    lk, _ = lookup(tmp_path, responses)
    report = lk.run(["IGII2/107", "IGII2/99999", "IGII2/30"])
    assert (report.found, report.not_in_aio, report.failed) == (1, 1, ["IGII2/30"])
    saved = json.loads((tmp_path / "aio.json").read_text())["records"]
    assert saved["IGII2/99999"] is None and "IGII2/30" not in saved
    conc = json.loads((tmp_path / "conc.json").read_text())
    assert conc["source"]["license"] == "CC BY 4.0"

    # A second run asks only for what failed.
    lk2, fake2 = lookup(tmp_path)
    report = lk2.run(["IGII2/107", "IGII2/99999", "IGII2/30"])
    assert report.cached == 2 and fake2.calls[0] == AIO + "IGII2/30.json"


class _Resp:
    status = 200

    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_http_get_json_retries_network_errors_only(monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(req.full_url)
        if req.full_url.endswith("/500"):
            raise urllib.error.HTTPError(req.full_url, 500, "Server Error", {}, None)
        if len(calls) < 3:
            raise urllib.error.URLError("connection reset")
        return _Resp(b'{"ok": true}')

    monkeypatch.setattr(aio.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(aio.time, "sleep", lambda s: None)
    assert http_get_json("https://x/ok") == (200, {"ok": True})
    assert len(calls) == 3
    calls.clear()
    assert http_get_json("https://x/500") == (500, None)
    assert len(calls) == 1  # 5xx is an answer ("not in AIO"), not retried


def test_http_get_json_gives_up(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(aio.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(aio.time, "sleep", lambda s: None)
    with pytest.raises(NetworkError):
        http_get_json("https://x/", attempts=2)
