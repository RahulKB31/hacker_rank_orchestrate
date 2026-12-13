"""Read-only access to the dataset: 8 SQLite files, 2 request CSVs, 30 briefs, media.

Two access paths, both read-only:

* `Warehouse.connect()` gives one SQLite connection with every file ATTACHed with
  `mode=ro`, plus TEMP views that join the tables (`v_deliveries`, `v_ads_media`,
  `v_client_scopes`). Used for ad-hoc queries, validation and independent
  cross-checks in tests.
* `Warehouse.load()` reads every table once into typed records with indexes.
  `core/snapshot.py` builds per-case cutoff views from these. The latest-visible
  selection logic lives only in snapshot.py; nothing here applies a cutoff.

Nothing in this module writes to the dataset directory.
"""
from __future__ import annotations

import collections
import csv
import re
import sqlite3
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Iterable, Optional

from config.settings import dataset_dir
from schemas.records import (
    ABArm, Ad, AdLimit, Brief, Delivery, OutcomeReport, Request, Scope,
    SecondaryReport, VideoSegment,
)

# schema name -> file name. Table name equals schema name in every file.
DATABASES: dict[str, str] = {
    "ab_tests": "ab_tests.sqlite",
    "ad_limits": "ad_limits.sqlite",
    "ads": "ads.sqlite",
    "case_scopes": "case_scopes.sqlite",
    "delivery_report": "delivery_report.sqlite",
    "outcome_reports": "outcome_reports.sqlite",
    "secondary_reports": "secondary_reports.sqlite",
    "video_segment_metrics": "video_segment_metrics.sqlite",
}
SCORED_REQUESTS = "marketing_requests.csv"
SAMPLE_REQUESTS = "sample_marketing_requests.csv"
SAMPLE_OUTPUT = "sample_output.csv"
BRIEFS_DIR = "campaign_briefs"

_VIEWS = {
    # one row per delivery with its scope and ad attributes
    "v_deliveries": """
        SELECT d.*, s.case_id, s.country, s.region, s.audience, s.platform, s.channel,
               s.device, s.os, s.language, s.age_band, s.eligible,
               s.max_spend_usd AS scope_max_spend_usd,
               a.campaign_id, a.ad_source, a.brand, a.cta
        FROM delivery_report.delivery_report d
        JOIN case_scopes.case_scopes s ON s.scope_id = d.scope_id
        JOIN ads.ads a ON a.ad_id = d.ad_id""",
    # one row per (ad, media file); carousels expand to several rows
    "v_ads_media": """
        WITH RECURSIVE split(ad_id, idx, path, rest) AS (
            SELECT ad_id, 0, NULL, media_path || char(10) FROM ads.ads WHERE media_path <> ''
            UNION ALL
            SELECT ad_id, idx + 1,
                   substr(rest, 1, instr(rest, char(10)) - 1),
                   substr(rest, instr(rest, char(10)) + 1)
            FROM split WHERE rest <> ''
        )
        SELECT ad_id, idx - 1 AS frame_index, path FROM split WHERE path IS NOT NULL AND path <> ''""",
    "v_client_scopes": """
        SELECT * FROM case_scopes.case_scopes WHERE case_id IS NOT NULL""",
}

_CAMPAIGN_ID_RE = re.compile(r"\*\*Campaign ID\*\*\s*`(campaign_\d+)`")


def _ro_uri(path: Path) -> str:
    return f"file:{path.resolve().as_posix()}?mode=ro"


def _opt_float(v: str) -> Optional[float]:
    v = (v or "").strip()
    return float(v) if v else None


def split_media_path(media_path: Optional[str]) -> tuple[str, ...]:
    """`media_path` may hold several newline-separated paths (carousels) or be ''."""
    if not media_path:
        return ()
    return tuple(p.strip() for p in media_path.replace("\r\n", "\n").split("\n") if p.strip())


@dataclass
class Tables:
    """All dataset rows as typed records, with the indexes the snapshot needs."""
    scored_requests: list[Request]
    sample_requests: list[Request]
    briefs: dict[str, Brief]
    scopes: dict[str, Scope]
    ads: dict[str, Ad]
    deliveries: dict[str, Delivery]
    outcomes: list[OutcomeReport]
    secondaries: list[SecondaryReport]
    limits: list[AdLimit]
    ab_arms: list[ABArm]
    segments: list[VideoSegment]
    # indexes
    scopes_by_case: dict[Optional[str], list[Scope]] = field(default_factory=dict)
    deliveries_by_scope: dict[str, list[Delivery]] = field(default_factory=dict)
    outcomes_by_delivery: dict[str, list[OutcomeReport]] = field(default_factory=dict)
    secondaries_by_delivery: dict[str, list[SecondaryReport]] = field(default_factory=dict)
    limits_by_scope: dict[str, list[AdLimit]] = field(default_factory=dict)
    ab_by_delivery: dict[str, list[ABArm]] = field(default_factory=dict)
    ab_by_comparison: dict[str, list[ABArm]] = field(default_factory=dict)
    segments_by_delivery: dict[str, list[VideoSegment]] = field(default_factory=dict)
    ads_by_campaign: dict[str, list[Ad]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        def group(rows: Iterable, key) -> dict:
            d: dict = collections.defaultdict(list)
            for r in rows:
                d[key(r)].append(r)
            return dict(d)

        self.scopes_by_case = group(self.scopes.values(), lambda s: s.case_id)
        self.deliveries_by_scope = group(self.deliveries.values(), lambda d: d.scope_id)
        self.outcomes_by_delivery = group(self.outcomes, lambda o: o.delivery_id)
        self.secondaries_by_delivery = group(self.secondaries, lambda s: s.delivery_id)
        self.limits_by_scope = group(self.limits, lambda l: l.scope_id)
        self.ab_by_delivery = group(self.ab_arms, lambda a: a.delivery_id)
        self.ab_by_comparison = group(self.ab_arms, lambda a: a.comparison_id)
        self.segments_by_delivery = group(self.segments, lambda v: v.delivery_id)
        self.ads_by_campaign = group(self.ads.values(), lambda a: a.campaign_id)

    @cached_property
    def requests(self) -> dict[str, Request]:
        """Scored and sample requests by case_id (the two ID sets are disjoint)."""
        out = {r.case_id: r for r in self.sample_requests}
        out.update({r.case_id: r for r in self.scored_requests})
        return out


class Warehouse:
    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = Path(root) if root else dataset_dir()
        if not self.root.is_dir():
            raise FileNotFoundError(f"dataset directory not found: {self.root}")
        missing = [f for f in DATABASES.values() if not (self.root / f).is_file()]
        if missing:
            raise FileNotFoundError(f"missing dataset files: {missing}")

    # ---- SQL access -------------------------------------------------------
    def connect(self) -> sqlite3.Connection:
        """In-memory main DB with every dataset file attached read-only, plus TEMP views."""
        con = sqlite3.connect("file::memory:", uri=True)
        for schema, fname in DATABASES.items():
            con.execute("ATTACH DATABASE ? AS " + schema, (_ro_uri(self.root / fname),))
        for name, sql in _VIEWS.items():
            con.execute(f"CREATE TEMP VIEW {name} AS {sql}")
        con.row_factory = sqlite3.Row
        return con

    def _rows(self, con: sqlite3.Connection, schema: str) -> list[sqlite3.Row]:
        return con.execute(f"SELECT * FROM {schema}.{schema}").fetchall()

    # ---- file access ------------------------------------------------------
    def read_requests(self, fname: str, is_sample: bool) -> list[Request]:
        with open(self.root / fname, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        return [
            Request(
                case_id=r["case_id"], campaign_id=r["campaign_id"], question=r["question"],
                as_of=r["as_of"], decision_deadline=r["decision_deadline"],
                budget_usd=_opt_float(r["budget_usd"]) or 0.0, objective=r["objective"],
                success_event=r["success_event"],
                outcome_value_usd=_opt_float(r["outcome_value_usd"]),
                incentive_cost_usd=_opt_float(r["incentive_cost_usd"]),
                secondary_metric=r["secondary_metric"],
                secondary_operator=r["secondary_operator"],
                secondary_limit_pct=float(r["secondary_limit_pct"]),
                is_sample=is_sample,
            )
            for r in rows
        ]

    def read_briefs(self) -> dict[str, Brief]:
        briefs: dict[str, Brief] = {}
        for p in sorted((self.root / BRIEFS_DIR).glob("*.md")):
            text = p.read_text(encoding="utf-8")
            m = _CAMPAIGN_ID_RE.search(text)
            if not m:
                raise ValueError(f"brief without a Campaign ID line: {p.name}")
            cid = m.group(1)
            if cid in briefs:
                raise ValueError(f"two briefs for {cid}: {briefs[cid].path}, {p.name}")
            briefs[cid] = Brief(campaign_id=cid, path=f"{BRIEFS_DIR}/{p.name}", text=text)
        return briefs

    def media_file(self, rel_path: str) -> Path:
        """Absolute path of one media file (one element of Ad.media_paths)."""
        p = (self.root / rel_path).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError(f"media path escapes the dataset dir: {rel_path}")
        return p

    # ---- typed load -------------------------------------------------------
    def load(self) -> Tables:
        con = self.connect()
        try:
            scopes = {
                r["scope_id"]: Scope(
                    scope_id=r["scope_id"], case_id=r["case_id"], country=r["country"],
                    region=r["region"], audience=r["audience"], platform=r["platform"],
                    channel=r["channel"], device=r["device"], os=r["os"],
                    language=r["language"], age_band=r["age_band"],
                    eligible=None if r["eligible"] is None else bool(r["eligible"]),
                    max_spend_usd=r["max_spend_usd"],
                )
                for r in self._rows(con, "case_scopes")
            }
            ads = {
                r["ad_id"]: Ad(
                    ad_id=r["ad_id"], campaign_id=r["campaign_id"], ad_copy=r["ad_copy"],
                    cta=r["cta"], media_paths=split_media_path(r["media_path"]),
                    ad_source=r["ad_source"], brand=r["brand"],
                )
                for r in self._rows(con, "ads")
            }
            deliveries = {r["delivery_id"]: Delivery(**dict(r)) for r in self._rows(con, "delivery_report")}
            outcomes = [OutcomeReport(**dict(r)) for r in self._rows(con, "outcome_reports")]
            secondaries = [SecondaryReport(**dict(r)) for r in self._rows(con, "secondary_reports")]
            limits = [AdLimit(**dict(r)) for r in self._rows(con, "ad_limits")]
            ab_arms = [ABArm(**dict(r)) for r in self._rows(con, "ab_tests")]
            segments = [VideoSegment(**dict(r)) for r in self._rows(con, "video_segment_metrics")]
        finally:
            con.close()
        return Tables(
            scored_requests=self.read_requests(SCORED_REQUESTS, is_sample=False),
            sample_requests=self.read_requests(SAMPLE_REQUESTS, is_sample=True),
            briefs=self.read_briefs(), scopes=scopes, ads=ads, deliveries=deliveries,
            outcomes=outcomes, secondaries=secondaries, limits=limits, ab_arms=ab_arms,
            segments=segments,
        )


_TABLES_CACHE: dict[Path, Tables] = {}


def load_tables(root: Optional[Path] = None) -> Tables:
    """Process-wide cached load (the dataset is read-only, so caching is safe)."""
    wh = Warehouse(root)
    key = wh.root.resolve()
    if key not in _TABLES_CACHE:
        _TABLES_CACHE[key] = wh.load()
    return _TABLES_CACHE[key]
