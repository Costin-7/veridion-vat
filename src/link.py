"""Link candidates (name + VAT) to a Companies House number. Emits nothing when the name is ambiguous."""
import collections, sqlite3

DDL = """DROP TABLE IF EXISTS link;
CREATE TABLE link(crn TEXT, vat TEXT, source TEXT, method TEXT, cand_name TEXT, url TEXT, UNIQUE(crn, vat, source));"""


def main():
    db = sqlite3.connect("data/work.db", timeout=120)
    db.executescript(DDL)
    out, why = [], collections.Counter()
    for src, vat, name, norm, crn, pc, url in db.execute("SELECT * FROM candidate").fetchall():
        if crn and db.execute("SELECT 1 FROM company WHERE crn=?", (crn,)).fetchone():
            out.append((crn, vat, src, "crn", name, url)); why[src, "crn"] += 1
            continue
        hit = db.execute("SELECT crn, postcode FROM company WHERE norm=?", (norm,)).fetchall()
        if not hit:
            why[src, "no live company with this name"] += 1
        elif len(hit) == 1:
            out.append((hit[0][0], vat, src, "exact name", name, url)); why[src, "exact name"] += 1
        else:
            why[src, "ambiguous name"] += 1
    db.executemany("INSERT OR IGNORE INTO link VALUES(?,?,?,?,?,?)", out)
    db.commit()
    for k, v in sorted(why.items()):
        print(*k, v)
    print("companies", db.execute("SELECT count(DISTINCT crn) FROM link").fetchone()[0],
          "with >1 VAT", db.execute("SELECT count(*) FROM (SELECT crn FROM link GROUP BY crn HAVING count(DISTINCT vat)>1)").fetchone()[0])


if __name__ == "__main__":
    main()
