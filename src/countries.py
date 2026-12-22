"""Beyond the UK: how often does each country's VAT ID appear on its own web pages, and does VIES say whose it is?

Same random Common Crawl slices as commoncrawl.py. A hit = a well-formed VAT ID of that country on a page
of that country's TLD. VIES is asked once per country, with an ID found in the crawl.
"""
import collections, concurrent.futures as cf, gzip, json, random, re, time
from urllib.parse import urlparse
import requests
from commoncrawl import BASE, CRAWL, records

SLICE = 3_000_000
IDS = {"uk": r"\bGB ?\d{3} ?\d{4} ?\d{2}\b", "de": r"\bDE ?\d{9}\b", "fr": r"\bFR ?[0-9A-HJ-NP-Z]{2} ?\d{3} ?\d{3} ?\d{3}\b",
       "it": r"\bIT ?\d{11}\b", "es": r"\bES ?[A-Z0-9]\d{7}[A-Z0-9]\b", "nl": r"\bNL ?\d{9}B\d{2}\b",
       "pl": r"\bPL ?\d{10}\b", "ro": r"\bRO ?\d{2,10}\b", "se": r"\bSE ?\d{10}01\b", "be": r"\bBE ?0?[01]\d{8}\b",
       "at": r"\bATU ?\d{8}\b", "dk": r"\bDK ?\d{8}\b"}
RX = {k: re.compile(v) for k, v in IDS.items()}


def scan(job):
    path, offset = job
    pages, hits, ex = collections.Counter(), collections.Counter(), {}
    for rec, _, _ in records(path, offset, SLICE):
        head, _, body = rec.partition("\r\n\r\n")
        m = re.search(r"WARC-Target-URI: (\S+)", head)
        tld = m and urlparse(m[1]).netloc.lower().rsplit(".", 1)[-1]
        if tld in RX:
            pages[tld] += 1
            if f := RX[tld].search(body):
                hits[tld] += 1
                ex.setdefault(tld, re.sub(r"\s", "", f[0]))
    return pages, hits, ex


def vies(cc, vat):
    r = requests.get(f"https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{vat}", timeout=30).json()
    return dict(valid=r.get("isValid"), name_returned=r.get("name") not in (None, "", "---"), error=r.get("userError"))


def main(n=64):
    paths = gzip.decompress(requests.get(f"{BASE}crawl-data/{CRAWL}/wet.paths.gz", timeout=60).content).decode().split()
    rng = random.Random(1222)
    jobs = [(p, rng.randrange(0, 50_000_000)) for p in rng.sample(paths, n)]
    t0 = time.time()
    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(scan, jobs))
    pages, hits, exs = collections.Counter(), collections.Counter(), {}
    for p, h, e in res:
        pages += p; hits += h
        for k, v in e.items():
            exs.setdefault(k, v)
    out = {}
    for tld in IDS:
        cc = {"uk": "GB", "se": "SE"}.get(tld, tld.upper())
        v = vies("EL" if cc == "GR" else cc, exs[tld][len(cc):]) if tld in exs and tld != "uk" else None
        out[tld] = dict(pages=pages[tld], with_vat_id=hits[tld], per_1000=round(1000 * hits[tld] / max(pages[tld], 1), 1),
                        example=exs.get(tld), vies=v)
        time.sleep(1)
    json.dump(dict(jobs=jobs, result=out), open("evidence/countries.json", "w"), indent=1)
    print(f"{n} slices, {time.time() - t0:.0f}s")
    for k, v in sorted(out.items(), key=lambda kv: -kv[1]["per_1000"]):
        print(k, v)


if __name__ == "__main__":
    main()
