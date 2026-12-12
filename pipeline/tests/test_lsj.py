from pathlib import Path

from lxml import etree

from glamour_pipeline.authors import AuthorRegistry
from glamour_pipeline.lsj import parse_entry

REGISTRY = AuthorRegistry.load(Path(__file__).resolve().parents[1] / "config" / "authors.yaml")

ENTRY = """<entryFree id="n1" key="lo/gos" type="main"><orth lang="greek">lo/gos</orth>, <gen lang="greek">o(</gen>,
<sense n="A" id="n1.0" level="1"><tr>computation, reckoning</tr>
  <cit><quote lang="greek">l. dw/seis</quote><bibl n="urn:cts:greekLit:tlg0016.tlg001.perseus-grc1:3:142"><author>Hdt.</author><biblScope>3.142</biblScope></bibl></cit>,
  cf. <bibl n="urn:cts:greekLit:tlg0016.tlg001.perseus-grc1:143"><biblScope>143</biblScope></bibl>;
  <bibl><title>IG</title><biblScope>12.374.191</biblScope></bibl>
</sense>
<sense n="2" id="n1.1" level="3"><tr>account</tr> <bibl><author>Pi.</author><title>Fr.</title><biblScope>133</biblScope></bibl>; <bibl><author>Id.</author><title>O.</title><biblScope>2.70</biblScope></bibl></sense>
</entryFree>"""


def parse():
    entry, unknown = parse_entry(etree.fromstring(ENTRY), REGISTRY)
    return entry


def test_lemma_and_senses():
    e = parse()
    assert e.lemma == "λόγος"
    assert [s.path for s in e.senses] == [["I"], ["I", "2"]]
    assert e.senses[0].glosses == ["computation, reckoning"]


def test_elided_passage_is_completed_from_previous_citation():
    cits = parse().senses[0].citations
    assert cits[0].passage == ["3", "142"] and cits[0].author.id == "herodotus"
    assert cits[0].quote == "λ. δώσεις"
    assert cits[1].passage == ["3", "143"] and cits[1].author.id == "herodotus"


def test_documentary_titles_do_not_inherit_author():
    ig = parse().senses[0].citations[2]
    assert ig.author is None and ig.title == "IG"


def test_id_carries_author_forward():
    pi, idem = parse().senses[1].citations
    assert pi.author.id == "pindar" and idem.author.id == "pindar"


def test_sole_A_division_is_flattened():
    xml = """<entryFree id="n2" key="yuxh/" type="main"><orth lang="greek">yuxh/</orth>
    <sense n="A" id="a" level="1"><tr>life</tr></sense>
    <sense n="2" id="b" level="3"><tr>dear as life</tr></sense>
    <sense n="II" id="c" level="2"><tr>ghost</tr></sense>
    <sense n="b" id="d" level="4"><tr>shade</tr></sense></entryFree>"""
    entry, _ = parse_entry(etree.fromstring(xml), REGISTRY)
    assert [s.path for s in entry.senses] == [["I"], ["I", "2"], ["II"], ["II", "b"]]


INSCR = """<entryFree id="n3" key="dioi/khsis" type="main"><orth lang="greek">dioi/khsis</orth>
<sense n="A" id="i1" level="1"><tr>management</tr>
<bibl><title>IG</title><biblScope>12</biblScope></bibl> (<bibl><biblScope>5</biblScope></bibl>).<bibl><biblScope>653.56</biblScope></bibl> (Syros, <date>i B.C.</date>);
<bibl><title>IG</title><biblScope>22.1132.6</biblScope></bibl>, <bibl><biblScope>1028.28</biblScope></bibl> (<date>ii B.C.</date>);
<bibl><title>IG</title><biblScope>12.374.191</biblScope></bibl> (<placeName>Athens</placeName>, <date>v B.C.</date>)
</sense></entryFree>"""


def test_inscriptions_are_joined_dated_and_placed():
    from glamour_pipeline.inscriptions import InscriptionRegistry
    reg = InscriptionRegistry.load(Path(__file__).resolve().parents[1] / "config" / "inscriptions.yaml")
    entry, _ = parse_entry(etree.fromstring(INSCR), REGISTRY, reg)
    ins = [c.inscription for c in entry.senses[0].citations]
    assert [i.label for i in ins] == ["IG XII 5 653", "IG II² 1132", "IG II² 1028", "IG I² 374"]
    assert ins[0].place == "Syros" and ins[0].year == -50 and ins[0].dialect == "ionic"
    assert ins[1].year is None and ins[2].year == -150 and ins[2].dialect == "attic"
    assert ins[3].year == -450 and ins[3].aio_code == "IGI2"
