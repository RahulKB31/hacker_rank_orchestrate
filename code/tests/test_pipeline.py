"""Phase 4a deterministic path: rows, CSV writer, renderer, and validator gates with teeth."""
import copy
import csv
import io
import json

import pytest

from agent.assemble import CreativeRec, Draft, ProposedTest, PricedTest, assemble_row, build_context
from agent.fallback import template_draft
from agent.renderer import RenderError, check_llm_text, numbers_in
from core.validator import validate
from optimisation.solver import solve
from runner.pipeline import deterministic
from serialization import csv_writer

pytestmark = pytest.mark.fast


@pytest.fixture(scope="module")
def results(all_snapshots):
    return {cid: deterministic(s) for cid, s in all_snapshots.items()}


def test_every_case_passes_every_gate(results):
    bad = {c: r.gates.failures for c, r in results.items() if not r.gates.ok}
    assert bad == {}, list(bad.items())[:3]
    assert len(results) == 537


def test_rows_reproduce_gold_allocations(results, gold):
    for cid, g in gold.items():
        row = results[cid].row
        want = sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                      for a in json.loads(g["allocations_json"]))
        got = sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                     for a in row["allocations_json"])
        assert got == want, cid
        assert abs(float(row["unallocated_budget_usd"]) - float(g["unallocated_budget_usd"])) < 1e-9


def test_csv_writer_header_lf_and_round_trip(results, tmp_path):
    rows = [results[c].row for c in sorted(results)[:20]]
    out = csv_writer.write(rows, tmp_path / "o.csv")
    raw = out.read_bytes()
    assert b"\r\n" not in raw and raw.endswith(b"\n")
    with open(csv_writer.dataset_dir() / "output.csv", encoding="utf-8", newline="") as f:
        assert raw.decode().splitlines()[0] == f.readline().rstrip("\r\n")
    back = list(csv.DictReader(io.StringIO(raw.decode())))
    assert [r["case_id"] for r in back] == [r["case_id"] for r in rows]
    for r, b in zip(rows, back):
        for col in csv_writer.JSON_COLUMNS:
            assert json.loads(b[col]) == r[col]
            assert ", " not in b[col][:2] and '": ' not in b[col]  # compact separators


def test_renderer_refuses_unknown_and_pending_placeholders(all_snapshots):
    snap = next(s for s in all_snapshots.values()
                if any(f.secondary.status == "pending" for f in solve(s).facts if f.side == "client"))
    plan = solve(snap)
    ctx = build_context(snap, plan)
    with pytest.raises(RenderError):
        ctx.registry.render("[[no.such.key]]")
    pend = next(f for f in plan.facts if f.side == "client" and f.secondary.status == "pending")
    with pytest.raises(RenderError):
        ctx.registry.render(f"[[{pend.ad_id}@{pend.scope_id}.rate]]")
    assert ctx.registry.render("[[budget]]").startswith("$")


def test_llm_text_may_not_type_numbers():
    assert check_llm_text("Fund ad_12 in scope_40 with [[ad_12@scope_40.alloc]].") == []
    assert check_llm_text("Fund ad_12 with $55.") != []
    assert check_llm_text("The rate was 12%.") != []
    assert numbers_in("ad_12 spent $1,234.50 at 7.14%") == {"1234.5", "7.14"}


# ---- gates with teeth: each mutation must trip its gate -------------------------------

def _case_with(all_snapshots, pred):
    for s in all_snapshots.values():
        plan = solve(s)
        if pred(s, plan):
            return s, plan
    pytest.fail("no case for this mutation")


def _gates(row, snap, plan, ctx=None, draft=None):
    return validate(row, snap, plan, ctx, draft).gates_failed()


@pytest.fixture(scope="module")
def funded_case(all_snapshots):
    return _case_with(all_snapshots, lambda s, p: len(p.allocations) >= 1 and p.unallocated_usd > 10)


def _base(snap, plan):
    ctx = build_context(snap, plan)
    draft = template_draft(ctx)
    return ctx, draft, assemble_row(ctx, draft)


def test_gate_allocation_and_budget(funded_case):
    snap, plan = funded_case
    ctx, draft, row = _base(snap, plan)
    assert _gates(row, snap, plan, ctx, draft) == []
    r = copy.deepcopy(row)
    r["allocations_json"][0]["allocation_usd"] += 1
    assert "allocation" in _gates(r, snap, plan, ctx, draft)
    r = copy.deepcopy(row)
    r["unallocated_budget_usd"] += 5
    assert "allocation" in _gates(r, snap, plan, ctx, draft)


def test_gate_caps_eligibility_guardrail(all_snapshots):
    snap, plan = _case_with(all_snapshots, lambda s, p: p.allocations and any(
        not sc.eligible for sc in s.scopes.values()) and any(
        f.side == "client" and f.secondary.meets_limit is False for f in p.facts))
    ctx, draft, row = _base(snap, plan)
    inel = next(sid for sid, sc in snap.scopes.items() if not sc.eligible)
    failing = next(f for f in plan.facts if f.side == "client" and f.secondary.meets_limit is False)
    for (ad, sid), gate in (((row["allocations_json"][0]["ad_variant_id"], inel), "eligibility"),
                            ((failing.ad_id, failing.scope_id), "guardrail")):
        r = copy.deepcopy(row)
        r["allocations_json"][0]["ad_variant_id"], r["allocations_json"][0]["scope"]["scope_id"] = ad, sid
        assert gate in _gates(r, snap, plan, ctx, draft)


def test_gate_scope_cap(all_snapshots):
    snap, plan = _case_with(all_snapshots, lambda s, p: any(
        a["allocation_usd"] == s.scopes[a["scope"]["scope_id"]].max_spend_usd for a in p.allocations))
    ctx, draft, row = _base(snap, plan)
    a = next(a for a in plan.allocations if a["allocation_usd"] == snap.scopes[a["scope"]["scope_id"]].max_spend_usd)
    r = copy.deepcopy(row)
    tgt = next(x for x in r["allocations_json"] if x == a)
    tgt["allocation_usd"] += 1
    r["unallocated_budget_usd"] -= 1
    assert "caps" in _gates(r, snap, plan, ctx, draft)


def test_gate_metrics_and_pending_values(funded_case):
    snap, plan = funded_case
    ctx, draft, row = _base(snap, plan)
    r = copy.deepcopy(row)
    r["decision_metrics_json"][0]["primary"]["value"] = 0.01
    assert "metrics" in _gates(r, snap, plan, ctx, draft)
    r = copy.deepcopy(row)
    r["decision_metrics_json"][0]["secondary"]["status"] = "pending"
    assert "schema" in _gates(r, snap, plan, ctx, draft)


def test_gate_citations(all_snapshots):
    snap, plan = _case_with(all_snapshots, lambda s, p: any(x.kind == "outcome_report" for x in s.invisible))
    ctx, draft, row = _base(snap, plan)
    late = next(x.source_id for x in snap.invisible if x.kind == "outcome_report")
    r = copy.deepcopy(row)
    r["evidence_refs_json"].append({"source_id": late, "detail": "after the cutoff"})
    assert "citations" in _gates(r, snap, plan, ctx, draft)
    r = copy.deepcopy(row)
    r["evidence_refs_json"].append({"source_id": "outcome-report_999999", "detail": "invented"})
    assert "citations" in _gates(r, snap, plan, ctx, draft)


def test_gate_missing_or_misreported_comparison(all_snapshots):
    snap, plan = _case_with(all_snapshots, lambda s, p: bool(s.comparisons()))
    ctx, draft, row = _base(snap, plan)
    r = copy.deepcopy(row)
    r["comparisons_json"] = [c for c in r["comparisons_json"] if c["status"] != "analyzed"]
    assert "citations" in _gates(r, snap, plan, ctx, draft)
    r = copy.deepcopy(row)
    r["comparisons_json"][0]["arms"] = ["arm_99", "arm_98"]
    assert "citations" in _gates(r, snap, plan, ctx, draft)
    r = copy.deepcopy(row)
    r["comparisons_json"][0]["isolates_one_element"] = not r["comparisons_json"][0]["isolates_one_element"]
    assert "credit" in _gates(r, snap, plan, ctx, draft)


def test_gate_numbers(funded_case):
    snap, plan = funded_case
    ctx, draft, row = _base(snap, plan)
    r = copy.deepcopy(row)
    r["rationale"] += " This will add 37 more orders."
    assert "numbers" in _gates(r, snap, plan, ctx, draft)
    r = copy.deepcopy(row)
    r["rationale"] += " Budget is " + ctx.registry.render("[[budget]]") + "."
    assert "numbers" not in _gates(r, snap, plan, ctx, draft)


def test_gate_credit_needs_isolated_comparison(all_snapshots):
    def nonisolated(s, p):
        from core.comparisons import analyze
        return any(not analyze(s, c).element_credit_allowed for c in s.comparisons())
    snap, plan = _case_with(all_snapshots, nonisolated)
    from core.comparisons import analyze
    cid = next(c for c in snap.comparisons() if not analyze(snap, c).element_credit_allowed)
    ctx = build_context(snap, plan)
    draft = template_draft(ctx)
    draft.creative.append(CreativeRec(ad_variant_id=None, element="opening", proposed_change="Keep the opening.",
                                      basis_comparison=cid))
    row = assemble_row(ctx, draft)
    assert "credit" in _gates(row, snap, plan, ctx, draft)


def test_gate_proposed_test_prices_come_from_code(funded_case):
    snap, plan = funded_case
    ctx = build_context(snap, plan, PricedTest(price_per_arm=25))
    draft = template_draft(ctx)
    draft.proposed_tests.append(ProposedTest(arms=["current", "edit"], varied=["opening"], held_fixed=["audience"],
                                             decision_rule="Switch if [[objective]] improves and [[secondary]] "
                                                           "stays within [[limit]]."))
    row = assemble_row(ctx, draft)
    assert _gates(row, snap, plan, ctx, draft) == []
    prop = next(c for c in row["comparisons_json"] if c["status"] == "proposed")
    assert prop["estimated_cost_usd"] == 50 and prop["comparison_id"] is None
    r = copy.deepcopy(row)
    next(c for c in r["comparisons_json"] if c["status"] == "proposed")["estimated_cost_usd"] = 40
    assert "tests" in _gates(r, snap, plan, ctx, draft)
    r = copy.deepcopy(row)
    next(c for c in r["comparisons_json"] if c["status"] == "proposed")["decision_rule"] = ""
    assert "tests" in _gates(r, snap, plan, ctx, draft)


def test_draft_with_typed_number_is_caught_before_rendering():
    from agent.assemble import draft_text_problems
    assert draft_text_problems(Draft(rationale="Spend $40 on ad_12.")) != []
    assert draft_text_problems(Draft(rationale="Spend [[ad_12@scope_1.alloc]] on ad_12.")) == []


def test_api_plans_a_case_and_rejects_unknown():
    from fastapi.testclient import TestClient

    from api import service
    from api.app import app
    c = TestClient(app)
    assert c.get("/health").json() == {"ok": True}
    ids = c.get("/cases").json()
    assert len(ids) == 500 and len(c.get("/cases", params={"samples": True}).json()) == 37
    r = c.post(f"/cases/{ids[0]}/plan").json()
    assert r["gates_ok"] and r["row"]["case_id"] == ids[0] and r["trace"]
    assert c.post("/cases/case_does_not_exist/plan").status_code == 404
    assert c.get("/runs/../../etc/traces/x").status_code == 404
    assert service.case_ids() == ids
