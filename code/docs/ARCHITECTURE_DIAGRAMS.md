# ARCHITECTURE_DIAGRAMS.md

All diagrams for the **v2** architecture (ARCHITECTURE_REVIEW.md §12), in one place for review and for the interview.

## 1. High-level architecture

```mermaid
flowchart LR
  subgraph Offline["Offline · once · cached by file hash"]
    DB[(8 SQLite + CSVs + briefs)] --> WH[(Warehouse views)]
    MF[(88 media files)] --> MP[Media pipeline<br/>ffmpeg · OCR · ASR · VLM<br/>segment-boundary frames] --> MC[(Media cards)]
  end
  subgraph Online["Per request"]
    R[Request] --> X[Extraction · small LLM]
    X --> CC[Case Compiler]
    WH --> CC
    CC --> O[Orchestrator Agent]
    MC --> O
    O --> CV[Constraint Verifier] --> DE[Decision Engine] --> O
    O --> V[Independent Validation] --> W[Renderer + CSV writer]
  end
  W --> OUT[(output.csv)]
  O -.-> TR[(traces)]
  TR & OUT --> EV[Evaluator] --> REP[(evaluation.md · usage_report.md)]
  TR & OUT & REP --> UI[CampaignIQ]
```

## 2. Component architecture

```mermaid
flowchart TB
  subgraph Agent["Orchestrator Agent (single LLM loop, ≤5 turns)"]
    direction LR
    DR[Data Retrieval<br/>get_brief<br/>get_delivery<br/>query_performance]
    PA[Performance Analysis<br/>compare_breakdown<br/>compute<br/>get_comparison]
    CI[Creative Intelligence<br/>inspect_creative<br/>ask_creative<br/>list_peer_ads]
    EX[Experimentation<br/>propose_test<br/>cost_test<br/>what_if]
  end
  subgraph Core["Deterministic core"]
    SN[snapshot.py] --> FA[facts.py] --> SO[solver.py]
    FA --> CMP[comparisons.py]
    FA --> ST[stats.py · Wilson]
    VL[validator.py]
    VF[constraint_verifier.py]
  end
  DR & PA & EX --> FA
  CI --> MC[(media cards)]
  Agent -- Constraint[] --> VF --> SO
  Agent -- PlanDraft --> VL
```

## 3. Agent interaction (sequence)

```mermaid
sequenceDiagram
  participant RN as Runner
  participant EX as Extraction (small LLM)
  participant CC as Case Compiler
  participant AG as Orchestrator (LLM)
  participant TL as Tools
  participant CV as Constraint Verifier
  participant DE as Decision Engine
  participant VA as Validator
  RN->>EX: request row
  EX-->>RN: RequestSpec + verbatim spans + coverage tags
  RN->>CC: case_id, as_of, spec
  CC-->>RN: snapshot, facts, manifest (IDs only)
  RN->>AG: manifest + spec + rules
  loop retrieval checklist until satisfied (≤5 turns)
    AG->>TL: tool call
    TL-->>AG: snapshot-scoped result + source IDs
  end
  AG->>CV: Constraint[] (each with span or evidence ref)
  CV-->>DE: verified constraints (rejected ones returned with reason)
  DE-->>AG: allocation + ledger + what-ifs
  AG->>VA: PlanDraft (fact placeholders, enum source IDs)
  alt hard-gate violation
    VA-->>AG: violations (≤2 repairs)
  else pass
    VA-->>RN: rendered row
  end
  RN->>RN: append trace · write CSV row
```

## 4. Data flow

```mermaid
flowchart LR
  REQ[request row] -->|case_id| SC[case_scopes]
  REQ -->|campaign_id| BR[brief]
  SC -->|scope_id| DL[delivery_report]
  DL -->|ad_id| AD[ads] -->|media_path split| MED[media cards]
  DL -->|delivery_id| OR[outcome_reports<br/>latest reported_on ≤ as_of]
  DL -->|delivery_id| SR[secondary_reports<br/>latest reported_on ≤ as_of]
  DL -->|delivery_id| VS[video_segment_metrics]
  DL -->|delivery_id| AB[ab_tests]
  SC -->|scope_id + ad_id| LM[ad_limits<br/>visible + effective]
  OR & SR & LM & SC --> F[Fact rows<br/>spend · outcomes · CPO · rate · status · caps · source IDs]
  F --> D[Decision Engine]
```

## 5. Tool execution flow

```mermaid
flowchart TD
  C[Agent emits tool call] --> S{Schema valid?}
  S -- no --> E1[Structured error → agent · counts as a turn]
  S -- yes --> Q[Handler reads snapshot only]
  Q --> L{Any record reported after as_of?}
  L -- yes --> BUG[Assertion: leakage bug · case fails loudly in dev]
  L -- no --> RES[Result + source IDs]
  RES --> CK[Retrieval checklist updated]
  RES --> T[(trace event: args · result hash · latency)]
```

## 6. Decision workflow

```mermaid
flowchart TD
  A[Candidate ad × scope] --> E{Scope eligible?}
  E -- no --> X1[Ledger: ineligible]
  E -- yes --> O{Confirmed qualifying outcomes > 0?}
  O -- no --> X2[Ledger: no outcomes / pending / definition mismatch]
  O -- yes --> G{Secondary confirmed and passes operator?}
  G -- pending --> X3[Ledger: pending until settle date]
  G -- fails --> X4[Ledger: fails limit]
  G -- passes --> K{Verified constraints allow?<br/>min outcomes · creative gate · conditional rules}
  K -- no --> X5[Ledger: constraint, with span/evidence]
  K -- yes --> R[Rank by objective]
  R --> F[Fill min of ad limit, scope remaining, budget remaining]
  F --> U[unallocated = budget − Σ allocations]
  F --> W[Wilson fragility + what-if notes]
```

## 7. Error handling

```mermaid
flowchart TD
  M[Model call] -->|timeout / 429 / 5xx| B[Backoff ×3] -->|fail| DG[Degraded case → deterministic plan + template narrative]
  M -->|invalid JSON| RS[Re-ask with schema error ×2] -->|fail| DG
  T[Tool exception] --> TE[Structured error to agent]
  LP[Turn cap / repeated call] --> FS[Force submit]
  VA[Validator fail after 2 repairs] --> FB[Safe fallback plan]
  MD[Unreadable media] --> MU[Card status = unreadable · no creative claims]
  DG & FB --> FL[Flag in trace + evaluation.md]
```

## 8. Evaluation architecture

```mermaid
flowchart LR
  OUT[(output.csv)] --> H[Hard gates<br/>schema · budget · caps · eligibility<br/>guardrail · cutoff · citations · numbers · timestamps]
  TR[(traces)] --> H
  OUT --> LP[SciPy linprog optimality check]
  TR --> RT[Retrieval checks<br/>brief · facts per scope · comparisons · creative when asked]
  TR --> J[LLM judge · other model family<br/>gets cited evidence + media cards]
  PAIRS[171 twin requests + perturbations] --> MM[Metamorphic suite]
  GOLD[(37 samples)] --> GD[Gold diff · dev fit only]
  H -->|any fail| FAIL[FAIL]
  LP & RT & J --> Q[Quality score] --> PW[PASS / WARN]
  FAIL & PW --> EM[evaluation.md: one verdict per case]
  TR --> UR[usage_report.md · final uncached run]
```

## 9. Entity relationships

```mermaid
erDiagram
    REQUEST ||--o{ CASE_SCOPE : case_id
    REQUEST }o--|| BRIEF : campaign_id
    CASE_SCOPE ||--o{ DELIVERY : scope_id
    DELIVERY }o--|| AD : ad_id
    AD }o--o{ MEDIA_FILE : media_path
    DELIVERY ||--o{ OUTCOME_REPORT : delivery_id
    DELIVERY ||--o{ SECONDARY_REPORT : delivery_id
    DELIVERY ||--o{ VIDEO_SEGMENT : delivery_id
    DELIVERY ||--o{ AB_ARM : delivery_id
    CASE_SCOPE ||--o{ AD_LIMIT : "scope_id + ad_id"
```
