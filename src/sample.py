"""Draw the samples. Fixed seed; none of them looks at whether a VAT number is known.

A 'random'   300 companies, uniform over live Companies House records
B 'supplier' 300 companies, uniform over UK suppliers in 2026 public award notices that carry a company number
C 'audit'    precision audit of the bulk links: 120 Peppol + 120 spending-file links, before any clean-up rule
"""
import concurrent.futures as cf, random, sqlite3
import requests

FTS = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"


def month_suppliers(m):
    crns = set()
    r = requests.get(FTS, timeout=60, params=dict(limit=100, stages="award",
                     updatedFrom=f"2026-{m:02d}-08T00:00:00", updatedTo=f"2026-{m:02d}-22T00:00:00"))
    for rel in r.json().get("releases", []):
        for p in rel.get("parties", []):
            for i in [p.get("identifier") or {}, *p.get("additionalIdentifiers", [])]:
                if "supplier" in p.get("roles", []) and i.get("scheme") == "GB-COH" and i.get("id"):
                    crns.add(i["id"].strip().upper().zfill(8))
    return crns


def main():
    db = sqlite3.connect("data/work.db", timeout=120)
    rng = random.Random(20261221)
    live = [c for c, in db.execute("SELECT crn FROM company ORDER BY crn")]
    a = rng.sample(live, 300)
    with cf.ThreadPoolExecutor(3) as ex:
        pool = sorted(set().union(*ex.map(month_suppliers, range(1, 13))))
    frame = [c for c in pool if db.execute("SELECT 1 FROM company WHERE crn=?", (c,)).fetchone()]
    print("supplier frame:", len(pool), "in award notices,", len(frame), "live")
    b = rng.sample(frame, min(300, len(frame)))
    db.executescript("DROP TABLE IF EXISTS sample; CREATE TABLE sample(grp TEXT, crn TEXT);"
                     "DROP TABLE IF EXISTS audit; CREATE TABLE audit(crn TEXT, vat TEXT, source TEXT);"
                     "DROP TABLE IF EXISTS to_check; CREATE TABLE to_check(vat TEXT, prio INT);")
    db.executemany("INSERT INTO sample VALUES(?,?)", [("random", c) for c in a] + [("supplier", c) for c in b])
    for src in ("peppol", "spend"):
        links = db.execute("SELECT crn, vat, source FROM link WHERE source=? ORDER BY crn, vat", (src,)).fetchall()
        db.executemany("INSERT INTO audit VALUES(?,?,?)", rng.sample(links, 120))
    db.execute("INSERT INTO to_check SELECT vat, 1 FROM audit")
    db.execute("INSERT INTO to_check SELECT l.vat, 0 FROM link l JOIN sample s USING(crn)")
    db.commit()
    print(db.execute("SELECT grp, count(DISTINCT s.crn), count(DISTINCT l.crn) FROM sample s LEFT JOIN link l USING(crn) GROUP BY 1").fetchall())
    print("to check:", db.execute("SELECT count(DISTINCT vat) FROM to_check").fetchone())


if __name__ == "__main__":
    main()
