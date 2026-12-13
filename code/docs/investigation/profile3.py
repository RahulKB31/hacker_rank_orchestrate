import sqlite3, csv, collections, sys, os
D = sys.argv[1]
def q(db, sql, *a):
    con = sqlite3.connect(f"file:{os.path.join(D, db)}?mode=ro", uri=True)
    cur = con.execute(sql, a); cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]
reqs = list(csv.DictReader(open(os.path.join(D, "marketing_requests.csv"), encoding="utf-8")))
scopes = q("case_scopes.sqlite", "select * from case_scopes")
dl = q("delivery_report.sqlite", "select * from delivery_report")
orr = q("outcome_reports.sqlite", "select * from outcome_reports")
sr = q("secondary_reports.sqlite", "select * from secondary_reports")
lim = q("ad_limits.sqlite", "select * from ad_limits")
ab = q("ab_tests.sqlite", "select * from ab_tests")
by_case = collections.defaultdict(list); [by_case[s["case_id"]].append(s) for s in scopes]
dl_by_scope = collections.defaultdict(list); [dl_by_scope[d["scope_id"]].append(d) for d in dl]
or_by_d = collections.defaultdict(list); [or_by_d[o["delivery_id"]].append(o) for o in orr]
sr_by_d = collections.defaultdict(list); [sr_by_d[s["delivery_id"]].append(s) for s in sr]
stats = collections.Counter()
for r in reqs:
    a = r["as_of"]
    for s in by_case[r["case_id"]]:
        for d in dl_by_scope[s["scope_id"]]:
            stats["deliveries"] += 1
            if d["delivery_date"] > a: stats["delivery_after_asof"] += 1
            evs = {o["event"] for o in or_by_d[d["delivery_id"]]}
            if r["success_event"] not in evs: stats["delivery_missing_success_event"] += 1
            for o in or_by_d[d["delivery_id"]]:
                if o["reported_on"] > a: stats["outcome_after_asof"] += 1
            for x in sr_by_d[d["delivery_id"]]:
                if x["reported_on"] > a: stats["secondary_after_asof"] += 1
                if x["metric"] != r["secondary_metric"]: stats["secondary_metric_mismatch"] += 1
print(stats)
# duplicate question pairs
qq = collections.defaultdict(list); [qq[r["question"]].append(r) for r in reqs]
pairs = [v for v in qq.values() if len(v) > 1]
print("dup question groups", len(pairs))
for v in pairs[:3]:
    for r in v: print("  ", r["case_id"], r["campaign_id"], r["as_of"], r["budget_usd"], r["secondary_limit_pct"], [s["scope_id"] for s in by_case[r["case_id"]]])
# question templates per campaign
print()
for r in reqs[:12]:
    print(r["case_id"], r["campaign_id"], r["objective"], r["as_of"], r["budget_usd"], r["secondary_metric"], r["secondary_operator"], r["secondary_limit_pct"], "| ov", r["outcome_value_usd"], "ic", r["incentive_cost_usd"])
    print("    ", r["question"])
# limits per scored case
lim_by_scope = collections.defaultdict(list); [lim_by_scope[l["scope_id"]].append(l) for l in lim]
print("cases w/ ad limits", sum(1 for r in reqs if any(lim_by_scope[s["scope_id"]] for s in by_case[r["case_id"]])))
print("limits effective after as_of in scored cases", sum(1 for r in reqs for s in by_case[r["case_id"]] for l in lim_by_scope[s["scope_id"]] if l["reported_on"] > r["as_of"]))
abd = collections.defaultdict(list); [abd[x["delivery_id"]].append(x) for x in ab]
print("cases touching ab tests", sum(1 for r in reqs if any(abd[d["delivery_id"]] for s in by_case[r["case_id"]] for d in dl_by_scope[s["scope_id"]])))
kw = collections.Counter()
for r in reqs:
    ql = r["question"].lower()
    for k in ["test", "a/b", "timestamp", "opening", "brief", "peer", "copy", "image", "video", "per arm", "fee", "deadline", "pending", "ineligible", "cap", "return", "net", "contribution", "per $100", "percentage-point", "one more", "if one"]:
        if k in ql: kw[k] += 1
print(kw)
