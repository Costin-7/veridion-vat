"""Source 4: how many UK VAT numbers sit in Common Crawl? Measure on random slices of WET files, then extrapolate."""
import concurrent.futures as cf, gzip, json, random, re, sys, time, zlib
from urllib.parse import urlparse
import requests
from vat import find_vats

CRAWL = "CC-MAIN-2026-47"
SLICE = 4_000_000
BASE = "https://data.commoncrawl.org/"
CRN = re.compile(r"(?:company|registration|registered)[^.]{0,60}?\b((?:0\d|1\d)\d{6}|(?:SC|NI|OC)\d{6})\b", re.I)


def records(path, offset, size):
    """WET files are one gzip member per page, so any byte range can be read from its first intact member."""
    r = requests.get(BASE + path, timeout=90, headers={"Range": f"bytes={offset}-{offset + size - 1}"})
    r.raise_for_status()
    buf, total = r.content, int(r.headers["Content-Range"].split("/")[1])
    pos = 0
    while (pos := buf.find(b"\x1f\x8b\x08", pos)) >= 0:
        d = zlib.decompressobj(31)
        try:
            out = d.decompress(buf[pos:])
        except zlib.error:
            pos += 1
            continue
        if not d.eof:
            return
        end = len(buf) - len(d.unused_data)
        yield out.decode("utf-8", "replace"), end - pos, total
        pos = end


def scan(job):
    path, offset = job
    used = total = pages = uk = 0
    vat_hits, pairs = {}, {}
    for rec, n, total in records(path, offset, SLICE):
        used += n
        head, _, body = rec.partition("\r\n\r\n")
        m = re.search(r"WARC-Target-URI: (\S+)", head)
        if not m:
            continue
        host = urlparse(m[1]).netloc.lower()
        pages += 1; uk += host.endswith(".uk")
        vats = find_vats(body) if "VAT" in body else set()
        for v in vats:
            vat_hits[v] = host
        crns = set(CRN.findall(body)) if vats else set()
        if len(vats) == 1 and len(crns) == 1:
            pairs[vats.pop()] = (crns.pop().upper(), m[1])
    return dict(used=used, total=total, pages=pages, uk=uk, vats=vat_hits, pairs=pairs)


def main(n):
    paths = gzip.decompress(requests.get(f"{BASE}crawl-data/{CRAWL}/wet.paths.gz", timeout=60).content).decode().split()
    rng = random.Random(20261221)
    jobs = [(p, rng.randrange(0, 50_000_000)) for p in rng.sample(paths, n)]
    t0 = time.time()
    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(scan, jobs))
    vats = {k: v for r in res for k, v in r["vats"].items()}
    pairs = {k: v for r in res for k, v in r["pairs"].items()}
    share = sum(r["used"] for r in res) / (len(paths) * sum(r["total"] for r in res) / n)
    json.dump(dict(jobs=jobs, vats=vats, pairs=pairs), open("evidence/commoncrawl_sample.json", "w"), indent=1)
    print(json.dumps(dict(crawl=CRAWL, wet_files=len(paths), slices=n, mb_read=round(sum(r["used"] for r in res) / 1e6),
          share_of_crawl=share, pages=sum(r["pages"] for r in res), uk_pages=sum(r["uk"] for r in res),
          distinct_vats=len(vats), one_vat_one_company_number=len(pairs), seconds=round(time.time() - t0))))
    for v, (c, u) in list(pairs.items())[:12]:
        print(v, c, u[:90])


if __name__ == "__main__":
    main(int(sys.argv[1]))
