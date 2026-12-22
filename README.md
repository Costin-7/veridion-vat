# VAT Identifier Discovery: can a UK company VAT dataset be built from the open web?

**Short answer: partly, for the companies that matter most to the client, and not for the long tail.**

- **Public-sector suppliers:** free, legal sources give an HMRC-confirmed VAT number for about **1 in 10** of them (10.0%, 95% CI 7.1–13.9%, 300 sampled).
- **Any live UK company:** the same sources reach only **1 in 150** of a random draw (0.7%, CI 0.2–2.4%).
- **Accuracy:** before HMRC verification, about **1 in 7** numbers the pipeline links to a sampled company is wrong or dead (13.8%, CI 7.2–24.9%, 58 links). Another 1 in 7 belongs to the company's VAT *group* rather than to the company itself.
- **The source matters more than anything else:** in a 240-link audit, Peppol links were wrong or dead **5.8%** of the time (CI 2.9–11.6%), spend-file links **26.7%** (CI 19.6–35.2%), mostly numbers HMRC no longer knows.

So the HMRC check is not optional polish. It is the step that makes the data sellable.

The best sources were not the obvious ones (crawling company websites). They were:

1. **Peppol Directory**, the e-invoicing address book: 23,122 UK VAT numbers with names, as one free download.
2. **Public spending files** ("spend over £25,000"), where NHS trusts and departments publish the VAT number of each supplier they pay. This is a list of real B2B suppliers, close to the client's own population.

The main traps found:

- **Buyers writing their own VAT number in the supplier column.** For example, `888800181` is DEFRA's number, and it appears under 24 supplier names.
- **Numbers that went stale** after acquisitions.
- **HMRC's terms of use**, which forbid automating their checker. I broke that rule for 42 lookups before I read the terms; see 2.4.

---

## How to run

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
python src/test_vat.py          # checksum, extraction, names
python src/companies.py         # Companies House snapshot -> data/work.db (5.7M rows, ~4 min)
python src/peppol.py            # source 1
python src/spend_find.py        # source 2: which datasets have a VAT column
python src/spend_get.py         #           download + extract
python src/link.py              # attach candidates to company numbers
python src/sample.py            # draw the samples (fixed seed)
python src/web.py               # source 3: company websites, for the sampled companies
python src/commoncrawl.py 48    # source 4: measure Common Crawl
python src/countries.py         # beyond the UK
python src/hmrc.py export       # blind sheet for manual HMRC checks -> fill by hand -> python src/hmrc.py import
python src/evaluate.py          # all numbers in this document (copy in evidence/results.txt)
```

Everything runs on a laptop with free data. `data/` is not committed (about 2 GB). `evidence/` holds the outputs the numbers below come from.

---

## Part 1 — Research: what I tried, in order

### 1.1 Framing

There is no reverse lookup. HMRC answers "whose is number X?", never "what is company Y's number?". So every route must find a **(company, number) pair somewhere public** and then confirm it with HMRC.

Two facts shaped where to look:

- **The law makes some publication mandatory.** The Electronic Commerce (EC Directive) Regulations 2002, **reg. 6(1)(g)**, require any business providing an online service and subject to VAT to make its VAT number available. Invoices must also carry it. So the number is meant to be public in places where businesses sell or bill.
- **Most companies have no number at all.** The Companies House snapshot I used has **5,695,890** records (5,197,246 of them "Active"; the challenge's 4.2M is probably a stricter definition of live). Against roughly 2.18M VAT registrations, which also include sole traders, "not found" is the expected result for most companies. A low hit rate on a random sample is therefore not, by itself, a failure.

### 1.2 Sources that worked

| Source | What it is | What I ran | What came back |
|---|---|---|---|
| **Peppol Directory** | Public directory of e-invoicing participants. Scheme `9932` = UK VAT number. | `peppol.py` on the full CSV export (415 MB) | 23,305 UK entries, 23,122 distinct numbers that pass the checksum. Only 49 also carry a company number, so the rest are linked by name: 17,920 by an exact unique name, 5,138 had no live company with that name, 24 were ambiguous. |
| **Public spending data** | "Spend over £25,000" transparency files. Some publishers include the supplier's VAT number. | `spend_find.py` searched data.gov.uk's catalogue (2,795 datasets) and read the header of up to 3 files per dataset | **40 datasets (2,309 files)** have a VAT column, mostly NHS trusts and central bodies (NICE, DHSC, the former FCO and DFID, Ofwat, MHRA…). `spend_get.py` fetched 2,007 files (151 refused with 403, 148 with 429), giving **2,704 distinct numbers** for 3,430 supplier names. |
| **Company websites** | The company's own site (footer, contact, terms). | `web.py`: Companies House has no website column, so guess domains from the name, fetch the home page plus contact/legal pages (respecting robots.txt), and **accept a site only if it shows the company number, or the legal name plus the registered postcode** | Supplier sample: 212 of 300 had a resolving guessed domain, 80 sites were proven to belong to the company, 12 showed a VAT number. Random sample: 149 resolving, 16 proven, 3 with a number. |
| **Common Crawl** | Monthly public crawl of the web (~100,000 WET text files). | `commoncrawl.py`: 48 random 4 MB slices of CC-MAIN-2026-47 (191 MB, 62,525 pages, 0.0029% of the crawl) | **122 distinct valid UK VAT numbers**; on 46 of those pages exactly one UK company number sits next to exactly one VAT number, which is a ready-made pair. Most hits are shop and product pages, which is consistent with footers written to satisfy reg. 6. |

### 1.3 Dead ends, with the reason

| Path | Expected | What happened |
|---|---|---|
| HMRC API v1 | Free bulk checks | Retired: the endpoint answers `404 MATCHING_RESOURCE_NOT_FOUND`. |
| HMRC API v2 | Bulk checks at 3 requests/s | Needs OAuth credentials (`401 MISSING_CREDENTIALS`). Production access requires a **verified organisation**, not doable for an individual in the time available. |
| VIES for GB numbers | Second verifier | `INVALID_INPUT`: the UK left VIES after Brexit (only XI, Northern Ireland, remains). |
| HMRC EORI checker | EORI = `GB` + VAT number + `000`, so it could confirm numbers | It confirms the EORI is valid (`GB220430231000` → `valid: true`), but returns no name. That proves the number exists, not whose it is, so it is useless for matching. |
| Find a Tender (OCDS awards) | Supplier VAT numbers in procurement notices | In 100 award releases, suppliers carry `GB-COH` (company number, 52 of 117), `GB-NHS` or `GB-CHC`, and **never a VAT scheme**. Not a VAT source, but it became my **sampling frame of real suppliers** (Part 2). |
| Matching VAT by name across spend files | Every claimed supplier number is the supplier's | Some publishers put **their own** number in the column: `888800181` = DEFRA (HMRC confirmed), under 24 supplier names from Accenture to Capita. A checksum cannot catch this, only a cross-check. |
| Dropping every number that more than one name claims (first version of my rule) | Fewer false positives | It removed 7 sampled links, 6 of which HMRC confirmed as correct. Spend files often attach a supplier's correct number to a wrong extra name. Replaced by the majority rule in 2.2. |
| Downloading whole Common Crawl files | Simple | One connection gives ~0.4 MB/s from outside AWS. Byte-range slices from many random files are both faster and a better sample. |

---

## Part 2 — Proof of concept

### 2.1 Samples, drawn before looking at any VAT data

The challenge warns that a sample of companies known to publish VAT numbers proves nothing. Neither sample below looks at VAT data. Seeds are fixed in `sample.py`.

- **A — random:** 300 companies uniformly from all live Companies House records. This answers "how much of the UK can this reach?". Most of these are micro or dormant companies with no VAT registration, so this is a floor.
- **B — supplier:** 300 companies uniformly from the UK suppliers that carry a company number in **2026 award notices on Find a Tender** (the first 100 award releases of a two-week window in each month; 487 live companies in the frame). These are real B2B suppliers, chosen for being awarded a contract, not for publishing a VAT number. This is the closest free proxy for "the 40,000 suppliers of a manufacturer".
  - Bias: public-sector suppliers are larger and more formal than a manufacturer's average supplier, and the spend files come from the same world. So B is an **upper** estimate for the client and A a **lower** one. The truth for the client is somewhere between them.

### 2.2 Pipeline

1. **Extract** candidates `(vat, name, source)`. Keep only numbers that pass the UK checksum. Web pages need a "VAT" label or a `GB` prefix, never nine bare digits.
2. **Link** to a company number: use the source's company number if present, else an **exact normalised name** that is unique among live companies. Ambiguous names are skipped, not guessed.
3. **Minority-claim rule:** if the same number is claimed by unrelated names, it stays only with the name that claims it most often, and is dropped for the others.
4. **Verify on HMRC** and classify each link as:
   - `confirmed`: HMRC's name equals the company's current or a previous Companies House name;
   - `group`: a different name sharing the distinctive first word, e.g. *Civica UK Ltd* → *Civica Group Ltd*. This is usually a **VAT group**, where one number covers several companies. It is reported separately, neither right nor wrong. It is correct for matching invoices, but it does not identify a single company.
   - `wrong`: registered to someone else;
   - `dead`: HMRC does not know the number (deregistered, or replaced after an acquisition).

### 2.3 Results (`evidence/results.txt`)

**Coverage: companies with an HMRC-confirmed number**

| Sample | Confirmed | Group number only | Sources contributing |
|---|---|---|---|
| A random (300) | **2 (0.7%, CI 0.2–2.4%)** | 1 | Peppol 2, web 2 |
| B supplier (300) | **30 (10.0%, CI 7.1–13.9%)** | 7 | spend 28, web 10, Peppol 8 |

**Accuracy: links produced by the pipeline before HMRC, sample companies only**

| Source | Links checked | Confirmed | Group | Wrong | Dead | False-positive rate (wrong + dead) | …if group counted as wrong |
|---|---|---|---|---|---|---|---|
| Peppol | 12 | 10 | 0 | 0 | 2 | 16.7% (4.7–44.8%) | 16.7% |
| Spend files (rule on) | 31 | 23 | 5 | 1 | 2 | 9.7% (3.3–24.9%) | 25.8% |
| Websites | 15 | 9 | 3 | 2 | 1 | 20.0% (7.0–45.2%) | 40.0% |
| **All (rule on)** | **58** | **42** | **8** | **3** | **5** | **13.8% (7.2–24.9%)** | **27.6% (17.8–40.2%)** |
| All (no rule) | 63 | 44 | 9 | 4 | 6 | 15.9% (8.9–26.8%) | 30.2% |

How this was measured: every link the pipeline produced for the 600 sampled companies was checked on HMRC's public checker, and HMRC's registered name was compared with the Companies House name. The intervals are 95% Wilson intervals.

The three wrong links:

- *XMA Ltd* → a number registered to *Westcoast Ltd*, from a spend file.
- *J.P. Developers Ltd* → *Page & Page Group Ltd*, from a website. The site was proven to be J.P. Developers', but the number it showed is registered to a different company.
- *Barnardo's* → *Barnardo Services Ltd*, from a website. The name suggests the charity's trading company, but the rule only accepts a shared first word, and I did not verify the ownership, so it stays counted as wrong.

**Source audit: 120 random links from each bulk source** (`audit` table in `sample.py`, drawn from all links, not only sampled companies)

The sample above has too few links per source to compare sources, so I checked 240 more links on HMRC, chosen at random before looking at any of them.

| Source | Links checked | Confirmed | Group | Wrong | Dead | False-positive rate | …if group counted as wrong |
|---|---|---|---|---|---|---|---|
| Peppol | 120 | 113 | 0 | 0 | 7 | **5.8% (2.9–11.6%)** | 5.8% |
| Spend files | 120 | 79 | 9 | 10 | 22 | **26.7% (19.6–35.2%)** | 34.2% |
| Spend files, minority claims dropped | 106 | 72 | 7 | 6 | 21 | 25.5% (18.1–34.5%) | 32.1% |

What this says:

- **Peppol never gave a number registered to someone else.** All its errors are numbers HMRC no longer knows. That fits how Peppol works: a company registers its own number to receive e-invoices.
- **Spend files are 4–5 times worse,** and most of their errors (22 of 32) are dead numbers: the files go back to 2010, so they record numbers that have since been cancelled.
- **The minority-claim rule barely helps** (26.7% → 25.5%): it removes 4 of the 10 wrong links, but also 7 confirmed ones. A product should send contested numbers to review instead of dropping them.
- **Several "wrong" spend links look like subsidiaries invoiced under a parent's number with a different name**, e.g. *First Hampshire & Dorset* → *FirstGroup Plc*, *BioMed Central* → *Springer-Verlag London*. I did not verify ownership, so they stay counted as wrong; the true error rate is a little lower.

**Consistency without a reference:** where Peppol and the spend files both give a number for the same company (75 companies), they agree in **88%** of cases. Two independent sources agreeing is the cheapest signal of truth available at scale.

### 2.4 How HMRC was used, and a mistake I made

The first 42 lookups were made by a script that submitted HMRC's public web form slowly (one every 4 s, then 10 s). HMRC answered `429 Too Many Requests` after about 35 lookups. Only after that did I read the Developer Hub terms, which say software must not *"automate or replicate HMRC online services… including screen scraping"*.

I stopped the script, deleted it, and checked the remaining **245 numbers by hand** on gov.uk, using a blind sheet (`hmrc.py export`). The sheet shows only the number, not the company I expected, so the expectation could not colour the reading. Even by hand, HMRC answered `429` once when I went fast (about one lookup every 12 s), so I slowed down.

Hand-copied names sometimes broke a word in two (`LIMI TED`), and HMRC writes initials with spaces (`T L R LTD`). The comparison ignores spaces, which turned 4 false "wrong/group" results into confirmed ones.

As a check on the hand reading, I re-checked 6 "not found" answers for large, established organisations (two universities, Stryker UK, Steris, Radiometer, Mauser UK), where a dead number is surprising. All 6 were "not found" again: the spend files carry numbers that were cancelled since, not reading errors.

The 42 automated answers are kept because they are HMRC's real answers. All 287 answers are in `evidence/hmrc_checks.csv`, with a `method` column (`manual` / `script`); for manual rows the timestamp is when the sheet was imported. A production build must use API v2 under an approved organisation.

### 2.5 What these numbers do not capture

- **Small samples.** 58 checked sample links give an interval of about ±9 points. The 240-link audit is what makes the comparison between sources reliable; the decimals still are not.
- **Coverage is limited by linking, not only by finding.** 5,138 Peppol names and 1,905 spend names matched no live company exactly: trading names, abbreviations ("Bytes", "Adare"), dissolved companies, councils and charities. Fuzzy matching would raise coverage, at a cost in accuracy that I did not measure.
- **Stale numbers.** Spend files go back to 2010. One link dropped by the rule gave SoftwareOne the number that the spend files mostly attach to Comparex, which SoftwareOne absorbed; HMRC no longer knows it. I did not research why the other dead numbers are dead.
- **Websites:** domain guessing finds a proven site for only 5% (A) to 27% (B) of companies. A real pipeline needs a domain source (see Part 3).
- **Common Crawl numbers were found but not verified** on HMRC, so they are not counted in coverage.
- **Not fetched:** 302 of 2,309 spend files, which servers refused.

---

## Part 3 — With real resources

**What I would build:** the same four sources, each made complete, joined on company number, every number verified, and a refresh loop.

| Component | What changes | Rough cost |
|---|---|---|
| **HMRC API v2** (approved org) | Verification at 3 requests/s per application: 40k suppliers ≈ 4 h, 1M numbers ≈ 4 days. Recheck monthly. | free; engineering time |
| **Peppol + spend files** | All 40 datasets, plus local-authority "spend over £500" files, many of which are published on council sites rather than in the national catalogue. Daily diff of the Peppol export. | a few hundred files/month; ~0 |
| **Common Crawl, full pass over `.uk` and UK-addressed pages** | My slice found 122 numbers in 0.0029% of one crawl. If the 69 MB WET file I downloaded is typical, one crawl's 100,000 WET files are ~7 TB compressed; read inside AWS us-east-1 (no egress cost) with spot instances, a full pass is on the order of a day of compute per monthly crawl. Extract (company number, VAT) co-occurrences as pairs. | estimate: tens of dollars per crawl |
| **Domain discovery** | Replace domain guessing with a commercial firmographics or domain API, or with the domains Common Crawl already links to company numbers. | priced per lookup; the biggest variable cost |
| **Annotation team** | Resolve group numbers (is the subsidiary in the VAT group?), ambiguous names and trading names. Label 1% of output each month to keep measuring accuracy. | dominant human cost; spend it only on the cases rules cannot decide |

**Cost per company.** For the client's suppliers, bulk sources and HMRC cost almost nothing per company; the money goes into domain discovery and human review. A rough planning number is **a few pence per company**, plus review time for the ~1 in 7 cases that come out as group or contested. That is my estimate, not a measurement.

**What breaks first:**

1. **Name linking**: trading names and abbreviations.
2. **VAT groups**: HMRC returns the representative member's name, never the subsidiary's.
3. **Staleness of spend files.**
4. **HMRC rate limits** if rechecks are not scheduled.
5. **Silent format changes** in the spend CSVs: headers move and "Not set" fills the VAT column.

**What I would monitor:**

- the share of checked links that come back `wrong` or `dead`, by source and by source year;
- agreement between independent sources (88% today; a drop means one source drifted);
- the number of names claiming the same VAT number;
- the share of numbers older than N months without a recheck;
- the per-publisher share of rows with a VAT column, to catch format changes.

---

## Debate topics

**1. Enumerating checksum-valid numbers against HMRC.**
The checksum leaves 2 valid series out of 97, so about 2.1% of all 9-digit numbers pass: roughly **20 million candidates** (`test_vat.py` checks the ratio). At the API's 3 requests/s that is about 77 days per application, and it would return every registration, sole traders included.

It is a bad idea for three reasons:

- HMRC's terms forbid replicating their service, and I hit a rate limit after ~35 manual-speed lookups;
- the result is a register of mostly personal data: sole traders' names and home addresses;
- it still would not link numbers to company numbers, so the hard part, matching, remains.

It would make the product depend on behaviour HMRC can block at any moment.

**2. Keeping it current.**
Recheck every number on HMRC on a schedule, prioritised by risk: old source, company in liquidation, name change in Companies House. Use the monthly Companies House snapshot (or its streaming API) for dissolutions and renames, take the daily Peppol export as a diff, and prefer the most recent claim when sources disagree.

**3. Knowing it is wrong at scale without a reference.**
HMRC's returned name is itself a reference for each number, so automate the name comparison on every recheck. Above that:

- track agreement between independent sources;
- watch for one number claimed by many names;
- run monthly random audits with confidence intervals, as in Part 2;
- use the customer's own failed invoice matches as a feedback channel.

**4. Sources I would not use in a product.**

- **HMRC's web form, automated:** forbidden by their terms. I did it once by mistake and stopped.
- **Personal data of sole traders**, from any source: UK GDPR applies.
- **The Peppol Directory**, until its reuse licence is clear: it is published so that e-invoicing partners can find each other, and I have not checked its terms for commercial resale.

I am comfortable with spend files, which are government transparency data, normally under the Open Government Licence, and with facts extracted from Common Crawl and from company websites that publish the number by legal obligation, respecting robots.txt.

---

## Beyond the UK

Measured with the same Common Crawl slices (`countries.py`, 64 slices). For each country's own domain, I counted pages containing a well-formed VAT ID of that country, and asked VIES about one found ID.

| Country | Pages on its TLD | With a VAT ID | per 1,000 | VIES returns the name? |
|---|---|---|---|---|
| Romania | 381 | 32 | 84 | yes |
| Netherlands | 812 | 41 | 51 | yes |
| Italy | 1,030 | 45 | 44 | yes |
| Denmark | 313 | 6 | 19 | VIES busy (`MS_MAX_CONCURRENT_REQ`) |
| **UK** | 1,146 | 19 | 17 | n/a (HMRC does) |
| Austria | 282 | 4 | 14 | yes |
| France | 1,140 | 7 | 6 | yes |
| **Germany** | 2,402 | 14 | **6** | **no**, only valid/invalid |
| Poland | 1,117 | 5 | 4 | yes |
| **Spain** | 572 | 2 | **3.5** | **no** |
| Sweden | 364 | 1 | 3 | yes |

Caveats: the counts are small. The Romanian pattern is loose (`RO` + 2–10 digits), so its rate is inflated. Belgian IDs are usually written with dots, which my pattern misses. This is page-level, not company-level.

**Germany is a different problem, not the same one.**

- **Discovery is easier than these numbers suggest.** The Impressum is mandatory and must show the USt-IdNr when the company has one (§ 5 DDG, formerly TMG), but it sits on one page per site, not in every footer, so per-page counts understate it. A site-level crawl of Impressum pages would do better than my UK domain guessing.
- **Verification is harder.** VIES confirms a German number only as valid or invalid, with no name; I saw this on two tested numbers. Name and address matching goes through the federal tax office's qualified confirmation, which, to my understanding, requires the requester's own German VAT ID. I did not test it.
- **Pipeline:** the extraction and linking pipeline survives (Handelsregister number instead of company number). The verification step has to be rebuilt.

**Spain is the barely-discoverable case:** few IDs on Spanish pages, and VIES returns no name.

The difficulty there is discovery **and** verification, so I would rank Spain after Italy, the Netherlands and France, where numbers are visible and VIES names the owner. The order of markets should follow the cost of verification, not only market size.

---

## Repository

```
src/vat.py          checksum, extraction, name normalisation (+ test_vat.py)
src/companies.py    Companies House snapshot -> SQLite
src/peppol.py       source 1
src/spend_find.py   source 2: datasets with a VAT column
src/spend_get.py    source 2: files -> candidates
src/web.py          source 3: proven company websites
src/commoncrawl.py  source 4: Common Crawl slices
src/link.py         candidate -> company number
src/sample.py       samples A, B and the audit sample
src/hmrc.py         blind manual-verification sheet
src/evaluate.py     every number in this document
src/countries.py    beyond the UK
evidence/           results.txt, hmrc_checks.csv (every HMRC answer), Common Crawl samples, list of spend datasets, country table
```

AI tools helped me write code and text. The decisions are mine and I can explain each of them, including the abandoned ones:

- reporting group numbers as their own category;
- not trusting numbers claimed by unrelated companies, and then changing that rule when the data showed it removed good numbers;
- verifying by hand once I read HMRC's terms.
