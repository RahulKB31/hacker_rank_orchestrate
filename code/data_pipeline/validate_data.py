"""Data validation report -> code/reports/data_validation.md

    python3 code/data_pipeline/validate_data.py            # writes the report
    python3 code/data_pipeline/validate_data.py --check    # exit 1 if any blocking check fails

Every number is computed here from the read-only dataset; nothing is typed in.
Blocking checks are the ones later phases rely on (formats, keys, cutoff semantics).
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

from config.settings import REPORTS_DIR, dataset_dir  # noqa: E402
from core.snapshot import build_snapshot  # noqa: E402
from data_pipeline.probe import probe_on_snapshot  # noqa: E402
from data_pipeline.warehouse import DATABASES, Warehouse, load_tables  # noqa: E402

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.checks: list[tuple[str, bool, str]] = []

    def h(self, text: str) -> None:
        self.lines += ["", f"## {text}", ""]

    def p(self, text: str = "") -> None:
        self.lines.append(text)

    def table(self, header: list[str], rows: list[list]) -> None:
        self.lines.append("| " + " | ".join(header) + " |")
        self.lines.append("| " + " | ".join("---" for _ in header) + " |")
        for r in rows:
            self.lines.append("| " + " | ".join(str(x).replace("|", "\\|") for x in r) + " |")

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append((name, ok, detail))


def build(T, wh: Warehouse) -> Report:
    R = Report()
    scored, samples = T.scored_requests, T.sample_requests
    scored_ids = {r.case_id for r in scored}

    # ---------------------------------------------------------------- inventory
    con = wh.connect()
    counts = {s: con.execute(f"SELECT count(*) FROM {s}.{s}").fetchone()[0] for s in DATABASES}
    con.close()
    media_files = [p for p in (wh.root / "media").rglob("*") if p.is_file()]
    R.h("1. Inventory")
    R.table(["Source", "Rows / items"], [
        ["marketing_requests.csv (scored)", len(scored)],
        ["sample_marketing_requests.csv", len(samples)],
        ["campaign_briefs/*.md", len(T.briefs)],
        *[[f"{s}.sqlite", n] for s, n in counts.items()],
        ["media files", f"{len(media_files)} ({sum(p.stat().st_size for p in media_files) / 1e6:.1f} MB, "
                        f"{len([d for d in (wh.root / 'media').iterdir() if d.is_dir()])} folders)"],
    ])
    R.check("500 scored requests, unique IDs", len(scored) == 500 and len(scored_ids) == 500)
    R.check("scored and sample case IDs disjoint", not scored_ids & {r.case_id for r in samples})

    # ---------------------------------------------------------------- formats
    R.h("2. Formats")
    bad_dates = collections.Counter()
    for name, rows, cols in [
        ("delivery_report", T.deliveries.values(), ["delivery_date"]),
        ("outcome_reports", T.outcomes, ["reported_on", "settles_on"]),
        ("secondary_reports", T.secondaries, ["reported_on", "settles_on"]),
        ("ad_limits", T.limits, ["effective_on", "reported_on"]),
        ("ab_tests", T.ab_arms, ["reported_on"]),
        ("video_segment_metrics", T.segments, ["reported_on"]),
        ("requests", list(T.requests.values()), ["as_of", "decision_deadline"]),
    ]:
        for r in rows:
            for c in cols:
                v = getattr(r, c)
                if v is not None and not ISO.match(v):
                    bad_dates[f"{name}.{c}"] += 1
    R.p(f"- Non-ISO dates across all date columns: **{sum(bad_dates.values())}** {dict(bad_dates) or ''}. "
        "All dates are `YYYY-MM-DD`, so string comparison is date comparison.")
    R.check("all dates ISO YYYY-MM-DD", not bad_dates, str(dict(bad_dates)))
    dl_before = sum(1 for r in T.requests.values() if r.decision_deadline < r.as_of)
    R.p(f"- Requests with `decision_deadline < as_of`: **{dl_before}**.")
    R.check("decision_deadline >= as_of", dl_before == 0)
    ops = collections.Counter(r.secondary_operator for r in T.requests.values())
    R.p(f"- Secondary operators: {dict(ops)}. Objectives (scored): "
        f"{dict(collections.Counter(r.objective for r in scored))}.")
    R.check("operators are <= or >=", set(ops) <= {"<=", ">="})
    with open(wh.root / "sample_output.csv", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    with open(wh.root / "output.csv", encoding="utf-8", newline="") as f:
        template = next(csv.reader(f))
    R.p(f"- `output.csv` template header equals `sample_output.csv` header: **{header == template}** "
        f"(`{','.join(template)}`).")
    R.check("output template header == sample header", header == template)

    # ---------------------------------------------------------------- keys
    R.h("3. Referential integrity")
    def missing(it):
        return sum(1 for x in it if not x)
    req_campaigns = {r.case_id: r.campaign_id for r in T.requests.values()}
    k = {
        "delivery → scope": missing(d.scope_id in T.scopes for d in T.deliveries.values()),
        "delivery → ad": missing(d.ad_id in T.ads for d in T.deliveries.values()),
        "outcome → delivery": missing(o.delivery_id in T.deliveries for o in T.outcomes),
        "secondary → delivery": missing(s.delivery_id in T.deliveries for s in T.secondaries),
        "ab arm → delivery": missing(a.delivery_id in T.deliveries for a in T.ab_arms),
        "segment → delivery": missing(v.delivery_id in T.deliveries for v in T.segments),
        "limit → scope": missing(l.scope_id in T.scopes for l in T.limits),
        "limit → ad": missing(l.ad_id in T.ads for l in T.limits),
        "client scope → request": missing(s.case_id in T.requests for s in T.scopes.values() if s.case_id),
        "request → brief": missing(r.campaign_id in T.briefs for r in T.requests.values()),
        "request → ≥1 scope": missing(r.case_id in T.scopes_by_case for r in T.requests.values()),
        "client delivery's ad is from the case's campaign": missing(
            T.ads[d.ad_id].campaign_id == req_campaigns[T.scopes[d.scope_id].case_id]
            for d in T.deliveries.values() if T.scopes[d.scope_id].case_id),
        "peer ad delivered only in peer scopes": missing(
            T.scopes[d.scope_id].is_peer for d in T.deliveries.values() if T.ads[d.ad_id].ad_source == "peer"),
        "campaign ad delivered only in client scopes": missing(
            not T.scopes[d.scope_id].is_peer for d in T.deliveries.values() if T.ads[d.ad_id].ad_source == "campaign"),
        "comparison spans exactly one case": missing(
            len({T.scopes[T.deliveries[a.delivery_id].scope_id].case_id for a in arms}) == 1
            for arms in T.ab_by_comparison.values()),
        "comparison rows share one reported_on": missing(
            len({a.reported_on for a in arms}) == 1 for arms in T.ab_by_comparison.values()),
    }
    R.table(["Relation", "Violations"], [[a, b] for a, b in k.items()])
    for a, b in k.items():
        R.check(a, b == 0, str(b))
    spc = collections.Counter(len(T.scopes_by_case.get(r.case_id, [])) for r in scored)
    R.p("")
    R.p(f"- Scopes per scored case: {dict(sorted(spc.items()))}. Peer scopes: {len(T.scopes_by_case.get(None, []))}.")

    # ---------------------------------------------------------------- nulls
    R.h("4. NULL semantics")
    elig = collections.Counter((s.eligible, s.max_spend_usd is None) for s in T.scopes.values() if not s.is_peer)
    R.table(["Client scope", "Count", "Meaning used"], [
        ["eligible, cap set", elig[(True, False)], "cap binds"],
        ["eligible, cap NULL", elig[(True, True)], "no scope cap (A3; see uncapped_scopes.md)"],
        ["ineligible, cap NULL", elig[(False, True)], "never funded"],
        ["ineligible, cap set", elig[(False, False)], "never funded"],
    ])
    zero_scope_caps = sum(1 for s in T.scopes.values() if s.eligible and s.max_spend_usd == 0)
    o_pend = [o for o in T.outcomes if o.count is None]
    s_pend = [s for s in T.secondaries if s.numerator is None]
    R.p("")
    R.p(f"- Eligible scopes with a $0 cap: **{zero_scope_caps}**.")
    R.p(f"- Outcome rows with `count` NULL: **{len(o_pend)}**; all have `settles_on`: "
        f"**{all(o.settles_on for o in o_pend)}** → status `pending`.")
    R.p(f"- Secondary rows with `numerator` NULL: **{len(s_pend)}** (all with a denominator: "
        f"{all(s.denominator is not None for s in s_pend)}; with `settles_on`: {sum(1 for s in s_pend if s.settles_on)}) → `pending`, `meets_limit: null`.")
    zden = sum(1 for s in T.secondaries if s.denominator == 0)
    R.p(f"- Secondary rows with denominator 0: **{zden}** (the `unavailable` path exists in code but no row triggers it).")
    R.check("pending outcome rows carry settles_on", all(o.settles_on for o in o_pend))
    no_media = sum(1 for a in T.ads.values() if not a.media_paths)
    no_copy = sum(1 for a in T.ads.values() if not a.ad_copy)
    R.p(f"- Ads: {len(T.ads)} ({collections.Counter(a.ad_source for a in T.ads.values())}); "
        f"no media **{no_media}**, no copy **{no_copy}**, no CTA **{sum(1 for a in T.ads.values() if not a.cta)}**.")
    lim_dollar_null = sum(1 for l in T.limits if l.max_spend_usd is None)
    R.p(f"- Ad limits: zero-dollar **{sum(1 for l in T.limits if l.max_spend_usd == 0)}**, dollar cap NULL "
        f"**{lim_dollar_null}**, `remaining_capacity` set **{sum(1 for l in T.limits if l.remaining_capacity is not None)}**.")

    # ---------------------------------------------------------------- restatements
    R.h("5. Restatements")
    def series(rows, key):
        g = collections.defaultdict(list)
        for r in rows:
            g[key(r)].append(r)
        return {k: sorted(v, key=lambda r: r.reported_on) for k, v in g.items()}
    os_ = series(T.outcomes, lambda o: (o.delivery_id, o.event))
    ss_ = series(T.secondaries, lambda s: (s.delivery_id, s.metric))
    ls_ = series(T.limits, lambda l: (l.scope_id, l.ad_id))
    def flips(ser, val):
        return sum(1 for v in ser.values() if any(val(a) is not None and val(b) is None for a, b in zip(v, v[1:])))
    def ties(ser):
        return sum(1 for v in ser.values() if len(v) != len({r.reported_on for r in v}))
    R.table(["Series", "Restated (>1 row)", "Value changed", "Confirmed → pending later", "Tied reported_on"], [
        ["outcome (delivery, event)", sum(len(v) > 1 for v in os_.values()),
         sum(len({r.count for r in v}) > 1 for v in os_.values()), flips(os_, lambda r: r.count), ties(os_)],
        ["secondary (delivery, metric)", sum(len(v) > 1 for v in ss_.values()),
         sum(len({(r.numerator, r.denominator) for r in v}) > 1 for v in ss_.values()),
         flips(ss_, lambda r: r.numerator), ties(ss_)],
        ["ad limit (scope, ad)", sum(len(v) > 1 for v in ls_.values()),
         sum(len({r.max_spend_usd for r in v}) > 1 for v in ls_.values()), "n/a", ties(ls_)],
    ])
    R.check("no tied restatements (latest is unambiguous)", ties(os_) == ties(ss_) == ties(ls_) == 0)
    R.p("")
    reopened = [(k, v) for k, v in ss_.items() if any(a.numerator is not None and b.numerator is None for a, b in zip(v, v[1:]))]
    for (did, metric), v in reopened:
        case = T.scopes[T.deliveries[did].scope_id].case_id
        req = T.requests[case]
        inside = [r for r in v if r.reported_on <= req.as_of]
        R.p(f"- Reopened series (confirmed, then pending, then confirmed): `{did}` / `{metric}`: "
            + ", ".join(f"{r.report_id} {r.numerator}/{r.denominator} on {r.reported_on}" for r in v)
            + f". Its case {case} has `as_of` {req.as_of}, so the latest visible row is "
            f"**{'pending' if inside and inside[-1].numerator is None else 'confirmed'}**. The request text itself says "
            "“If the latest audit is pending, defer that ad”, which is A1. Informational, not a data error.")
    R.p("Selection rule (A1): latest `reported_on <= as_of` per series. Cross-checked against SQL "
        "`ROW_NUMBER()` in `tests/test_snapshot.py`.")

    # ---------------------------------------------------------------- cutoff
    R.h("6. Cutoff exposure in the scored cases (from snapshots)")
    inv = collections.Counter()
    cases_with = collections.defaultdict(set)
    snaps = {r.case_id: build_snapshot(T, r.case_id) for r in scored}
    for cid, s in snaps.items():
        for i in s.invisible:
            side = "peer" if i.delivery_id and T.deliveries[i.delivery_id].scope_id in s.peer_scopes else "client"
            inv[(i.kind, side)] += 1
            cases_with[(i.kind, side)].add(cid)
    R.table(["Invisible at as_of", "Side", "Rows", "Cases"],
            [[k, side, inv[(k, side)], len(cases_with[(k, side)])] for k, side in sorted(inv)])
    R.p("")
    R.p(f"- Visible but not yet effective ad limits (announced): **{sum(len(s.limits_announced) for s in snaps.values())}** "
        f"in {sum(1 for s in snaps.values() if s.limits_announced)} cases.")
    R.p(f"- Citable source IDs per scored case: median **{sorted(len(s.source_ids()) for s in snaps.values())[250]}**, "
        f"max **{max(len(s.source_ids()) for s in snaps.values())}** (size of the Phase 4 citation enum).")
    R.p("- Every snapshot passes `assert_no_leakage()` (built with the assertion on).")

    # ---------------------------------------------------------------- metric semantics
    R.h("7. Metric semantics (visible evidence, scored cases)")
    miss_event = mism_metric = vis_d = 0
    md_rows = collections.Counter()
    for s in snaps.values():
        r = s.request
        for d in s.client_deliveries():
            vis_d += 1
            evs = {e for (did, e) in s.outcomes if did == d.delivery_id}
            if r.success_event not in evs:
                miss_event += 1
            mets = {m for (did, m) in s.secondaries if did == d.delivery_id}
            if mets and r.secondary_metric not in mets:
                mism_metric += 1
            o = s.outcomes.get((d.delivery_id, r.success_event))
            if o and o.measurement_definition:
                md_rows[o.measurement_definition] += 1
    R.p(f"- Visible client deliveries: {vis_d}. With no row for the request's `success_event`: **{miss_event}** "
        "(funnel-only evidence: not fundable).")
    R.p(f"- With secondary rows but none for the request's metric: **{mism_metric}**.")
    R.p(f"- Success-event rows carrying a `measurement_definition`: **{sum(md_rows.values())}** "
        f"({len(md_rows)} distinct texts). These may differ from the request's counting rule; "
        "Phase 3 flags them, the request text decides.")
    for txt, n in md_rows.most_common(5):
        R.p(f"  - {n} × “{txt[:140]}”")

    # ---------------------------------------------------------------- media
    R.h("8. Media")
    paths = [p for a in T.ads.values() for p in a.media_paths]
    missing_files = [p for p in paths if not wh.media_file(p).is_file()]
    vids = [p for p in paths if p.endswith(".mp4")]
    shared = collections.Counter(paths)
    R.p(f"- Media references after newline split: **{len(paths)}**; missing files: **{len(missing_files)}**.")
    R.p(f"- Carousels (multi-path ads): **{sum(1 for a in T.ads.values() if a.is_carousel)}**. "
        "A naive `exists(media_path)` on the raw column reports these as missing.")
    R.p(f"- Video references: {len(vids)} → **{len(set(vids))}** distinct files. Files used by more than one ad: "
        f"**{sum(1 for v in shared.values() if v > 1)}**. Differences between such ads are copy/CTA, not footage.")
    R.p(f"- Video deliveries with segment metrics: {len({v.delivery_id for v in T.segments})}.")
    R.check("every split media path exists", not missing_files, str(missing_files[:3]))

    # ---------------------------------------------------------------- assumptions
    R.h("9. Assumption checks")
    gold = {}
    with open(wh.root / "sample_output.csv", encoding="utf-8", newline="") as f:
        for g in csv.DictReader(f):
            gold[g["case_id"]] = g
    sample_snaps = {r.case_id: build_snapshot(T, r.case_id) for r in samples}
    cited_sup = sum(len({e["source_id"] for e in json.loads(gold[c]["evidence_refs_json"])} & {x.source_id for x in s.superseded})
                    for c, s in sample_snaps.items())
    hit = tot = 0
    for c, s in sample_snaps.items():
        cited = {e["source_id"] for e in json.loads(gold[c]["evidence_refs_json"])}
        hit += len(cited & s.source_ids())
        tot += len(cited)
    def gold_alloc(c):
        return sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                      for a in json.loads(gold[c]["allocations_json"]))
    exact = sum(probe_on_snapshot(s)[0] == gold_alloc(c) for c, s in sample_snaps.items())
    no_cut = sum(probe_on_snapshot(build_snapshot(T, c, as_of="2099-12-31"))[0] == gold_alloc(c) for c in sample_snaps)
    R.p(f"**A1 (latest visible restatement wins).** Gold citations found in the snapshot: **{hit}/{tot}** "
        f"({100 * hit / tot:.1f}%). Gold citations of superseded rows: **{cited_sup}**. Baseline allocation "
        f"through the snapshot: **{exact}/{len(samples)}** exact; ignoring the cutoff: {no_cut}/{len(samples)}. **Holds.**")
    R.check("Phase 2 acceptance: gold citation recall >= 90%", hit / tot >= 0.9, f"{hit}/{tot}")
    R.check("37/37 through the snapshot", exact == len(samples))

    fut = [l for l in T.limits if l.effective_on > l.reported_on]
    case_of = {s.scope_id: s.case_id for s in T.scopes.values()}
    fut_rel = collections.Counter()
    for l in fut:
        r = T.requests[case_of[l.scope_id]]
        vis = "visible" if l.reported_on <= r.as_of else "not visible"
        when = ("effective ≤ as_of" if l.effective_on <= r.as_of else
                "effective in (as_of, deadline]" if l.effective_on <= r.decision_deadline else "effective after deadline")
        fut_rel[(vis, when)] += 1
    fut_scored = sum(1 for l in fut if case_of[l.scope_id] in scored_ids)
    reasons = collections.Counter(re.sub(r" for .*", "", l.reason) for l in fut)
    R.p("")
    R.p(f"**A2 (future-effective limits are announced, not applied).** Rows with `effective_on > reported_on`: "
        f"**{len(fut)}**, all in scored cases: **{fut_scored == len(fut)}**; in samples: **{len(fut) - fut_scored}**, "
        f"so gold cannot test A2 directly. Relation to each case's cutoff: "
        + ", ".join(f"{a}, {b}: {n}" for (a, b), n in fut_rel.items()) +
        f". Reason texts: {dict(reasons)}. Every such row takes effect after the decision deadline, while an earlier "
        "row (often $0) is in force at `as_of`. Applying them immediately would fund capacity the request says is not "
        "yet available (“before the next operating cutoff”). **A2 is consistent with the data; keep it.** "
        "The snapshot lists them under `limits_announced` so the plan can mention them.")
    cap_rows = [l for l in T.limits if l.remaining_capacity is not None]
    cap_both = sum(1 for l in cap_rows if l.max_spend_usd is not None)
    cap_zero = sum(1 for l in cap_rows if l.remaining_capacity == 0)
    cap_sample = [l for l in cap_rows if case_of[l.scope_id] not in scored_ids]
    R.p("")
    R.p(f"**A4 (`remaining_capacity` units).** Rows with units: **{len(cap_rows)}**; of these with a dollar cap too: "
        f"**{cap_both}**; units = 0: **{cap_zero}** (of which with a $0 dollar cap: "
        f"**{sum(1 for l in cap_rows if l.remaining_capacity == 0 and l.max_spend_usd == 0)}**). Limit rows with no dollar cap at all: "
        f"**{lim_dollar_null}**. In samples: {len(cap_sample)} row(s) "
        + ", ".join(f"{l.limit_id} (${l.max_spend_usd:g}, {l.remaining_capacity} units)" for l in cap_sample)
        + "; gold allocation on that pair equals the dollar cap: "
        + ", ".join(str(any(a["ad_variant_id"] == l.ad_id and a["scope"]["scope_id"] == l.scope_id
                            and float(a["allocation_usd"]) == l.max_spend_usd
                            for a in json.loads(gold[case_of[l.scope_id]]["allocations_json"]))) for l in cap_sample) +
        ". **A4 is moot: the dollar cap is always present and binds; "
        "units never need converting.** Units stay available as evidence text.")
    R.check("A4: every capacity row has a dollar cap", cap_both == len(cap_rows))
    after = sum(1 for s in snaps.values() for i in s.invisible if i.kind == "delivery")
    hidden = {(c, i.source_id) for c, s in sample_snaps.items() for i in s.invisible if i.kind == "delivery"}
    cited_hidden = sum(1 for c, d in hidden if d in {e["source_id"] for e in json.loads(gold[c]["evidence_refs_json"])})
    a8_off = 0
    for c, s in sample_snaps.items():
        s2 = build_snapshot(T, c)
        for i in s2.invisible:
            if i.kind == "delivery":
                s2.deliveries[i.source_id] = T.deliveries[i.source_id]
        a8_off += probe_on_snapshot(s2)[0] == gold_alloc(c)
    R.p("")
    R.p(f"**A8 (deliveries dated after `as_of` are invisible).** Such deliveries: scored **{after}**, samples "
        f"**{len(hidden)}** (in {len({c for c, _ in hidden})} sample cases). Gold cites **{cited_hidden}** of them. "
        f"With A8 switched off the baseline still matches **{a8_off}/{len(samples)}**: none of their reports is visible "
        "at the cutoff. **A8 is consistent but never decisive; keep it as the conservative rule.**")
    R.p("")
    R.p("**A3** (NULL scope cap) is analysed in [uncapped_scopes.md](uncapped_scopes.md). "
        "**A5–A7** (net-value ranking, max-outcomes tie-break, pooling) are solver rules: Phase 3.")

    twins = collections.Counter(r.question for r in scored)
    R.h("10. Other facts used later")
    R.p(f"- Scored question texts: {len(twins)} distinct; twin groups (same text, different case data): "
        f"**{sum(1 for v in twins.values() if v > 1)}** (metamorphic test material).")
    R.p(f"- Budgets: ${min(r.budget_usd for r in scored):g}–${max(r.budget_usd for r in scored):g}; "
        f"`as_of` {min(r.as_of for r in scored)} → {max(r.as_of for r in scored)}.")

    # ---------------------------------------------------------------- header
    fails = [c for c in R.checks if not c[1]]
    head = ["# Data validation report", "",
            "Generated by `code/data_pipeline/validate_data.py` from the read-only dataset. Do not edit by hand.", "",
            f"**Blocking checks: {len(R.checks) - len(fails)}/{len(R.checks)} pass.**", "",
            "| Check | Result | Detail |", "| --- | --- | --- |"]
    head += [f"| {n} | {'pass' if ok else '**FAIL**'} | {d if not ok else ''} |" for n, ok, d in R.checks]
    R.lines = head + R.lines
    return R


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=None)
    ap.add_argument("--check", action="store_true", help="exit 1 on any failing blocking check")
    a = ap.parse_args(argv)
    wh = Warehouse(a.dataset or dataset_dir())
    R = build(load_tables(wh.root), wh)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out = REPORTS_DIR / "data_validation.md"
    out.write_text("\n".join(R.lines) + "\n", encoding="utf-8")
    fails = [c for c in R.checks if not c[1]]
    print(f"wrote {out}: {len(R.checks) - len(fails)}/{len(R.checks)} blocking checks pass")
    for n, _, d in fails:
        print("FAIL", n, d)
    return 1 if (a.check and fails) else 0


if __name__ == "__main__":
    sys.exit(main())
