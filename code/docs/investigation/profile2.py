import sqlite3, csv, collections, sys, os
D = sys.argv[1]
def q(db, sql, *a):
    con = sqlite3.connect(f"file:{os.path.join(D, db)}?mode=ro", uri=True)
    cur = con.execute(sql, a); cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]

reqs = list(csv.DictReader(open(os.path.join(D, "marketing_requests.csv"), encoding="utf-8")))
samp = list(csv.DictReader(open(os.path.join(D, "sample_marketing_requests.csv"), encoding="utf-8")))
scopes = q("case_scopes.sqlite", "select * from case_scopes")
by_case = collections.defaultdict(list)
for s in scopes: by_case[s["case_id"]].append(s)
print("scopes with null case (peer):", len(by_case[None]))
print("scored cases w/ scopes:", sum(1 for r in reqs if by_case[r["case_id"]]), "/", len(reqs))
print("sample cases w/ scopes:", sum(1 for r in samp if by_case[r["case_id"]]), "/", len(samp))
print("scopes/case dist:", collections.Counter(len(by_case[r["case_id"]]) for r in reqs))
print("eligible dist:", collections.Counter((s["eligible"], s["max_spend_usd"] is None) for s in scopes if s["case_id"]))
ids = sorted(int(r["case_id"].split("_")[1]) for r in reqs); print("scored case id range", ids[0], ids[-1])
print("countries", collections.Counter(s["country"] for s in scopes).most_common(12))
print("channels", collections.Counter(s["channel"] for s in scopes))
print("platforms", collections.Counter(s["platform"] for s in scopes))

dl = q("delivery_report.sqlite", "select * from delivery_report")
sc = {s["scope_id"]: s for s in scopes}
print("deliveries w/o scope:", sum(1 for d in dl if d["scope_id"] not in sc))
print("deliveries per scope dist:", collections.Counter(collections.Counter(d["scope_id"] for d in dl).values()))
print("zero-spend deliveries", sum(1 for d in dl if d["spend_usd"] == 0), "zero-click", sum(1 for d in dl if d["clicks"] == 0))
ads = {a["ad_id"]: a for a in q("ads.sqlite", "select * from ads")}
print("ad source", collections.Counter(a["ad_source"] for a in ads.values()), "no media", sum(1 for a in ads.values() if not a["media_path"]), "no copy", sum(1 for a in ads.values() if not a["ad_copy"]))
missing = [a["media_path"] for a in ads.values() if a["media_path"] and not os.path.exists(os.path.join(D, a["media_path"]))]
print("missing media files", len(missing), missing[:5])
print("media ext", collections.Counter(os.path.splitext(a["media_path"])[1] for a in ads.values()))
print("deliveries with ad from other campaign than scope's case:")
reqc = {r["case_id"]: r["campaign_id"] for r in reqs + samp}
bad = 0
for d in dl:
    s = sc.get(d["scope_id"]);
    if s and s["case_id"] and ads[d["ad_id"]]["campaign_id"] != reqc.get(s["case_id"]): bad += 1
print("  ", bad)

orr = q("outcome_reports.sqlite", "select * from outcome_reports")
print("outcome stages", collections.Counter(o["stage"] for o in orr))
print("events (top)", collections.Counter(o["event"] for o in orr).most_common(15))
print("pending outcome (count null)", sum(1 for o in orr if o["count"] is None), "with settles_on", sum(1 for o in orr if o["settles_on"]))
print("measurement_definition non-null", sum(1 for o in orr if o["measurement_definition"]))
for o in [o for o in orr if o["measurement_definition"]][:6]: print("   MD:", o["event"], "|", o["measurement_definition"][:250])
multi = collections.Counter((o["delivery_id"], o["event"]) for o in orr)
print("restated (multiple reports same delivery/event):", sum(1 for v in multi.values() if v > 1))
sr = q("secondary_reports.sqlite", "select * from secondary_reports")
print("secondary pending", sum(1 for s in sr if s["numerator"] is None), "denominator0", sum(1 for s in sr if s["denominator"] == 0), "num null denom notnull", sum(1 for s in sr if s["numerator"] is None and s["denominator"] is not None))
m2 = collections.Counter((s["delivery_id"], s["metric"]) for s in sr); print("secondary restated", sum(1 for v in m2.values() if v > 1))
print("secondary metrics distinct", len(set(s["metric"] for s in sr)))
lim = q("ad_limits.sqlite", "select * from ad_limits")
print("ad_limits: zero cap", sum(1 for l in lim if l["max_spend_usd"] == 0), "cap null", sum(1 for l in lim if l["max_spend_usd"] is None), "capacity notnull", sum(1 for l in lim if l["remaining_capacity"] is not None))
lm = collections.Counter((l["scope_id"], l["ad_id"]) for l in lim); print("ad limit superseded pairs", sum(1 for v in lm.values() if v > 1))
print("limit reasons sample:"); [print("   ", l["reason"][:160]) for l in lim[5:15]]
ab = q("ab_tests.sqlite", "select * from ab_tests")
print("ab comparisons", len(set(a["comparison_id"] for a in ab)), "arms per comp", collections.Counter(collections.Counter(a["comparison_id"] for a in ab).values()))
vs = q("video_segment_metrics.sqlite", "select * from video_segment_metrics")
print("video segment deliveries", len(set(v["delivery_id"] for v in vs)))
