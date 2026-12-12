import json
from pathlib import Path

import pytest

from glamour_pipeline.greek import beta_to_greek, search_key, slugify, transliterate

CASES = json.loads((Path(__file__).resolve().parents[2] / "shared" / "search-key-cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,key", CASES)
def test_search_key_matches_shared_cases(text, key):
    assert search_key(text) == key


@pytest.mark.parametrize("beta,greek", [("lo/gos", "λόγος"), ("a)reth/", "ἀρετή"), ("yuxh/", "ψυχή"), ("u(/bris", "ὕβρις")])
def test_beta_code(beta, greek):
    assert beta_to_greek(beta) == greek


@pytest.mark.parametrize("greek,latin", [
    ("λόγος", "logos"), ("ψυχή", "psychē"), ("ὕβρις", "hybris"), ("εὐδαιμονία", "eudaimonia"),
    ("αἱρέω", "haireō"), ("ῥήτωρ", "rhētōr"), ("ἄγγελος", "angelos"), ("νοῦς", "nous"),
])
def test_transliterate(greek, latin):
    assert transliterate(greek) == latin


def test_slugify_with_homograph():
    assert slugify("δῆμος") == "demos"
    assert slugify("ὕβρις", 2) == "hybris-2"


def test_shard_names_match_front_end():
    from glamour_pipeline.build import shard_name
    assert [shard_name(k) for k in ("λογοσ", "θεοσ", "ξενοσ", "ο", "")] == ["lo", "qe", "ce", "o", "_"]
