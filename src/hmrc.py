"""HMRC verification, done by hand.

HMRC's terms forbid automating their online services, and API v2 production access needs a verified
organisation. So a person types each number into https://www.gov.uk/check-uk-vat-number and records the answer.
The sheet is blind: it does not show which company we expect, so the expectation cannot colour the answer.

  python src/hmrc.py export [N]     -> data/verificare_hmrc.xlsx (coverage numbers, plus N audit numbers)
  python src/hmrc.py import         -> table hmrc
"""
import re, sqlite3, sys
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from vat import valid_checksum

SHEET = "data/verificare_hmrc.xlsx"
DDL = "CREATE TABLE IF NOT EXISTS hmrc(vat TEXT PRIMARY KEY, status TEXT, name TEXT, address TEXT, checked_at TEXT)"


def queue(db, audit_n):
    """Coverage numbers first, then the audit alternating between sources: stopping early stays unbiased."""
    known = {v for v, in db.execute("SELECT vat FROM hmrc")}
    first = [v for v, in db.execute("SELECT DISTINCT vat FROM to_check WHERE prio=0")]
    src = [[v for v, in db.execute("SELECT vat FROM audit WHERE source=? ORDER BY rowid", (s,))][:audit_n // 2]
           for s in ("peppol", "spend")]
    return [v for v in dict.fromkeys(first + [v for pair in zip(*src) for v in pair]) if v not in known]


def export(db, audit_n):
    wb = Workbook(); ws = wb.active
    ws.append(["Nr", "Cod TVA", "Nume la HMRC (sau INVALID)", "Cod postal la HMRC"])
    for i, v in enumerate(queue(db, audit_n), 1):
        ws.append([i, v, None, None])
    for c in ws[1]:
        c.font = Font(bold=True)
    for col, w in zip("ABCD", (6, 14, 60, 20)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    wb.save(SHEET)
    print(ws.max_row - 1, "numbers ->", SHEET)


def import_(db):
    n = 0
    for _, vat, name, pc in load_workbook(SHEET).active.iter_rows(min_row=2, max_col=4, values_only=True):
        if not name:
            continue
        vat, name = re.sub(r"\D", "", str(vat)).zfill(9), str(name).strip()
        if not valid_checksum(vat):
            sys.exit(f"altered VAT number in the sheet: {vat}")
        bad = name.upper() == "INVALID"
        db.execute("INSERT OR REPLACE INTO hmrc VALUES(?,?,?,?,datetime('now'))",
                   (vat, "invalid" if bad else "valid", None if bad else name, None if bad else pc))
        n += 1
    db.commit()
    print("imported", n)


if __name__ == "__main__":
    con = sqlite3.connect("data/work.db", timeout=60)
    con.execute(DDL)
    export(con, int(sys.argv[2]) if len(sys.argv) > 2 else 0) if sys.argv[1] == "export" else import_(con)
