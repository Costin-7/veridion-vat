"""Score links against HMRC. Outcomes:

confirmed  HMRC name equals the company's current or a previous name
group      HMRC name differs but shares its first distinctive word (e.g. CIVICA UK / CIVICA GROUP): own category
wrong      number is registered to somebody else
dead       HMRC does not know the number (deregistered, or a typo that passes the checksum)
"""
import collections, json, math, sqlite3
from vat import norm_name

GENERIC = {"THE", "UK", "BRITISH", "NATIONAL", "ROYAL", "LONDON", "LTD", "PLC", "LLP", "AND", "A", "GROUP", "NHS"}


def key(norm):
    return next((w for w in norm.split() if w not in GENERIC and len(w) > 1), norm)


def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 1.0)
    p, d = k / n, 1 + z * z / n
    m, h = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round((m - h) / d, 3), round((m + h) / d, 3))


def minority_claims(db):
    """(crn, vat) links, among the sampled and audited ones, where another, unrelated name claims the same number more often.

    Costin's rule is 'a number claimed by unrelated companies is not trusted'. Dropping every such
    number threw away mostly good links (see README), so only the minority claimants lose it.
    """
    votes = collections.defaultdict(collections.Counter)
    for vat, norm in db.execute("SELECT vat, norm FROM candidate"):
        votes[vat][key(norm)] += 1
    out = set()
    for crn, vat, norm in db.execute("""SELECT l.crn, l.vat, c.norm FROM link l CROSS JOIN company c ON c.crn = l.crn
                                         WHERE l.crn IN (SELECT crn FROM sample UNION SELECT crn FROM audit)"""):
        # only the links we score: 19k random reads on the 5.7M-row table take minutes on a cold disk
        c = votes[vat]
        top = max(c.values(), default=0)
        if len(c) > 1 and (c[key(norm)] < top or list(c.values()).count(top) > 1):
            out.add((crn, vat))
    return out


def outcome(db, crn, vat):
    row = db.execute("SELECT status, name FROM hmrc WHERE vat=?", (vat,)).fetchone()
    if row is None:
        return None
    if row[0] == "invalid":
        return "dead"
    owner = norm_name(row[1])
    names = [n for n, in db.execute("SELECT norm FROM company WHERE crn=? UNION SELECT norm FROM prev_name WHERE crn=?", (crn, crn))]
    # spaces ignored: HMRC writes initials as "T L R LTD" (we have TLR LTD) and hand-copied names can break a word
    if owner.replace(" ", "") in [n.replace(" ", "") for n in names]:
        return "confirmed"
    return "group" if key(owner) in map(key, names) else "wrong"


def report(title, outs):
    c, n = collections.Counter(outs), len(outs)
    bad = c["wrong"] + c["dead"]
    print(f"{title:34} n={n:3} confirmed={c['confirmed']:3} group={c['group']:2} wrong={c['wrong']:2} dead={c['dead']:2} | "
          f"FP {bad / n:.1%} {wilson(bad, n)} | FP if group counts as wrong {(bad + c['group']) / n:.1%} {wilson(bad + c['group'], n)}" if n else f"{title}: nothing checked")


def main():
    db = sqlite3.connect("data/work.db", timeout=60)
    bad = minority_claims(db)
    print("minority claims among scored links (dropped by the rule):", len(bad))
    rows = [(c, v, s, outcome(db, c, v)) for c, v, s in db.execute("SELECT crn, vat, source FROM audit")]
    print("\nPRECISION AUDIT (links as extracted, before HMRC)  pending:", sum(r[3] is None for r in rows))
    for s in ("peppol", "spend"):
        report(s + ", no rule", [r[3] for r in rows if r[2] == s and r[3]])
        report(s + ", minority claims dropped", [r[3] for r in rows if r[2] == s and r[3] and (r[0], r[1]) not in bad])
    print("\nPRECISION ON THE SAMPLE LINKS (every link found for a sampled company, before HMRC)")
    q = """SELECT s.grp, l.crn, l.vat, l.source FROM sample s JOIN link l USING(crn)
           UNION SELECT s.grp, w.crn, h.vat, 'web' FROM sample s JOIN web w USING(crn) JOIN hmrc h ON instr(w.vats, h.vat)"""
    sl = [(g, src, (c, v), outcome(db, c, v)) for g, c, v, src in db.execute(q).fetchall()]
    print("pending:", sum(o is None for *_, o in sl))
    for src in ("peppol", "spend", "web", None):
        pick = [x for x in sl if x[3] and (src is None or x[1] == src)]
        report(f"{src or 'all sources'}, no rule", [x[3] for x in pick])
        report(f"{src or 'all sources'}, minority claims dropped", [x[3] for x in pick if x[2] not in bad])
    print("\nAGREEMENT where two bulk sources both give a number for the same company")
    both = db.execute("""SELECT count(*), sum(a.vat = b.vat) FROM (SELECT crn, vat FROM link WHERE source='peppol') a
                         JOIN (SELECT crn, vat FROM link WHERE source='spend') b USING(crn)""").fetchone()
    print(f"peppol vs spend: {both[0]} company pairs, same number in {both[1]} ({both[1] / both[0]:.1%})")
    print("\nCOVERAGE (after HMRC)")
    for g, n in db.execute("SELECT grp, count(*) FROM sample GROUP BY 1").fetchall():
        best, src = {}, collections.defaultdict(set)
        q = """SELECT s.crn, l.vat, l.source FROM sample s JOIN link l USING(crn) WHERE grp=?
               UNION SELECT s.crn, h.vat, 'web' FROM sample s JOIN web w USING(crn) JOIN hmrc h ON instr(w.vats, h.vat) WHERE grp=?"""
        for crn, vat, s in db.execute(q, (g, g)).fetchall():
            o = outcome(db, crn, vat)
            if o in ("confirmed", "group") and (crn, vat) not in bad:
                src[s].add(crn)
                best[crn] = "confirmed" if "confirmed" in (o, best.get(crn)) else "group"
        c = collections.Counter(best.values())
        print(f"{g:9} n={n} confirmed={c['confirmed']} {wilson(c['confirmed'], n)} group={c['group']} by source:",
              {k: len(v) for k, v in src.items()})
    print("\nnon-confirmed, to read by hand:")
    for c, v, s, o in rows:
        if o in ("wrong", "group", "dead"):
            print(" ", o, s, "minority" if (c, v) in bad else "", "|", *db.execute("SELECT name FROM company WHERE crn=?", (c,)).fetchone(), "|", v,
                  *db.execute("SELECT name FROM hmrc WHERE vat=?", (v,)).fetchone())


if __name__ == "__main__":
    main()
