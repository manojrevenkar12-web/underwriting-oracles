"""Proof documents and the reader that checks them against what the applicant declared.

The reader extracts fields from OCR text and code compares them with the declaration. It never decides on
its own judgement: a document is cleared only when every field it needs is read and matches; anything else
goes to a person. A language model could replace the extraction step behind the same interface; the
comparison stays in code.

Three documents are read:
- NCD proof from the previous insurer: years of no-claims discount.
- Proof of address (utility bill or council tax): the postcode, which maps to a rating band.
- Driving licence: date of birth, and the UK licence number, whose digits 6-11 encode the date of birth.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import numpy as np

# Postcode districts used by this simulation, by rating band (1 = cheapest). Invented for the simulation.
BAND_DISTRICTS: dict[int, tuple[str, ...]] = {
    1: ("HR6", "LD3", "TD9"),
    2: ("EX20", "PH8", "SY15"),
    3: ("CA12", "DL8", "TA22"),
    4: ("GL7", "NR21", "YO62"),
    5: ("BA2", "CB4", "OX3"),
    6: ("LS6", "NG7", "PO4"),
    7: ("B11", "M14", "S2"),
    8: ("L6", "BD8", "LE5"),
    9: ("E12", "N17", "SE15"),
    10: ("E1", "N1", "SW9"),
}
DISTRICT_BAND = {d: b for b, ds in BAND_DISTRICTS.items() for d in ds}
SURNAMES = ("SMITH", "PATEL", "JONES", "WILLIAMS", "TAYLOR", "BROWN", "DAVIES", "KHAN", "EVANS", "WILSON")
FORENAMES = ("OLIVER", "AMELIA", "MOHAMMED", "ISLA", "GEORGE", "AVA", "ARTHUR", "MIA", "NOAH", "GRACE")
INSURERS = ("Admiral", "Aviva", "Direct Line", "LV=", "Hastings", "Churchill", "AXA", "esure")


@dataclass(frozen=True)
class Declaration:
    """What the applicant told us, as the reader needs it."""

    surname: str
    birth: date
    ncd_years: int
    postcode_band: int


@dataclass(frozen=True)
class Reading:
    status: str  # "clear" | "mismatch" | "unreadable"
    fields: dict[str, str]
    reason: str = ""


# ---------------------------------------------------------------------------------------------- generator


def licence_number(surname: str, birth: date, female: bool, rng: np.random.Generator) -> str:
    """UK driving licence number: 5 surname letters, decade, month (+50 for women), day, year, initials, check."""
    s = (surname.upper() + "99999")[:5]
    month = birth.month + (50 if female else 0)
    core = f"{s}{str(birth.year)[2]}{month:02d}{birth.day:02d}{str(birth.year)[3]}"
    tail = (
        "".join(rng.choice(list("ABCDEFGHJKLMNPRSTUVWXYZ"), 2))
        + str(rng.integers(0, 10))
        + "".join(rng.choice(list("ABCDEFGHJKLMNPRSTUVWXYZ"), 2))
    )
    return core + tail


def _noise(text: str, rng: np.random.Generator, level: float) -> str:
    """OCR damage: confusable characters, dropped spaces, stray case changes."""
    swaps = {"0": "O", "O": "0", "1": "l", "l": "1", "5": "S", "S": "5", "8": "B", "B": "8"}
    out = []
    for ch in text:
        r = rng.random()
        if ch in swaps and r < level:
            out.append(swaps[ch])
        elif ch == " " and r < level / 2:
            continue
        elif ch.isalpha() and r < level / 3:
            out.append(ch.swapcase())
        else:
            out.append(ch)
    return "".join(out)


def render(kind: str, truth: Declaration, rng: np.random.Generator, noise: float = 0.02, female: bool = False) -> str:
    """The text an OCR engine would return for a genuine document showing the truth."""
    name = f"{rng.choice(FORENAMES)} {truth.surname}"
    if kind == "ncd_proof":
        layout = rng.integers(0, 3)
        ins = rng.choice(INSURERS)
        if layout == 0:
            t = f"{ins} Insurance\nRenewal notice\nPolicyholder: {name}\nNo Claims Discount: {truth.ncd_years} years\n"
        elif layout == 1:
            t = f"Dear {name},\nYour no claims bonus with {ins} now stands at {truth.ncd_years} year(s).\n"
        else:
            t = f"PROOF OF NCD | {ins}\nNAME {name}\nNCB YEARS {truth.ncd_years}\nCLAIMS 0\n"
    elif kind == "address_proof":
        district = str(rng.choice(BAND_DISTRICTS[truth.postcode_band]))
        letters = list("ABDEFGHJLNPQRSTUWXYZ")
        sector, a, b = rng.integers(1, 10), rng.choice(letters), rng.choice(letters)
        pc = f"{district} {sector}{a}{b}"
        supplier = rng.choice(("Octopus Energy", "British Gas", "Thames Water", "Council Tax"))
        house, amount = rng.integers(1, 200), rng.integers(30, 300)
        t = f"{supplier}\nBill for {name}\n{house} High Street\n{pc}\nAmount due £{amount}.00\n"
    elif kind == "identity_check":
        num = licence_number(truth.surname, truth.birth, female, rng)
        dob = f"{truth.birth:%d.%m.%Y}"
        t = f"DRIVING LICENCE\n1. {truth.surname}\n2. {name.split()[0]}\n3. {dob} UNITED KINGDOM\n5. {num}\n"
    else:
        raise ValueError(kind)
    return _noise(t, rng, noise)


# ---------------------------------------------------------------------------------------------- reader


def _digits(s: str) -> str:
    return s.translate(str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "S": "5", "B": "8"}))


_NCD = [
    re.compile(r"no\s*claims?\s*(?:discount|bonus).{0,45}?\b([0-9OolISB]{1,2})\s*year", re.I),
    re.compile(r"ncb\s*years\s*([0-9OolISB]{1,2})", re.I),
]
_POSTCODE = re.compile(r"\b([A-Z]{1,2}[0-9OolISB]{1,2})\s?([0-9OolISB][A-Z]{2})\b", re.I)
_DOB = re.compile(r"3\.\s*([0-9OolISB]{2})\.([0-9OolISB]{2})\.([0-9OolISB]{4})")
_LIC = re.compile(r"5\.\s*([A-Z9]{5}[0-9OolISB]{6}[A-Z0-9]{5})", re.I)


def read(kind: str, text: str, declared: Declaration) -> Reading:
    """Extract the fields a document needs and compare them with the declaration."""
    if kind == "ncd_proof":
        for pat in _NCD:
            m = pat.search(text)
            if m:
                years = int(_digits(m.group(1)))
                f = {"ncd_years": str(years)}
                if years >= declared.ncd_years:
                    return Reading("clear", f)
                return Reading("mismatch", f, f"document shows {years} years, declared {declared.ncd_years}")
        return Reading("unreadable", {}, "no NCD figure found")
    if kind == "address_proof":
        for m in _POSTCODE.finditer(text):
            district = m.group(1).upper()
            district = district[: len(district) - len(re.sub(r"^[A-Z]+", "", district))] + _digits(
                re.sub(r"^[A-Z]+", "", district)
            )
            band = DISTRICT_BAND.get(district)
            if band is None:
                continue
            f = {"district": district, "band": str(band)}
            if band <= declared.postcode_band:
                return Reading("clear", f)
            return Reading("mismatch", f, f"postcode is band {band}, declared band {declared.postcode_band}")
        return Reading("unreadable", {}, "no known postcode found")
    if kind == "identity_check":
        d, li = _DOB.search(text), _LIC.search(text)
        if not d or not li:
            return Reading("unreadable", {}, "date of birth or licence number missing")
        try:
            dob = date(int(_digits(d.group(3))), int(_digits(d.group(2))), int(_digits(d.group(1))))
        except ValueError:
            return Reading("unreadable", {}, "date of birth not a date")
        lic = li.group(1)
        enc = _digits(lic[5:11])
        if not enc.isdigit():
            return Reading("unreadable", {}, "licence number not readable")
        lic = lic[:5].upper() + enc + lic[11:].upper()
        month = int(enc[1:3]) % 50
        lic_ok = (
            enc[0] == str(dob.year)[2]
            and month == dob.month
            and int(enc[3:5]) == dob.day
            and enc[5] == str(dob.year)[3]
        )
        f = {"dob": dob.isoformat(), "licence": lic}
        if not lic_ok:
            return Reading("mismatch", f, "licence number does not encode the date of birth")
        if dob != declared.birth:
            return Reading("mismatch", f, "date of birth differs from the application")
        return Reading("clear", f)
    raise ValueError(kind)


# ---------------------------------------------------------------------------------------------- measuring the reader


def evaluate_reader(seed: int, per_kind: int = 1500, noise: float = 0.02) -> dict[str, dict[str, float]]:
    """Measure the reader on generated documents with a known answer.

    honest_clear: share of documents that match the declaration and are cleared without a person.
    mismatch_recall: share of genuine documents that contradict the declaration and are flagged.
    """
    g = np.random.default_rng(np.random.SeedSequence([seed, 4242]))
    out: dict[str, dict[str, float]] = {}
    for kind in ("ncd_proof", "address_proof", "identity_check"):
        cleared = flagged = 0
        for i in range(per_kind):
            surname = str(g.choice(SURNAMES))
            birth = date(int(g.integers(1945, 2007)), int(g.integers(1, 13)), int(g.integers(1, 29)))
            truth = Declaration(surname, birth, int(g.integers(0, 12)), int(g.integers(1, 11)))
            female = bool(g.random() < 0.5)
            # honest: declaration equals truth
            if read(kind, render(kind, truth, g, noise, female), truth).status == "clear":
                cleared += 1
            # misrepresented: declaration better than the truth
            if kind == "ncd_proof":
                lie = Declaration(surname, birth, truth.ncd_years + int(g.integers(2, 6)), truth.postcode_band)
            elif kind == "address_proof":
                band = int(g.integers(3, 11))
                truth = Declaration(surname, birth, truth.ncd_years, band)
                lie = Declaration(surname, birth, truth.ncd_years, max(1, band - int(g.integers(2, 6))))
            else:
                lie = Declaration(surname, date(birth.year - int(g.integers(3, 12)), birth.month, birth.day), 0, 1)
            if read(kind, render(kind, truth, g, noise, female), lie).status == "mismatch":
                flagged += 1
            del i
        out[kind] = {"honest_clear": cleared / per_kind, "mismatch_recall": flagged / per_kind}
    return out
