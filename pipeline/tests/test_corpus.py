from glamour_pipeline.corpus import snippet


def test_snippet_highlights_inflected_forms():
    text, spans = snippet("ἀλλὰ μᾶλλον ὅκως λόγον δώσεις τῶν μετεχείρισας χρημάτων.", "λόγος", 200)
    assert [text[a:b] for a, b in spans] == ["λόγον"]


def test_snippet_trims_long_text_around_match():
    long = "καὶ " * 200 + "ἀρετὴν ἔχει " + "καὶ " * 200
    text, spans = snippet(long, "ἀρετή", 120)
    assert len(text) <= 130 and text.startswith("… ") and text.endswith(" …")
    assert [text[a:b] for a, b in spans] == ["ἀρετὴν"]
