"""Evidence checks for the architecture self-review."""
import csv, collections, re, sys, os, json, importlib.util, sqlite3
D = sys.argv[1]
reqs = list(csv.DictReader(open(os.path.join(D, "marketing_requests.csv"), encoding="utf-8")))
samp = list(csv.DictReader(open(os.path.join(D, "sample_marketing_requests.csv"), encoding="utf-8")))

# 1. request-specific rule types in scored questions vs samples
pats = {
    "min_outcomes": r"at least \d+ (confirmed|qualifying|settled)",
    "per_ad_terms": r"\$\d+(\.\d+)? (per qualifying unit )?for ad_\d+",
    "named_delivery": r"delivery_\d+",
    "named_ad": r"\bad_\d+",
    "test_price": r"per arm|each arm|\bfee\b",
    "result_by_date": r"by (january|february|march|april|may|june|july|august|september|october|november|december) \d+|\d{4}-\d{2}-\d{2}",
    "what_if": r"\bif one\b|one more|one additional|another dollar|second (return|substitution)",
    "peer": r"\bpeer\b|competitor|meesho|similar compan",
    "creative_ask": r"timestamp|opening|copy|image|video|headline|caption|still|frame",
    "new_creative": r"new creative|brief (for|they could)|make a new",
}
def counts(rows):
    c = collections.Counter()
    for r in rows:
        ql = r["question"].lower()
        for k, p in pats.items():
            if re.search(p, ql): c[k] += 1
    return c
cs, cq = counts(samp), counts(reqs)
print("rule type            samples(37)  scored(500)")
for k in pats: print(f"  {k:18} {cs[k]:>6}      {cq[k]:>6}")

# 2. template coverage: crude signature = first 6 words
sig = lambda q: " ".join(q.lower().split()[:6])
ss = {sig(r["question"]) for r in samp}
sc = collections.Counter(sig(r["question"]) for r in reqs)
print("\nscored opening-signatures:", len(sc), "| covered by a sample opening:", sum(v for k, v in sc.items() if k in ss), "requests")
print("top scored signatures:"); [print("  ", v, k) for k, v in sc.most_common(12)]

# 3. run probe on scored set
PROBE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe_alloc.py")
src = open(PROBE).read().split("ok = 0")[0]
g = {"__name__": "x"}; sys.argv = ["x", D]; exec(src, g)
res = collections.Counter(); fr = 0
for r in reqs:
    alloc, left = g["run"](r)
    res["zero_alloc" if not alloc else "some_alloc"] += 1
    if any(abs(a[2] - round(a[2])) > 1e-9 for a in alloc): fr += 1
    if float(r["budget_usd"]) > 0 and left == float(r["budget_usd"]): res["all_held"] += 1
print("\nprobe on scored:", dict(res), "fractional-amount cases:", fr)
# null-cap eligible scopes reachable
con = sqlite3.connect(f"file:{os.path.join(D,'case_scopes.sqlite')}?mode=ro", uri=True)
ids = {r["case_id"] for r in reqs}
nc = [x for x in con.execute("select case_id from case_scopes where eligible=1 and max_spend_usd is null") if x[0] in ids]
print("scored cases with an eligible uncapped scope:", len({x[0] for x in nc}))
# 4. video length variants (timestamp risk)
ads = sqlite3.connect(f"file:{os.path.join(D,'ads.sqlite')}?mode=ro", uri=True)
vids = [p for (p,) in ads.execute("select media_path from ads where media_path like '%.mp4'")]
print("video ads:", len(vids), "| distinct video files:", len(set(vids)))
