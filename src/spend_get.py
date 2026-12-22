"""Source 2, step 2: download the spending files and extract (supplier, VAT, postcode) triples."""
import collections, concurrent.futures as cf, csv, hashlib, io, json, os, re, sqlite3, threading
from urllib.parse import urlparse
from spend_find import S, VAT_COL
from peppol import DDL
from vat import clean_vat, norm_name

DIR = "data/spend"
_host = collections.defaultdict(lambda: threading.Semaphore(6))  # stay polite to small NHS servers


def get(url):
    path = f"{DIR}/{hashlib.sha1(url.encode()).hexdigest()}.csv"
    if not os.path.exists(path):
        try:
            with _host[urlparse(url).netloc]:
                r = S.get(url, timeout=(5, 20))
        except Exception as e:
            return url, None, type(e).__name__
        if r.status_code != 200 or r.content[:1] == b"<":
            return url, None, f"HTTP {r.status_code}"
        open(path, "wb").write(r.content)
    return url, path, "ok"


def parse(url, path):
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    rows, cols, filled = [], None, 0
    for r in csv.reader(io.StringIO(text.replace("\0", ""), newline="")):
        if cols is None:
            low = [c.strip().lower() for c in r]
            v = next((i for i, c in enumerate(low) if VAT_COL.search(c)), None)
            n = next((i for i, c in enumerate(low) if re.match(r"(supplier|vendor|supplier name|vendor name|merchant)\b", c)
                      and "type" not in c and "post" not in c and "vat" not in c), None)
            if v is not None and n is not None:
                cols = (n, v, next((i for i, c in enumerate(low) if "post" in c and "cod" in c), None))
            continue
        n, v, p = cols
        if len(r) > max(n, v) and r[n].strip():
            vat = clean_vat(r[v])
            filled += sum(c.isdigit() for c in r[v]) >= 9
            if vat:
                pc = r[p].strip().upper() if p is not None and len(r) > p else None
                rows.append(("spend", vat, r[n].strip(), norm_name(r[n]), None, pc or None, url))
    return rows, filled


def main():
    os.makedirs(DIR, exist_ok=True)
    hits = json.load(open("data/spend_hits.json"))
    urls = list(dict.fromkeys(u for h in hits for u in h["urls"]))
    with cf.ThreadPoolExecutor(40) as ex:
        got = list(ex.map(get, urls))
    print("download", collections.Counter(s for _, _, s in got).most_common(8))
    rows, filled, files = [], 0, 0
    for u, p, _ in got:
        if p:
            try:
                a, b = parse(u, p)
            except csv.Error:
                continue
            rows += a; filled += b; files += bool(a)
    db = sqlite3.connect("data/work.db", timeout=120)
    db.execute(DDL)
    db.execute("DELETE FROM candidate WHERE source='spend'")
    db.executemany("INSERT OR IGNORE INTO candidate VALUES(?,?,?,?,?,?,?)", rows)
    db.commit()
    print(json.dumps(dict(files_with_vat=files, rows_with_9plus_digits_in_vat_field=filled, invoice_rows_with_valid_vat=len(rows),
          distinct_vat=len({r[1] for r in rows}), distinct_pairs=len({(r[1], r[3]) for r in rows}))))


if __name__ == "__main__":
    main()
