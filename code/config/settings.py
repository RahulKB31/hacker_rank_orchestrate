"""Paths and runtime settings. Stdlib only, so Phase 2 has no third-party dependency.

DATASET_DIR (env) overrides the default `<repo root>/dataset`.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = CODE_DIR.parent


def dataset_dir() -> Path:
    env = os.environ.get("DATASET_DIR")
    if env:
        p = Path(env)
        if p.is_absolute():
            return p
        # code/.env paths are relative to code/; a shell export may be relative to the repo root
        for base in (CODE_DIR, REPO_ROOT):
            if (base / p).is_dir():
                return (base / p).resolve()
        return (CODE_DIR / p).resolve()
    return REPO_ROOT / "dataset"


REPORTS_DIR = CODE_DIR / "reports"

RUNS_DIR = CODE_DIR / "runs"            # per-run traces, usage logs, rows (gitignored)
CACHE_DIR = CODE_DIR / "cache" / "llm"  # response cache (gitignored)
ENV_FILE = CODE_DIR / ".env"


def load_env(path: Path = ENV_FILE) -> None:
    """Read KEY=VALUE lines from code/.env into os.environ (existing values win).
    Values are never logged or returned."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if v[:1] in ('"', "'") and v[0] in v[1:]:
            v = v[1:v.index(v[0], 1)]          # quoted value: keep # inside quotes
        else:
            v = re.split(r"\s+#", v, maxsplit=1)[0].strip()  # drop inline comment
        k = k.strip().removeprefix("export ").strip()
        if k and v and k not in os.environ:
            os.environ[k] = v


def env_int(name: str, default: int, lo: int = 1, hi: int = 64) -> int:
    load_env()
    try:
        return max(lo, min(hi, int(os.environ.get(name, default))))
    except ValueError:
        return default


# Model routing, default (decision 2026-12-13, user): one ordered cross-provider CHAIN per stage,
# Groq -> OpenRouter -> Gemini -> NVIDIA. Within a provider, every model that passed the probe
# (tests/analysis/nvidia_probe.py --provider ..., results in reports/quota_plan.md) comes before the
# next provider, since limits are per model. A link is "provider:model". models/client.py walks the
# chain only on provider failures (credit/daily limit, 402, 429 with retry > 60 s, repeated 5xx,
# timeouts, model unavailable, rejected key); validation failures are repaired on the same model.
# The agent keeps one model per case (a mid-case failover restarts the case on the next link).
# Links whose provider has no key in code/.env are skipped (logged).
PROVIDER_KEYS = {"groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY", "gemini": "GEMINI_API_KEY",
                 "nvidia": "NVIDIA_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
PROVIDER_ORDER = ("groq", "openrouter", "gemini", "nvidia")
_OR_SUPER, _OR_MUSE, _OR_ULTRA = ("openrouter:nvidia/nemotron-3.5-super-vl:free", "openrouter:meta/muse-ember-1.1:free",
                                  "openrouter:nvidia/nemotron-3-ultra-550b-a55b:free")
CHAINS = {
    # Groq links are provisional: the configured key was rejected (401) on 2026-12-13, so no Groq
    # model is probed yet; gpt-oss-120b is the user's named default.
    # OpenRouter: Super-VL first for extraction (same weights as the NVIDIA extraction model, measured
    # on this task); Ultra:free passed system + strict JSON but not parallel tools (extraction only).
    "extraction": ["groq:openai/gpt-oss-120b", _OR_SUPER, _OR_MUSE, _OR_ULTRA,
                   "gemini:gemini-3.5-flash-lite", "gemini:gemini-3.1-flash-lite",
                   "nvidia:nvidia/nemotron-3.5-super-vl-120b-a12b"],
    "agent": ["groq:openai/gpt-oss-120b", _OR_MUSE, _OR_SUPER,
              "gemini:gemini-3.5-flash-lite", "gemini:gemini-3.1-flash-lite",
              "nvidia:nvidia/nemotron-3-ultra-550b-a55b"],
    # media: only models that passed the image probe (Groq: none probed)
    "vlm": [_OR_MUSE, _OR_SUPER, "gemini:gemini-3.5-flash-lite", "gemini:gemini-3.1-flash-lite",
            "nvidia:nvidia/nemotron-3.5-super-vl-120b-a12b"],
    # judge: same order; the client is built with exclude={the model that produced the plan}
    "judge": ["groq:openai/gpt-oss-120b", _OR_MUSE, _OR_SUPER, "gemini:gemini-3.5-flash-lite",
              "gemini:gemini-3.1-flash-lite", "nvidia:mistralai/mistral-large-4-1t-a52b",
              "nvidia:nvidia/nemotron-3-ultra-550b-a55b"],
}
# Per-kind extraction chains for two-pass pass B (set from measured agreement; empty = role chain).
KIND_CHAINS: dict[str, list[str]] = {}
# Groq request settings (user, 2026-12-13): reasoning_effort per role on reasoning models,
# temperature 0.2, top_p 1, max_completion_tokens, non-streaming (models/openai_api.py).
GROQ_EFFORT = {"agent": "high", "extraction": "medium", "judge": "medium", "vlm": "medium"}
GROQ_REASONING_PREFIXES = ("openai/gpt-oss", "qwen/")


def key_configured(prov: str) -> bool:
    load_env()
    k = PROVIDER_KEYS.get(prov)
    if prov == "anthropic":
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                    or (Path.home() / ".config" / "anthropic").is_dir())
    return bool(k and os.environ.get(k)) or (prov == "gemini" and bool(os.environ.get("GOOGLE_API_KEY")))


def parse_link(link: str, default_provider: str = "") -> tuple[str, str]:
    """'provider:model' -> (provider, model). A bare model takes default_provider."""
    head, _, rest = link.partition(":")
    if rest and head in PROVIDER_KEYS:
        return head, rest
    if not default_provider or default_provider == "chain":
        raise ValueError(f"model {link!r} needs a provider prefix (one of {sorted(PROVIDER_KEYS)})")
    return default_provider, link


def chain_for(role: str, kind: str = "") -> list[tuple[str, str]]:
    """Ordered [(provider, model)] for a role (agent | extraction | vlm | judge).
    Env override <ROLE>_MODEL: comma-separated links ('groq:openai/gpt-oss-120b,...'). In a
    single-provider mode (LLM_PROVIDER=nvidia|gemini|...) the legacy route is used."""
    load_env()
    if role not in CHAINS:
        raise ValueError(role)
    prov = provider()
    kind_override = [m.strip() for m in os.environ.get(f"{role.upper()}_{kind.upper()}_MODEL", "").split(",")
                     if m.strip()] if kind else []
    if kind_override:  # e.g. EXTRACTION_CREATIVE_REQUIREMENT_MODEL (A/B of one kind's pass B)
        return [parse_link(x, prov) for x in kind_override]
    override = [m.strip() for m in os.environ.get(f"{role.upper()}_MODEL", "").split(",") if m.strip()]
    if override:
        return [parse_link(x, prov) for x in override]
    if prov != "chain":
        p, route = route_for(role)
        return [(p, m) for m in route]
    links = KIND_CHAINS.get(kind) if kind else None
    return [parse_link(x) for x in (links or CHAINS[role])]


# Legacy single-provider routes (LLM_PROVIDER=gemini|openai|nvidia|anthropic), kept working and tested.
# Each role has a route: the first model, then overflow models used in order when the one
# before is out of daily quota or unavailable (models/ratelimit.py; never silent: every call
# logs requested_model, routed_model and the reason it moved). Quotas: config/quotas.json.
# LLM_PROVIDER=anthropic restores the Claude routing (kept working and stub-tested).
ROUTES = {
    "gemini": {
        "agent": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
        "extraction": ["gemma-4-31b-it", "gemma-4-26b-a4b-it"],
        # Phase 5 / Phase 7: provisional until probed there (media on Gemma 31B or Flash Lite;
        # the judge must not be the agent's model, so its route avoids the Flash Lite models).
        "vlm": ["gemma-4-31b-it", "gemini-3.5-flash-lite"],
        "judge": ["gemma-4-26b-a4b-it", "gemma-4-31b-it"],
    },
    # OpenAI (decision 2026-12-13, testing): IDs from the key's models.list() and OpenAI's models
    # page (developers.openai.com/api/docs/models). The judge never uses this family while the
    # agent does: see JUDGE_CROSS.
    # agent: gpt-6.2-sol for testing (user decision 2026-12-13); gpt-6.3-astra via AGENT_MODEL for the comparison
    "openai": {"agent": ["gpt-6.2-sol"], "extraction": ["gpt-6-luna"], "vlm": ["gpt-6.1-terra"],
               "judge": ["gpt-6.2-sol"]},
    # NVIDIA API Catalog (trial credits; decision 2026-12-13): OpenAI-compatible Chat Completions.
    # IDs from the key's models.list(); agent = strongest model that passed the live probe
    # (tests/analysis/nvidia_probe.py, results in reports/quota_plan.md).
    "nvidia": {"agent": ["nvidia/nemotron-3-ultra-550b-a55b"],
               # Lightning removed 2026-12-13 (failed the extraction task: 0-41% agreement on money kinds)
               "extraction": ["nvidia/nemotron-3.5-super-vl-120b-a12b"],
               "vlm": ["nvidia/nemotron-3.5-super-vl-120b-a12b"],
               "judge": ["mistralai/mistral-large-4-1t-a52b"]},
    "anthropic": {"agent": ["claude-sonnet-5-5"], "extraction": ["claude-haiku-5-5"], "vlm": ["claude-opus-5-5"],
                  "judge": ["claude-opus-5-5"]},
}
# Phase 7 judge: a different model family from the agent when that provider's key is set
# (provisional route; probed in Phase 7). Otherwise the judge shares the agent's family and the
# evaluation report must say so (judge_same_family()).
JUDGE_CROSS = {
    "openai": ("gemini", "GEMINI_API_KEY", ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemma-4-26b-a4b-it"]),
    "nvidia": ("gemini", "GEMINI_API_KEY", ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemma-4-26b-a4b-it"]),
    "gemini": ("openai", "OPENAI_API_KEY", ["gpt-6.2-sol"]),
    "anthropic": ("openai", "OPENAI_API_KEY", ["gpt-6.2-sol"]),
}


def provider() -> str:
    load_env()
    return os.environ.get("LLM_PROVIDER", "chain").lower()  # cross-provider chains (2026-12-13)


def route_for(role: str) -> tuple[str, list[str]]:
    """(provider, [model, overflow...]) for a role: agent | extraction | vlm | judge.
    Env override <ROLE>_MODEL: one model or a comma-separated route."""
    load_env()
    if role not in ("agent", "extraction", "vlm", "judge"):
        raise ValueError(role)
    override = [m.strip() for m in os.environ.get(f"{role.upper()}_MODEL", "").split(",") if m.strip()]
    prov = provider()
    if prov == "chain":
        links = chain_for(role)
        return links[0][0], [m for _, m in links]
    if role == "judge" and prov in JUDGE_CROSS:
        other, key, route = JUDGE_CROSS[prov]
        if os.environ.get(key):
            return other, override or list(route)
    return prov, override or list(ROUTES[prov][role])


def model_for(role: str) -> tuple[str, str]:
    """(provider, first model of the route)."""
    prov, route = route_for(role)
    return prov, route[0]


def compact_agent() -> bool:
    """Free-tier agent mode: tools in one parallel turn, then submit, at most one repair."""
    load_env()
    return os.environ.get("AGENT_MODE", "compact" if provider() == "gemini" else "full").lower() == "compact"


def judge_same_family() -> bool:
    """The evaluation report must state this. True while the judge's first link is on the agent's
    first provider (chain mode: the judge never uses the plan's model, but may share a provider)."""
    if provider() == "chain":
        return chain_for("judge")[0][0] == chain_for("agent")[0][0]
    p, _ = model_for("judge")
    return p == provider()


def max_run_usd() -> float | None:
    """Spending guard (MAX_RUN_USD in code/.env or the environment); None = no guard."""
    load_env()
    v = os.environ.get("MAX_RUN_USD", "").strip()
    try:
        return float(v) if v else None
    except ValueError:
        return None


def llm_cache_on() -> bool:
    load_env()
    return os.environ.get("LLM_CACHE", "on").lower() not in ("off", "0", "false", "no")


def credentials_available() -> bool:
    """True if the routed provider has a credential (chain mode: any provider of the agent chain)."""
    load_env()
    if provider() == "chain":
        return any(key_configured(p) for p, _ in chain_for("agent"))
    if provider() == "gemini":
        return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    if provider() == "openai":
        return bool(os.environ.get("OPENAI_API_KEY"))
    if provider() == "nvidia":
        return bool(os.environ.get("NVIDIA_API_KEY"))
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").is_dir()
