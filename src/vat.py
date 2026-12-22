"""UK VAT number and company-name primitives shared by every source."""
import re

_WEIGHTS = (8, 7, 6, 5, 4, 3, 2)
_NUM = r"(\d{3}[ .\-]?\d{4}[ .\-]?\d{2}|\d{3}[ .\-]?\d{3}[ .\-]?\d{3})(?!\d)"
# On a web page nine digits alone mean nothing: require a VAT label or a GB prefix.
VAT_RE = re.compile(
    r"(?:VAT|V\.A\.T\.?)[^0-9<>]{0,40}?(?:GB)?[ :\-]*" + _NUM + r"|\bGB[ \-]?" + _NUM, re.I)
_SUFFIX = {"LIMITED": "LTD", "INCORPORATED": "INC", "COMPANY": "CO", "CYFYNGEDIG": "LTD",
           "CYF": "LTD", "CCC": "PLC"}


def valid_checksum(vat: str) -> bool:
    """Nine digits; weighted sum plus the 2 check digits is 0 mod 97, or 42 mod 97 (the '9755' series)."""
    if not re.fullmatch(r"\d{9}", vat) or vat == "000000000":
        return False
    total = sum(w * int(d) for w, d in zip(_WEIGHTS, vat)) + int(vat[7:])
    return total % 97 == 0 or (total + 55) % 97 == 0


def clean_vat(raw) -> str | None:
    """Nine digits from a field that is supposed to hold a UK VAT number, else None."""
    s = re.sub(r"[^0-9A-Z]", "", str(raw or "").upper()).removeprefix("GB")
    if re.fullmatch(r"\d{12}", s):  # branch traders: 9 digits + 3-digit branch
        s = s[:9]
    return s if valid_checksum(s) else None


def find_vats(text: str) -> set[str]:
    hits = (re.sub(r"\D", "", a or b) for a, b in VAT_RE.findall(text))
    return {v for v in hits if valid_checksum(v)}


def norm_name(name: str) -> str:
    """Canonical company name. Keeps the legal form: ACME LTD and ACME LLP are different entities."""
    s = str(name or "").upper().replace("&", " AND ")
    s = re.sub(r"\bT/?AS?\b.*$", "", s) if re.search(r"\bT/A\b", s) else s
    s = re.sub(r"\bP\.?L\.?C\b\.?", "PLC", s)
    s = re.sub(r"['’.]", "", s)
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    words = [_SUFFIX.get(w, w) for w in s.split()]
    return " ".join(words[1:] if len(words) > 2 and words[0] == "THE" else words)
