"""Source 2, step 1: find public-spending datasets whose files carry a supplier VAT number column.

Reads only the first bytes of up to 3 CSV files per dataset and looks at the header.
"""
import concurrent.futures as cf, json, re
import requests

API = "https://ckan.publishing.service.gov.uk/api/3/action/package_search"
QUERIES = ["spend 25000", "spend over 500", "expenditure over 500", "payments to suppliers", "financial transactions data",
           "supplier VAT registration number"]
VAT_COL = re.compile(r"vat[\s_.]*(reg|no\b|num|id)|supplier[\s_]*vat", re.I)
S = requests.Session()
S.headers["User-Agent"] = "vat-research/0.1 (low volume)"


def datasets():
    found = {}
    for q in QUERIES:
        for start in range(0, 1000, 500):
            res = S.get(API, params=dict(q=q, rows=500, start=start), timeout=60).json()["result"]["results"]
            found.update({p["id"]: p for p in res})
            if len(res) < 500:
                break
    return list(found.values())


def head(url):
    try:
        with S.get(url, timeout=(5, 8), stream=True) as r:
            return next(r.iter_content(4096), b"").decode("latin-1") if r.status_code == 200 else f"HTTP {r.status_code}"
    except requests.RequestException as e:
        return type(e).__name__


def probe(p):
    urls = [r["url"] for r in p["resources"] if (r.get("format") or "").upper() == "CSV" or r["url"].lower().endswith(".csv")]
    urls = [u for u in urls if u.startswith("http") and "webarchive" not in u]
    picks = urls[-1:] + urls[len(urls) // 2:len(urls) // 2 + 1] + urls[:1]
    alive = False
    for u in dict.fromkeys(picks):
        t = head(u)
        alive |= "," in t
        line = next((l for l in t.splitlines()[:12] if VAT_COL.search(l)), None)
        if line:
            return dict(title=p["title"], org=(p.get("organization") or {}).get("title"), header=line[:300], urls=urls, hit=u)
    return dict(title=p["title"], header=None, alive=alive, n=len(urls))


def main():
    ds = datasets()
    with cf.ThreadPoolExecutor(32) as ex:
        res = list(ex.map(probe, ds))
    hits = [r for r in res if r["header"]]
    json.dump(hits, open("data/spend_hits.json", "w"), indent=1)
    print(json.dumps(dict(datasets=len(ds), with_csv=sum(1 for r in res if r.get("urls") or r.get("n")),
          readable=sum(1 for r in res if r["header"] or r.get("alive")), with_vat_column=len(hits),
          files_in_hits=sum(len(h["urls"]) for h in hits))))
    for h in sorted(hits, key=lambda h: -len(h["urls"]))[:40]:
        print(len(h["urls"]), h["org"], "|", h["header"][:170])


if __name__ == "__main__":
    main()
