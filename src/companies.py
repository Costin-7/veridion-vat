"""Load the Companies House monthly snapshot into SQLite."""
import csv, io, sqlite3, zipfile
from vat import norm_name

DB = "data/work.db"


def main():
    db = sqlite3.connect(DB)
    db.executescript("""DROP TABLE IF EXISTS company; DROP TABLE IF EXISTS prev_name;
      CREATE TABLE company(crn TEXT PRIMARY KEY, name TEXT, norm TEXT, addr TEXT, town TEXT, postcode TEXT,
        category TEXT, status TEXT, incorporated TEXT, accounts TEXT, sic TEXT);
      CREATE TABLE prev_name(crn TEXT, norm TEXT);""")
    z = zipfile.ZipFile("data/companies.zip")
    rows, prev, n = [], [], 0
    with z.open(z.namelist()[0]) as f:
        rd = csv.DictReader(io.TextIOWrapper(f, "utf-8", errors="replace"))
        rd.fieldnames = [h.strip() for h in rd.fieldnames]
        for r in rd:
            crn = r["CompanyNumber"]
            rows.append((crn, r["CompanyName"], norm_name(r["CompanyName"]), r["RegAddress.AddressLine1"],
                         r["RegAddress.PostTown"], r["RegAddress.PostCode"], r["CompanyCategory"],
                         r["CompanyStatus"], r["IncorporationDate"], r["Accounts.AccountCategory"],
                         r["SICCode.SicText_1"]))
            prev += [(crn, norm_name(r[f"PreviousName_{i}.CompanyName"])) for i in range(1, 11)
                     if r.get(f"PreviousName_{i}.CompanyName")]
            n += 1
            if len(rows) >= 100_000:
                db.executemany("INSERT OR REPLACE INTO company VALUES(?,?,?,?,?,?,?,?,?,?,?)", rows)
                db.executemany("INSERT INTO prev_name VALUES(?,?)", prev)
                rows, prev = [], []
    db.executemany("INSERT OR REPLACE INTO company VALUES(?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO prev_name VALUES(?,?)", prev)
    db.executescript("CREATE INDEX ix_norm ON company(norm); CREATE INDEX ix_prev ON prev_name(crn);")
    db.commit()
    print("companies", n)
    for col in ("status", "accounts", "category"):
        print(col, db.execute(f"SELECT {col},count(*) c FROM company GROUP BY 1 ORDER BY c DESC LIMIT 16").fetchall())


if __name__ == "__main__":
    main()
