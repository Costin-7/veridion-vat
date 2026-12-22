"""Source 3: the companies' own websites.

Companies House has no website column, so we guess domains from the name, then demand proof of
ownership on the site itself (company number, or full legal name plus registered postcode)
before believing any VAT number found there.
"""
import concurrent.futures as cf, html, re, socket, sqlite3, time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import requests
from vat import find_vats, norm_name

UA = "Mozilla/5.0 (compatible; vat-research/0.1; low volume)"
LEGAL = {"LTD", "PLC", "LLP", "CIC", "LP", "INC", "CO", "UK", "GROUP", "HOLDINGS"}
LINK = re.compile(r'href=["\']([^"\'#]+)["\'][^>]*>', re.I)
WANT = re.compile(r"contact|about|legal|privacy|terms|cookie|impressum|company-info|conditions", re.I)
DDL = """DROP TABLE IF EXISTS web; CREATE TABLE web(crn TEXT PRIMARY KEY, guesses INT, resolved INT, readable INT,
         site TEXT, proof TEXT, vats TEXT, vat_url TEXT)"""


def domains(norm):
    w = norm.split()
    while len(w) > 1 and w[-1] in {"LTD", "PLC", "LLP", "CIC", "LP", "INC", "CO"}:
        w.pop()
    core = [x for x in w if x not in LEGAL] or w
    names = dict.fromkeys(s.lower() for v in (w, core) for s in ("".join(v), "-".join(v)) if 3 <= len(s) <= 50)
    return [n + tld for n in names for tld in (".co.uk", ".com", ".uk", ".org.uk")]


def resolves(d):
    for h in (d, "www." + d):
        try:
            socket.getaddrinfo(h, 443)
            return h
        except (OSError, UnicodeError):
            pass


def page(s, url):
    try:
        with s.get(url, timeout=(4, 7), stream=True) as r:
            if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                return None, None
            raw = r.raw.read(1_500_000, decode_content=True)
            return r.url, raw.decode(r.encoding or "utf-8", errors="replace")
    except Exception:  # hostile input: any bad site is just an unreadable site
        return None, None


def text(h):
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


def proof(t, crn, norm, postcode):
    if re.search(rf"(?<!\d){crn.lstrip('0') if crn.isdigit() else crn}(?!\d)", t):
        return "company number"
    if postcode and postcode.replace(" ", "") in t.upper().replace(" ", "") and f" {norm} " in f" {norm_name(t)} ":
        return "legal name + postcode"


def crawl(row):
    crn, norm, pc = row
    guesses = domains(norm)
    hosts = [h for h in map(resolves, guesses) if h]
    readable, best = 0, None
    for h in hosts[:6]:
        s = requests.Session(); s.headers["User-Agent"] = UA
        final, body = page(s, f"https://{h}/")
        if not body:
            final, body = page(s, f"http://{h}/")
        if not body:
            continue
        readable += 1
        base = urlparse(final)
        rp = RobotFileParser()
        try:
            rb = s.get(f"{base.scheme}://{base.netloc}/robots.txt", timeout=(4, 5))
            rp.parse(rb.text.splitlines() if rb.status_code == 200 else [])
        except requests.RequestException:
            rp.parse([])
        links = dict.fromkeys(u for u in (urljoin(final, html.unescape(l)) for l in LINK.findall(body))
                              if WANT.search(urlparse(u).path) and urlparse(u).netloc == base.netloc)
        pages = [(final, text(body))]
        for u in sorted(links, key=len)[:6]:
            if rp.can_fetch(UA, u):
                f, b = page(s, u)
                if b:
                    pages.append((f, text(b)))
        pr = next((p for p in (proof(t, crn, norm, pc) for _, t in pages) if p), None)
        if pr:
            vats = {v: u for u, t in reversed(pages) for v in find_vats(t)}
            best = (h, pr, " ".join(sorted(vats)), next(iter(vats.values()), None))
            if vats:
                break
    return (crn, len(guesses), len(hosts), readable, *(best or (None, None, None, None)))


def main():
    db = sqlite3.connect("data/work.db", timeout=120)
    rows = db.execute("SELECT DISTINCT c.crn, c.norm, c.postcode FROM sample s JOIN company c USING(crn)").fetchall()
    t0 = time.time()
    with cf.ThreadPoolExecutor(96) as ex:   # every company is a different host
        done = list(ex.map(crawl, rows))
    db.executescript(DDL)                    # write at the end: never hold the lock while crawling
    db.executemany("INSERT INTO web VALUES(?,?,?,?,?,?,?,?)", done)
    db.executemany("INSERT INTO to_check VALUES(?,0)", [(v,) for d in done for v in (d[6] or "").split()])
    db.commit()
    print(f"{len(rows)} companies in {time.time() - t0:.0f}s")
    for r in db.execute("""SELECT grp, count(*), sum(resolved>0), sum(readable>0), sum(site IS NOT NULL),
                           sum(vats<>'') FROM sample JOIN web USING(crn) GROUP BY 1"""):
        print(dict(zip(("grp", "n", "domain_resolves", "readable", "site_proven", "vat_found"), r)))


if __name__ == "__main__":
    main()
