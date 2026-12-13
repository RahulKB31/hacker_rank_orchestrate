"""Throwaway feasibility probe: does a cutoff-aware greedy allocator reproduce the worked samples?"""
import sqlite3, csv, collections, sys, os, json
D = sys.argv[1]
def q(db, sql):
    con = sqlite3.connect(f"file:{os.path.join(D, db)}?mode=ro", uri=True)
    cur = con.execute(sql); cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]
reqs = list(csv.DictReader(open(os.path.join(D, "sample_marketing_requests.csv"), encoding="utf-8")))
gold = {r["case_id"]: r for r in csv.DictReader(open(os.path.join(D, "sample_output.csv"), encoding="utf-8"))}
scopes = q("case_scopes.sqlite", "select * from case_scopes")
dl = q("delivery_report.sqlite", "select * from delivery_report")
orr = q("outcome_reports.sqlite", "select * from outcome_reports")
sr = q("secondary_reports.sqlite", "select * from secondary_reports")
lim = q("ad_limits.sqlite", "select * from ad_limits")
by_case = collections.defaultdict(list); [by_case[s["case_id"]].append(s) for s in scopes]
dls = collections.defaultdict(list); [dls[d["scope_id"]].append(d) for d in dl]
def latest(rows, asof):
    rows = [r for r in rows if r["reported_on"] <= asof]
    return max(rows, key=lambda r: r["reported_on"]) if rows else None
def run(r):
    asof, budget = r["as_of"], float(r["budget_usd"] or 0)
    op, L = r["secondary_operator"], float(r["secondary_limit_pct"])
    cands = []
    for s in by_case[r["case_id"]]:
        if not s["eligible"]: continue
        per_ad = collections.defaultdict(lambda: {"spend": 0, "out": 0, "num": 0, "den": 0, "pending": False})
        for d in dls[s["scope_id"]]:
            if d["delivery_date"] > asof: continue
            o = latest([x for x in orr if x["delivery_id"] == d["delivery_id"] and x["event"] == r["success_event"]], asof)
            m = latest([x for x in sr if x["delivery_id"] == d["delivery_id"] and x["metric"] == r["secondary_metric"]], asof)
            a = per_ad[d["ad_id"]]; a["spend"] += d["spend_usd"]
            if o is None or o["count"] is None or m is None or m["numerator"] is None: a["pending"] = True; continue
            a["out"] += o["count"]; a["num"] += m["numerator"]; a["den"] += m["denominator"]
        for ad, a in per_ad.items():
            if a["pending"] or a["out"] == 0 or a["den"] == 0: continue
            rate = 100 * a["num"] / a["den"]
            if not (rate <= L if op == "<=" else rate >= L): continue
            lrow = latest([l for l in lim if l["scope_id"] == s["scope_id"] and l["ad_id"] == ad and l["effective_on"] <= asof], asof)
            adcap = lrow["max_spend_usd"] if lrow and lrow["max_spend_usd"] is not None else float("inf")
            cpo = a["spend"] / a["out"]
            key = {"cost_per_outcome": cpo, "max_confirmed_outcomes": -a["out"],
                   "net_value": -((a["out"] * (float(r["outcome_value_usd"] or 0) - float(r["incentive_cost_usd"] or 0)) - a["spend"]) / a["spend"])}[r["objective"]]
            cands.append((key, ad, s["scope_id"], adcap))
    cands.sort()
    scope_left = {s["scope_id"]: (s["max_spend_usd"] if s["max_spend_usd"] is not None else float("inf")) for s in by_case[r["case_id"]]}
    left, alloc = budget, []
    for key, ad, sid, adcap in cands:
        amt = min(adcap, scope_left[sid], left)
        if amt <= 0: continue
        alloc.append((ad, sid, round(amt, 2))); scope_left[sid] -= amt; left -= amt
    return sorted(alloc), round(left, 2)
ok = 0
for r in reqs:
    g = gold[r["case_id"]]
    ga = sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"])) for a in json.loads(g["allocations_json"]))
    pa, left = run(r)
    match = [(a, s, float(x)) for a, s, x in pa] == ga
    ok += match
    if not match: print(r["case_id"], "GOLD", ga, g["unallocated_budget_usd"], "\n        PRED", pa, left)
print(f"exact allocation match {ok}/{len(reqs)}")
