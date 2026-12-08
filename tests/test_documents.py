from datetime import date

import numpy as np
import pytest

from uo.validation.documents import Declaration, licence_number, read, render


def test_licence_number_encodes_date_of_birth():
    g = np.random.default_rng(0)
    n = licence_number("SMITH", date(1987, 3, 9), female=True, rng=g)
    assert n[:5] == "SMITH"
    assert n[5:11] == "853097"  # decade 8, month 03+50, day 09, year 7


@pytest.mark.parametrize("kind", ["ncd_proof", "address_proof", "identity_check"])
def test_a_clean_genuine_document_is_cleared(kind):
    d = Declaration("JONES", date(1979, 11, 2), 6, 4)
    g = np.random.default_rng(1)
    assert read(kind, render(kind, d, g, noise=0.0), d).status == "clear"


def test_inflated_ncd_is_flagged_with_a_reason():
    truth = Declaration("KHAN", date(1990, 1, 1), 2, 5)
    lie = Declaration("KHAN", date(1990, 1, 1), 6, 5)
    r = read("ncd_proof", render("ncd_proof", truth, np.random.default_rng(2), noise=0.0), lie)
    assert r.status == "mismatch" and "2 years" in r.reason and "declared 6" in r.reason


def test_a_postcode_in_a_dearer_band_is_flagged():
    truth = Declaration("PATEL", date(1990, 1, 1), 2, 9)
    lie = Declaration("PATEL", date(1990, 1, 1), 2, 3)
    r = read("address_proof", render("address_proof", truth, np.random.default_rng(3), noise=0.0), lie)
    assert r.status == "mismatch" and r.fields["band"] == "9"


def test_a_tampered_licence_number_is_flagged():
    d = Declaration("EVANS", date(1984, 6, 15), 3, 3)
    text = render("identity_check", d, np.random.default_rng(4), noise=0.0)
    tampered = text.replace("806154", "806194")
    assert tampered != text
    assert read("identity_check", tampered, d).status == "mismatch"


def test_garbage_goes_to_a_person_not_to_clear():
    d = Declaration("BROWN", date(1980, 1, 1), 3, 3)
    for kind in ("ncd_proof", "address_proof", "identity_check"):
        assert read(kind, "@@@ unreadable scan @@@", d).status == "unreadable"


def test_reader_quality_on_noisy_documents(reader_quality):
    for kind, q in reader_quality.items():
        assert q["honest_clear"] > 0.9, kind
        assert q["mismatch_recall"] > 0.9, kind
