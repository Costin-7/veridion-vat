"""Source 1: Peppol Directory (e-invoicing address book). Scheme 9932 is 'UK VAT number'."""
import csv, gzip, io, json, re, sqlite3, urllib.request, os
from vat import clean_vat, norm_name

URL = "https://directory.peppol.eu/export/businesscards-csv"
RAW = "data/peppol.csv"   # served gzip-compressed
DDL = """CREATE TABLE IF NOT EXISTS candidate(source TEXT, vat TEXT, name TEXT, norm TEXT, crn TEXT,
         postcode TEXT, url TEXT, UNIQUE(source, vat, norm))"""


def main():
    if not os.path.exists(RAW):
        urllib.request.urlretrieve(URL, RAW)
    csv.field_size_limit(10**8)
    out, stats = [], dict(gb_9932=0, no_valid_vat=0, with_crn=0)
    with gzip.open(RAW, "rt", encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.reader(f, delimiter=";"):
            if "::9932:" not in r[0] or len(r) < 6:
                continue
            stats["gb_9932"] += 1
            pid = r[0].split("::9932:")[1]
            ids = dict(zip(r[4].split("\n"), r[5].split("\n")))
            vat = clean_vat(ids.get("VAT")) or clean_vat(pid)
            crn = re.sub(r"^GB", "", ids.get("OrgNr", "").upper().replace(" ", ""))
            crn = crn.zfill(8) if re.fullmatch(r"\d{6,8}|[A-Z]{2}\d{6}", crn) else None
            if not vat:
                stats["no_valid_vat"] += 1
                continue
            stats["with_crn"] += bool(crn)
            for name in r[1].split("\n"):
                name = re.sub(r"\s*\([a-z]{2}\)$", "", name).strip()
                out.append(("peppol", vat, name, norm_name(name), crn, None, r[0]))
    db = sqlite3.connect("data/work.db", timeout=120)
    db.execute(DDL)
    db.execute("DELETE FROM candidate WHERE source='peppol'")
    db.executemany("INSERT OR IGNORE INTO candidate VALUES(?,?,?,?,?,?,?)", out)
    db.commit()
    stats["distinct_vat"] = len({o[1] for o in out})
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
