import pytest

from glamour_pipeline.inscriptions import parse_lsj_date


@pytest.mark.parametrize("text,year", [
    ("iv B.C.", -350), ("(iii B. C.)", -250), ("iv/iii B.C.", -300), ("ii A.D.", 150),
    ("late v B.C.", -420), ("early iv B.C.", -380), ("c. 230 B.C.", -230), ("Hellenistic", None),
])
def test_parse_lsj_date(text, year):
    assert parse_lsj_date(text) == year
