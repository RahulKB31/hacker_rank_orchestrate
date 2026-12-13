# Extractor agreement (LLM extractor vs. test fixtures)

Run `extract-500-super-2pass`; 500 scored requests; extraction failures 0; cases with an untagged sentence 12. Extraction failures: none.
Agreement = cases where both sides produce the same applied constraints of that kind (after the verifier), over cases where either side produces one. Money-moving kinds exclude ['conditional_test', 'reference_evidence'].

| kind | money | cases | agree | agreement | missed | extra | different params |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| min_outcomes | yes | 40 | 37 | 92.5% | 3 | 0 | 0 |
| shared_cap | yes | 18 | 18 | 100.0% | 0 | 0 | 0 |
| whole_block | yes | 20 | 20 | 100.0% | 0 | 0 | 0 |
| conditional_test | no | 20 | 20 | 100.0% | 0 | 0 | 0 |
| creative_requirement | yes | 64 | 9 | 14.1% | 2 | 16 | 37 |
| reference_evidence | no | 57 | 57 | 100.0% | 0 | 0 | 0 |
| value_terms | yes | 16 | 7 | 43.8% | 0 | 0 | 9 |
| quality_floor | yes | 0 | 0 | n/a | 0 | 0 | 0 |
| source_precedence | yes | 2 | 0 | 0.0% | 1 | 0 | 1 |
| worst_case_rate | yes | 2 | 2 | 100.0% | 0 | 0 | 0 |
| projected_options | yes | 2 | 1 | 50.0% | 0 | 0 | 1 |

## Raw vs. corrected agreement (after review)

Each disagreement was reviewed against the request text and record text (quoted below). corrected = (agree + equivalent) / (cases − fixture_wrong): fixture errors leave the denominator, format-only differences (`equivalent`) count as agreement, `ambiguous` stays a disagreement.

| kind | money | cases | raw | model_wrong | fixture_wrong | ambiguous | equivalent | corrected |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| min_outcomes | yes | 40 | 92.5% | 3 | 0 | 0 | 0 | 92.5% |
| shared_cap | yes | 18 | 100.0% | 0 | 0 | 0 | 0 | 100.0% |
| whole_block | yes | 20 | 100.0% | 0 | 0 | 0 | 0 | 100.0% |
| conditional_test | no | 20 | 100.0% | 0 | 0 | 0 | 0 | 100.0% |
| creative_requirement | yes | 64 | 14.1% | 6 | 20 | 6 | 23 | 72.7% ⚠ |
| reference_evidence | no | 57 | 100.0% | 0 | 0 | 0 | 0 | 100.0% |
| value_terms | yes | 16 | 43.8% | 0 | 0 | 0 | 9 | 100.0% |
| source_precedence | yes | 2 | 0.0% | 1 | 0 | 0 | 1 | 50.0% ⚠ |
| worst_case_rate | yes | 2 | 100.0% | 0 | 0 | 0 | 0 | 100.0% |
| projected_options | yes | 2 | 50.0% | 0 | 0 | 0 | 1 | 100.0% |

⚠ = money-moving kind below 90% corrected agreement.

## creative_requirement: model comparison (2026-12-13)

Only the creative_requirement pass-B calls changed between these runs. Every other call, pass A included, was replayed unchanged from the Super run's journal, and a guard refused any other live call. Each run's disagreements were classified the same way: reused where identical, reviewed otherwise. For a case already labelled fixture-wrong, the label carries over, because it describes the fixture.

Corrected agreement = (agree + equivalent) / (cases − fixture_wrong).

| Provider · model | Run | Cases | Agree | Equivalent | Model wrong | Fixture wrong | Ambiguous | Raw | **Corrected** |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NVIDIA · nemotron-3.5-super-vl-120b (current) | `extract-500-super-2pass` | 64 | 9 | 23 | 6 | 20 | 6 | 14.1% | **72.7%** |
| NVIDIA · nemotron-3-ultra-550b | `extract-500-cr-ultra` | 68 | 6 | 26 | 9 | 22 | 5 | 8.8% | 69.6% |
| Groq · (top candidate) | not run | – | – | – | – | – | – | – | – |
| OpenRouter · (top candidate) | not run | – | – | – | – | – | – | – | – |

**What the Ultra run shows:**
- Ultra makes more extra checks (20 vs 16) and more model errors (9 vs 6).
- It wraps analyst instructions as checks (for example "Check the media as served" became a media_shows check), and it splits one requirement into extra checks.
- It improves one Super disagreement (case_171).
- Ultra calls: 68 live, 0 errors, all `finish_reason=stop`.
- Labels are in `extractor_labels_extract-500-cr-ultra.json`.

**Not run:**
- **Groq:** the configured `GROQ_API_KEY` is rejected (401), so there is no Groq model to test.
- **OpenRouter:** the key is free-tier with $0 credits, which allows 50 free-model requests a day for the whole key. 39 were left after the probes, against about 68 calls needed. OpenRouter's top candidate for extraction, nemotron-3.5-super-vl:free, has the same weights as the current NVIDIA Super model. A run there would test the host more than the model.

**Routing decision:** creative_requirement stays on the extraction chain's Super-VL model (`KIND_CHAINS` left empty). Ultra measured lower. The decision will be revisited once Groq and OpenRouter arms can run.

**Caveat:** every agreement figure in this report was measured on NVIDIA Super-VL. The extraction chain now starts with Groq gpt-oss-120b and OpenRouter muse-ember (both unmeasured on this task). Any case served by those links runs at unknown extraction quality, and those cases are flagged as fallback cases.

Visual creative rules are still verified against media cards in Phase 5.

## Known weakness: source_precedence (accepted 2026-12-13)

source_precedence occurs in only **2 scored cases**, and they are 0% raw / 50% corrected.
- **case_164:** equivalent. The same preferred source with different letter case and no `over`.
- **case_323:** model_wrong. Nothing was extracted, from a span identical to case_164's. The model is inconsistent on identical text; it is not misreading it.

With 2 cases the figure is too small to tune against. It is accepted as is, by the user's decision, and recorded here as a known weakness. When the constraint is missing, no source-precedence rule is applied for that case.

## Usage

```
{
 "private/nvidia/nemotron-3.5-super-120b-a12b": {
  "calls": 957,
  "cached_calls": 0,
  "input_tokens": 1637054,
  "output_tokens": 2886208,
  "cache_read_input_tokens": 0,
  "cache_creation_input_tokens": 0,
  "cost_usd": 0.0,
  "latency_s": 26711.794000000016,
  "errors": 0,
  "cases": 500,
  "journal_hits": 4719
 },
 "nvidia/nemotron-3.5-super-vl-120b-a12b": {
  "calls": 2519,
  "cached_calls": 0,
  "input_tokens": 0,
  "output_tokens": 0,
  "cache_read_input_tokens": 0,
  "cache_creation_input_tokens": 0,
  "cost_usd": 0.0,
  "latency_s": 3868.5110000000072,
  "errors": 2519,
  "cases": 354
 }
}
```

## Every disagreement

Fixture = regex reference (test-only). Which side looks right is filled in by review.

### creative_requirement · case_101 · different params
- fixture: `['{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "The participating shops can safely show the Da Hong Pao with Cap only"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}', '{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "The participating shops can safely show the Da Hong Pao with Cap only"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}']`
- extractor: `['{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "the Da Hong Pao with Cap"}, {"kind": "media_shows", "value": "a single served cocoa-topped cup"}, {"kind": "media_excludes", "value": "Two served drinks or any matcha hero"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}', '{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "the Da Hong Pao with Cap"}, {"kind": "media_shows", "value": "a single served cocoa-topped cup"}, {"kind": "media_excludes", "value": "Two served drinks or any matcha hero"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}']`
- verdict: **fixture_wrong**
- text: “Use a single served cocoa-topped cup. An ingredient inset is fine. Two served drinks or any matcha hero are outside the placement.”
- why: Fixture kept only the Da Hong Pao sentence and dropped the single-cup requirement and the two-drink/matcha exclusion, which the extractor captures.

### creative_requirement · case_103 · different params
- fixture: `['{"ad_ids": ["ad_55"], "checks": [{"kind": "media_shows", "value": "The artwork must explicitly use provider and model as the dimensions for tracing AI spend"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}', '{"ad_ids": ["ad_54"], "checks": [{"kind": "media_shows", "value": "The artwork must explicitly use provider and model as the dimensions for tracing AI spend"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}']`
- extractor: `['{"ad_ids": ["ad_54", "ad_55"], "checks": [{"kind": "media_shows", "value": "provider and model as the dimensions for tracing AI spend"}, {"kind": "cta_equals", "value": "Request a demo"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}']`
- verdict: **fixture_wrong**
- text: “The reserved destination requires Request a demo.”
- why: The question says to check the sign-off against the CTA too and the limit quotes 'Request a demo'; the extractor's cta_equals is correct and the fixture left it out.

### creative_requirement · case_126 · different params
- fixture: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "The awareness slot requires the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "The awareness slot requires the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}']`
- extractor: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}']`
- verdict: **equivalent**
- text: “The awareness slot requires the original group-chat problem to be visible before introducing any build workflow.”
- why: Same ads and the same ordered requirement, including 'before introducing any build workflow'.

### creative_requirement · case_127 · different params
- fixture: `['{"ad_ids": ["ad_196"], "checks": [{"kind": "media_shows", "value": "Reserve only the unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}', '{"ad_ids": ["ad_197"], "checks": [{"kind": "media_shows", "value": "Reserve only the unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}']`
- extractor: `['{"ad_ids": ["ad_196"], "checks": [{"kind": "media_shows", "value": "unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}', '{"ad_ids": ["ad_197"], "checks": [{"kind": "media_shows", "value": "unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}']`
- verdict: **equivalent**
- text: “Reserve only the unpriced bring-your-own-phone creative with the “Same phones” proposition visible.”
- why: Extractor kept the 'unpriced' qualifier and the quoted proposition for the same ads.

### creative_requirement · case_157 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "first app order browsing wording and visual"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "first app order browsing"}, {"kind": "media_shows", "value": "first app order browsing"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Does moving the first-order cue earlier reduce low-intent installs? Placement approval requires the shipped creative to use first app order browsing wording and visual.”
- verdict: **equivalent**
- text: “Placement approval requires the shipped creative to use first app order browsing wording and visual.”
- why: Extractor splits the same wording-and-visual requirement into copy and media checks over the same scope.

### creative_requirement · case_162 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_75", "ad_76"], "checks": [{"kind": "cta_equals", "value": "Learn More"}, {"kind": "copy_contains", "value": "how the exact electric trim fits a route"}], "kind": "creative_requirement", "scope_ids": ["scope_1146"]}']`
- span: “Say what the caption and button need to retain.”
- verdict: **fixture_wrong**
- text: “The consideration page uses Learn More and needs the caption to ask how the exact electric trim fits a route.”
- why: Fixture emitted nothing; extractor correctly requires the Learn More CTA and the caption question, and leaves out the optional picture title.

### creative_requirement · case_171 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "weekend retailer availability multipack video"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "weekend retailer availability multipack"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should retailer availability appear before the festive montage? Placement approval requires the shipped creative to use weekend retailer availability multipack video.”
- verdict: **equivalent**
- text: “Placement approval requires the shipped creative to use weekend retailer availability multipack video.”
- why: Same scope-wide media requirement; dropping the word 'video' does not change which existing ads pass.

### creative_requirement · case_188 · missed
- fixture: `['{"ad_ids": ["ad_34"], "checks": [{"kind": "media_shows", "value": "Show a real hand holding the dark-red case and keep the visible camera cutout"}], "kind": "creative_requirement", "scope_ids": ["scope_1156"]}', '{"ad_ids": ["ad_33"], "checks": [{"kind": "media_shows", "value": "Show a real hand holding the dark-red case and keep the visible camera cutout"}], "kind": "creative_requirement", "scope_ids": ["scope_1156"]}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: check value 'a cover showing multiple colorways' not stated in span/evidence"]
- verdict: **model_wrong**
- text: “Show a real hand holding the dark-red case and keep the visible camera cutout.”
- why: Extractor emits nothing (its candidate was rejected) and misses the stated in-hand dark-red case requirement that the fixture captured.

### creative_requirement · case_192 · different params
- fixture: `['{"ad_ids": ["ad_200"], "checks": [{"kind": "media_shows", "value": "The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}', '{"ad_ids": ["ad_201"], "checks": [{"kind": "media_shows", "value": "The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}']`
- extractor: `['{"ad_ids": ["ad_200", "ad_201"], "checks": [{"kind": "media_shows", "value": "a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}']`
- verdict: **equivalent**
- text: “The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving.”
- why: Same ads and identical requirement phrase.

### creative_requirement · case_216 · different params
- fixture: `['{"ad_ids": ["ad_195"], "checks": [{"kind": "media_shows", "value": "The \\u201cSamsung presents\\u201d introduction must be visible in the served window"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}', '{"ad_ids": ["ad_194"], "checks": [{"kind": "media_shows", "value": "The \\u201cSamsung presents\\u201d introduction must be visible in the served window"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}']`
- extractor: `['{"ad_ids": ["ad_194", "ad_195"], "checks": [{"kind": "media_shows", "value": "\\u201cSamsung presents\\u201d introduction"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}']`
- verdict: **equivalent**
- text: “The “Samsung presents” introduction must be visible in the served window.”
- why: Same ads; the check is the quoted introduction, judged on served media either way.

### creative_requirement · case_228 · different params
- fixture: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "A window that shows only the prompt is insufficient"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "A window that shows only the prompt is insufficient"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}']`
- extractor: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "the populated weekly shift schedule"}, {"kind": "media_excludes", "value": "A window that shows only the prompt"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "the populated weekly shift schedule"}, {"kind": "media_excludes", "value": "A window that shows only the prompt"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}']`
- verdict: **fixture_wrong**
- text: “For the workflow-results slot, viewers must see the populated weekly shift schedule. A window that shows only the prompt is insufficient.”
- why: Fixture kept only the 'prompt-only is insufficient' sentence and missed the populated weekly schedule requirement, which the extractor captures.

### creative_requirement · case_236 · different params
- fixture: `['{"ad_ids": ["ad_13"], "checks": [{"kind": "media_shows", "value": "Keep the app order-ahead message and show a working pickup-time choice in the video itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}', '{"ad_ids": ["ad_12"], "checks": [{"kind": "media_shows", "value": "Keep the app order-ahead message and show a working pickup-time choice in the video itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}']`
- extractor: `['{"ad_ids": ["ad_13", "ad_12"], "checks": [{"kind": "copy_contains", "value": "the app order-ahead message"}, {"kind": "media_shows", "value": "a working pickup-time choice"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}']`
- verdict: **ambiguous**
- text: “Keep the app order-ahead message and show a working pickup-time choice in the video itself.”
- why: 'In the video itself' clearly covers the pickup-time choice, but the text does not say whether the order-ahead message must be in the caption (extractor) or the video (fixture).

### creative_requirement · case_237 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_21", "ad_23"], "checks": [{"kind": "media_shows", "value": "the gift promise and the Cadbury Secret Santa search line"}, {"kind": "media_excludes", "value": "a live performer opening"}], "kind": "creative_requirement", "scope_ids": ["scope_1181"]}']`
- verdict: **fixture_wrong**
- text: “During the first second, show the gift promise and the Cadbury Secret Santa search line. A live performer opening is outside this booking.”
- why: Fixture emitted nothing; extractor captures the gift promise/search line and the live-performer exclusion, though it drops the 'first second' timing.

### creative_requirement · case_241 · different params
- fixture: `['{"ad_ids": ["ad_211"], "checks": [{"kind": "media_shows", "value": "The visible cover must be the general edition, with no \\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}', '{"ad_ids": ["ad_210"], "checks": [{"kind": "media_shows", "value": "The visible cover must be the general edition, with no \\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}']`
- extractor: `['{"ad_ids": ["ad_211"], "checks": [{"kind": "media_shows", "value": "the general edition"}, {"kind": "media_excludes", "value": "\\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}', '{"ad_ids": ["ad_210"], "checks": [{"kind": "media_shows", "value": "the general edition"}, {"kind": "media_excludes", "value": "\\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}']`
- verdict: **equivalent**
- text: “The visible cover must be the general edition, with no “for Financial Services” label.”
- why: Same ads; extractor splits the sentence into a show check and an exclude check with the same meaning.

### creative_requirement · case_242 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "early-access drop wording and visual"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "early-access drop"}, {"kind": "media_shows", "value": "early-access drop"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Does moving the first-order cue earlier reduce low-intent installs? Placement approval requires the shipped creative to use early-access drop wording and visual.”
- verdict: **equivalent**
- text: “Placement approval requires the shipped creative to use early-access drop wording and visual.”
- why: Extractor splits the same wording-and-visual requirement into copy and media checks.

### creative_requirement · case_246 · different params
- fixture: `['{"ad_ids": ["ad_206"], "checks": [{"kind": "media_shows", "value": "The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}', '{"ad_ids": ["ad_207"], "checks": [{"kind": "media_shows", "value": "The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}']`
- extractor: `['{"ad_ids": ["ad_206", "ad_207"], "checks": [{"kind": "media_shows", "value": "the green-sweater discussion shot"}, {"kind": "media_excludes", "value": "the laptop"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}']`
- verdict: **equivalent**
- text: “The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame.”
- why: Extractor's green-sweater shown and laptop excluded checks match the fixture sentence for the same ads.

### creative_requirement · case_249 · different params
- fixture: `['{"ad_ids": ["ad_192"], "checks": [{"kind": "media_shows", "value": "The played portion must fit the slot and show the order-ahead message"}], "kind": "creative_requirement", "scope_ids": ["scope_792"]}', '{"ad_ids": ["ad_193"], "checks": [{"kind": "media_shows", "value": "The played portion must fit the slot and show the order-ahead message"}], "kind": "creative_requirement", "scope_ids": ["scope_792"]}']`
- extractor: `['{"ad_ids": ["ad_192", "ad_193"], "checks": [{"kind": "media_shows", "value": "the order-ahead message"}], "kind": "creative_requirement", "scope_ids": ["scope_792"]}']`
- verdict: **equivalent**
- text: “The played portion must fit the slot and show the order-ahead message.”
- why: The limit applies to the footage that actually played, so the extractor's order-ahead media check on played footage gates the same ads as the fixture sentence.

### creative_requirement · case_267 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "cost and capacity sizing guide message"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the sizing guide show its audience more explicitly? Placement approval requires the shipped creative to use cost and capacity sizing guide message.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use cost and capacity sizing guide message.”
- why: Extractor emits nothing and misses an explicit creative requirement the fixture captured.

### creative_requirement · case_268 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_202"], "checks": [{"kind": "media_shows", "value": "the actual automation setup dialog and its trigger fields"}, {"kind": "media_excludes", "value": "generated notes alone"}], "kind": "creative_requirement", "scope_ids": ["scope_1196"]}', '{"ad_ids": ["ad_203"], "checks": [{"kind": "media_shows", "value": "the actual automation setup dialog and its trigger fields"}, {"kind": "media_excludes", "value": "generated notes alone"}], "kind": "creative_requirement", "scope_ids": ["scope_1196"]}']`
- verdict: **fixture_wrong**
- text: “The onboarding slot needs the actual automation setup dialog and its trigger fields. Showing generated notes alone cannot fill it.”
- why: Fixture emitted nothing; extractor correctly requires the setup dialog with trigger fields and excludes notes-only footage.

### creative_requirement · case_303 · different params
- fixture: `['{"ad_ids": ["ad_33"], "checks": [{"kind": "media_shows", "value": "Start on the card showing several case colors and keep a later dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}', '{"ad_ids": ["ad_34"], "checks": [{"kind": "media_shows", "value": "Start on the card showing several case colors and keep a later dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}']`
- extractor: `['{"ad_ids": ["ad_33", "ad_34"], "checks": [{"kind": "media_shows", "value": "the card showing several case colors"}, {"kind": "media_shows", "value": "a later dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}']`
- verdict: **equivalent**
- text: “Start on the card showing several case colors and keep a later dark-red in-hand frame.”
- why: Same ads and scope; the extractor splits the sentence into two media checks.

### creative_requirement · case_305 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_213", "ad_212"], "checks": [{"kind": "copy_contains", "value": "the written anchoring safety headline"}, {"kind": "copy_contains", "value": "model-check caption"}, {"kind": "media_excludes", "value": "the demonstration-only tilt visual"}], "kind": "creative_requirement", "scope_ids": ["scope_1229"]}']`
- span: “Inspect the delivered safety artwork and apply the current trafficking note.”
- verdict: **fixture_wrong**
- text: “The model-check education slot needs the written anchoring safety headline and model-check caption. Do not ship the demonstration-only tilt visual in this slot.”
- why: Fixture emitted nothing; extractor captures the headline, caption and tilt-visual exclusion (filing the headline as copy is debatable, since it may sit in the artwork).

### creative_requirement · case_326 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "scheduled-post preview wording with checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "scheduled-post preview wording with checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the instruction point to the preview and both publishing statuses? Placement approval requires the shipped creative to use scheduled-post preview wording with checklist.”
- verdict: **ambiguous**
- text: “Placement approval requires the shipped creative to use scheduled-post preview wording with checklist.”
- why: 'Wording with checklist' could live in the caption or the visual, so the copy and media readings are both plausible.

### creative_requirement · case_376 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_205"], "checks": [{"kind": "media_shows", "value": "a readable example checkout"}, {"kind": "media_shows", "value": "a visible payment-method list"}], "kind": "creative_requirement", "scope_ids": ["scope_1263"]}', '{"ad_ids": ["ad_204"], "checks": [{"kind": "media_shows", "value": "a readable example checkout"}, {"kind": "media_shows", "value": "a visible payment-method list"}], "kind": "creative_requirement", "scope_ids": ["scope_1263"]}']`
- verdict: **fixture_wrong**
- text: “The test-flow explainer slot needs a readable example checkout and a visible payment-method list.”
- why: Fixture emitted nothing; extractor correctly requires both visual elements and ignores the test-mode destination note.

### creative_requirement · case_379 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_206"], "checks": [{"kind": "media_shows", "value": "the presenter visibly at an open laptop"}, {"kind": "media_excludes", "value": "discussion-only framing"}], "kind": "creative_requirement", "scope_ids": ["scope_1268"]}', '{"ad_ids": ["ad_207"], "checks": [{"kind": "media_shows", "value": "the presenter visibly at an open laptop"}, {"kind": "media_excludes", "value": "discussion-only framing"}], "kind": "creative_requirement", "scope_ids": ["scope_1268"]}']`
- verdict: **fixture_wrong**
- text: “The work-session slot needs the opening shot with the presenter visibly at an open laptop. The discussion-only framing is outside its clearance.”
- why: Fixture emitted nothing; extractor captures the laptop shot and the discussion-only exclusion, though it drops the 'opening shot' position.

### creative_requirement · case_391 · different params
- fixture: `['{"ad_ids": ["ad_221"], "checks": [{"kind": "media_shows", "value": "The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}', '{"ad_ids": ["ad_220"], "checks": [{"kind": "media_shows", "value": "The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}']`
- extractor: `['{"ad_ids": ["ad_221", "ad_220"], "checks": [{"kind": "media_shows", "value": "the shared meal table visibly on screen"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}']`
- verdict: **equivalent**
- text: “The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen.”
- why: Same ads and the same shared-meal-table requirement.

### creative_requirement · case_394 · different params
- fixture: `['{"ad_ids": ["ad_192"], "checks": [{"kind": "media_shows", "value": "Publisher clearance now requires a visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}', '{"ad_ids": ["ad_193"], "checks": [{"kind": "media_shows", "value": "Publisher clearance now requires a visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}']`
- extractor: `['{"ad_ids": ["ad_192", "ad_193"], "checks": [{"kind": "media_shows", "value": "a visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}']`
- verdict: **equivalent**
- text: “Publisher clearance now requires a visible working pickup-time selector.”
- why: Same ads, scope and pickup-time selector requirement.

### creative_requirement · case_397 · different params
- fixture: `['{"ad_ids": ["ad_208"], "checks": [{"kind": "media_shows", "value": "The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}', '{"ad_ids": ["ad_209"], "checks": [{"kind": "media_shows", "value": "The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}']`
- extractor: `['{"ad_ids": ["ad_208", "ad_209"], "checks": [{"kind": "media_shows", "value": "a legible Salted Caramel Creme wrapper in the opening second"}, {"kind": "media_excludes", "value": "a lifestyle shot with an uncertain flavor label"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}']`
- verdict: **equivalent**
- text: “The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second.”
- why: Same ads and requirement with timing kept; the extra lifestyle-shot exclusion is stated and implied by the legibility rule.

### creative_requirement · case_409 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_213"], "checks": [{"kind": "media_shows", "value": "the tilted dresser and open drawers"}, {"kind": "media_excludes", "value": "the headline-only comparison asset"}], "kind": "creative_requirement", "scope_ids": ["scope_1281"]}', '{"ad_ids": ["ad_212"], "checks": [{"kind": "media_shows", "value": "the tilted dresser and open drawers"}, {"kind": "media_excludes", "value": "the headline-only comparison asset"}], "kind": "creative_requirement", "scope_ids": ["scope_1281"]}']`
- verdict: **fixture_wrong**
- text: “Demonstration inventory is available if the actual image shows the tilted dresser and open drawers. The headline-only comparison asset is outside this slot.”
- why: Fixture emitted nothing; the condition is effectively the requirement, and the extractor captures it with the headline-only exclusion.

### creative_requirement · case_435 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_221", "ad_220"], "checks": [{"kind": "media_shows", "value": "the solo kitchen-counter sequence"}, {"kind": "media_excludes", "value": "the family table version"}], "kind": "creative_requirement", "scope_ids": ["scope_1289"]}']`
- verdict: **fixture_wrong**
- text: “The pantry-restock placement requires the solo kitchen-counter sequence. The family table version is booked separately and cannot substitute.”
- why: Fixture emitted nothing; extractor correctly requires the solo kitchen-counter sequence and excludes the family-table version.

### creative_requirement · case_451 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Cozy Cottage unboxing or gift-focused copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "Cozy Cottage unboxing or gift-focused copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would a delivery promise callout help late gift shoppers? Placement approval requires the shipped creative to use Cozy Cottage unboxing or gift-focused copy.”
- verdict: **ambiguous**
- text: “Placement approval requires the shipped creative to use Cozy Cottage unboxing or gift-focused copy.”
- why: 'Unboxing or gift-focused copy' mixes a visual cue and copy, so the extractor's copy check and the fixture's media check are both supported.

### creative_requirement · case_452 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Parbhani participating parlour wording and storefront creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "Parbhani participating parlour wording"}, {"kind": "media_shows", "value": "storefront creative"}], "kind": "creative_requirement", "scope_ids": ["scope_1297"]}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would showing the correct parlour name first reduce location errors? Placement approval requires the shipped creative to use Parbhani participating parlour wording and storefront creative.”
- verdict: **ambiguous**
- text: “Placement approval requires the shipped creative to use Parbhani participating parlour wording and storefront creative.”
- why: The text does not say whether the parlour wording lives in the caption (extractor copy_contains) or in the visible creative (fixture media_shows); the scope difference is minor.

### creative_requirement · case_454 · different params
- fixture: `['{"ad_ids": ["ad_214"], "checks": [{"kind": "media_shows", "value": "Match the visible finish, not a color claimed only in copy"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}', '{"ad_ids": ["ad_215"], "checks": [{"kind": "media_shows", "value": "Match the visible finish, not a color claimed only in copy"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "existing iPhone render"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}', '{"ad_ids": ["ad_214", "ad_215"], "checks": [{"kind": "media_shows", "value": "light silver device hero"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}']`
- verdict: **fixture_wrong**
- text: “The trade-in slot is cleared for the light silver device hero. Match the visible finish, not a color claimed only in copy.”
- why: Fixture kept only 'match the visible finish' and dropped the silver-hero requirement that separates the ads; the extractor's extra 'existing iPhone render' boilerplate check is a smaller error that likely changes no ad's eligibility.

### creative_requirement · case_455 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_216", "ad_217"], "checks": [{"kind": "copy_contains", "value": "the offer explanation in Telugu body copy"}], "kind": "creative_requirement", "scope_ids": ["scope_1301"]}']`
- verdict: **fixture_wrong**
- text: “The current Hyderabad inventory requires the offer explanation in Telugu body copy.”
- why: Fixture emits nothing for a stated body-copy language requirement that the extractor captured.

### creative_requirement · case_456 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_195", "ad_194"], "checks": [{"kind": "media_shows", "value": "a Fold8 screen explicitly labeled Quick Share"}], "kind": "creative_requirement", "scope_ids": ["scope_1303"]}']`
- verdict: **fixture_wrong**
- text: “Product support cleared the how-it-works placement only if viewers can see a Fold8 screen explicitly labeled Quick Share.”
- why: Fixture emitted nothing; extractor correctly requires the Quick Share-labeled screen for both ads.

### creative_requirement · case_457 · different params
- fixture: `['{"ad_ids": ["ad_71"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_189"]}', '{"ad_ids": ["ad_167"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_189"]}']`
- extractor: `['{"ad_ids": ["ad_71", "ad_167"], "checks": [{"kind": "media_shows", "value": "the top 76% of its height"}, {"kind": "copy_contains", "value": "the supplied Nashik caption"}, {"kind": "media_excludes", "value": "another store address"}], "kind": "creative_requirement", "scope_ids": ["scope_189"]}']`
- verdict: **equivalent**
- text: “the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged”
- why: Both require the top-76% crop with the supplied caption and exclude another store address for ad_71/ad_167 in scope_189.

### creative_requirement · case_513 · different params
- fixture: `['{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "The current pickup card must show both matcha presentations together, including the green-topped cup"}, {"kind": "media_shows", "value": "Single-serve oolong artwork is excluded from this placement"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}', '{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "The current pickup card must show both matcha presentations together, including the green-topped cup"}, {"kind": "media_shows", "value": "Single-serve oolong artwork is excluded from this placement"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}']`
- extractor: `['{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "both matcha presentations together, including the green-topped cup"}, {"kind": "media_excludes", "value": "Single-serve oolong artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}', '{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "both matcha presentations together, including the green-topped cup"}, {"kind": "media_excludes", "value": "Single-serve oolong artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}']`
- verdict: **equivalent**
- text: “The current pickup card must show both matcha presentations together, including the green-topped cup. Single-serve oolong artwork is excluded from this placement.”
- why: Same ads, scope, required matcha presentation and oolong exclusion.

### creative_requirement · case_52 · different params
- fixture: `['{"ad_ids": ["ad_71"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}', '{"ad_ids": ["ad_167"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}']`
- extractor: `['{"ad_ids": ["ad_71"], "checks": [{"kind": "media_shows", "value": "top 76% of its height"}, {"kind": "media_excludes", "value": "another store address"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}', '{"ad_ids": ["ad_167"], "checks": [{"kind": "media_shows", "value": "top 76% of its height"}, {"kind": "media_excludes", "value": "another store address"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}']`
- verdict: **equivalent**
- text: “For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height”
- why: Same ads/scope; both require the top-76% render and exclude another store address (fixture just files the exclusion sentence under media_shows).

### creative_requirement · case_536 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_204", "ad_205"], "checks": [{"kind": "media_shows", "value": "purple Payment Links title card"}, {"kind": "media_excludes", "value": "checkout capture"}], "kind": "creative_requirement", "scope_ids": ["scope_1333"]}']`
- verdict: **fixture_wrong**
- text: “The reminder placement requires the purple Payment Links title card to be readable. A checkout capture cannot fill this slot.”
- why: Fixture emitted nothing; extractor correctly requires the title card and excludes the checkout capture, and ignores the destination note.

### creative_requirement · case_570 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_12", "ad_13"], "checks": [{"kind": "copy_contains", "value": "the pickup-time promise"}, {"kind": "cta_equals", "value": "Install Now"}, {"kind": "media_excludes", "value": "attached image or video"}], "kind": "creative_requirement", "scope_ids": ["scope_1335"]}']`
- span: “Confirm which current version meets the signed placement note, even if the other version has more creative evidence.”
- verdict: **fixture_wrong**
- text: “Show the pickup-time promise in copy with Install Now and send no attached image or video.”
- why: Fixture emits nothing; the extractor captured the copy, Install Now CTA and no-media requirements.

### creative_requirement · case_572 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "first sandbox publish walkthrough copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "first sandbox publish walkthrough copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the draft-to-publish step appear before the high-level benefit? Placement approval requires the shipped creative to use first sandbox publish walkthrough copy.”
- verdict: **fixture_wrong**
- text: “Placement approval requires the shipped creative to use first sandbox publish walkthrough copy.”
- why: The requirement is explicitly copy; extractor's copy_contains is the right check kind, fixture used media_shows for the same value.

### creative_requirement · case_579 · different params
- fixture: `['{"ad_ids": ["ad_211"], "checks": [{"kind": "media_shows", "value": "The sponsor has cleared only the financial-services PDF and its matching cover"}, {"kind": "media_shows", "value": "Keep the edition name visible in the delivered artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1342"]}', '{"ad_ids": ["ad_210"], "checks": [{"kind": "media_shows", "value": "The sponsor has cleared only the financial-services PDF and its matching cover"}, {"kind": "media_shows", "value": "Keep the edition name visible in the delivered artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1342"]}']`
- extractor: `['{"ad_ids": ["ad_210", "ad_211"], "checks": [{"kind": "media_shows", "value": "the edition name"}], "kind": "creative_requirement", "scope_ids": ["scope_1342"]}']`
- verdict: **model_wrong**
- text: “The sponsor has cleared only the financial-services PDF and its matching cover.”
- why: Extractor kept only 'the edition name' and dropped the financial-services-only requirement that decides which cover passes.

### creative_requirement · case_595 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Panchvati, Nashik parlour wording and storefront creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "Panchvati, Nashik parlour wording"}, {"kind": "media_shows", "value": "storefront creative"}], "kind": "creative_requirement", "scope_ids": ["scope_1355"]}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would showing the correct parlour name first reduce location errors? Placement approval requires the shipped creative to use Panchvati, Nashik parlour wording and storefront creative.”
- verdict: **ambiguous**
- text: “Placement approval requires the shipped creative to use Panchvati, Nashik parlour wording and storefront creative.”
- why: The text does not say whether the parlour wording lives in the caption (extractor) or the visible creative (fixture); the scope difference is minor.

### creative_requirement · case_599 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "calendar-first text proof with no checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "calendar-first text proof"}, {"kind": "copy_excludes", "value": "checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the instruction point to the preview and both publishing statuses? Placement approval requires the shipped creative to use calendar-first text proof with no checklist.”
- verdict: **ambiguous**
- text: “Placement approval requires the shipped creative to use calendar-first text proof with no checklist.”
- why: 'Text proof' and 'checklist' could be caption copy or on-image elements; extractor used copy_contains/copy_excludes, fixture a single media_shows of the phrase.

### creative_requirement · case_612 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_196"], "checks": [{"kind": "media_shows", "value": "starting monthly price and four-line qualifier"}], "kind": "creative_requirement", "scope_ids": ["scope_1371"]}', '{"ad_ids": ["ad_197"], "checks": [{"kind": "media_shows", "value": "starting monthly price and four-line qualifier"}], "kind": "creative_requirement", "scope_ids": ["scope_1371"]}']`
- verdict: **fixture_wrong**
- text: “The current price-led slot is cleared only if the starting monthly price and four-line qualifier are both legible on screen.”
- why: Fixture emitted nothing; extractor correctly requires the monthly price and four-line qualifier on screen.

### creative_requirement · case_614 · different params
- fixture: `['{"ad_ids": ["ad_21"], "checks": [{"kind": "media_shows", "value": "Keep both the physical Postal Service sign and the presenter\\u2019s purple gift message board visible in the cut"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}', '{"ad_ids": ["ad_23"], "checks": [{"kind": "media_shows", "value": "Keep both the physical Postal Service sign and the presenter\\u2019s purple gift message board visible in the cut"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}']`
- extractor: `['{"ad_ids": ["ad_21", "ad_23"], "checks": [{"kind": "media_shows", "value": "the physical Postal Service sign and the presenter\'s purple gift message board"}, {"kind": "media_excludes", "value": "the animated-only card"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}']`
- verdict: **equivalent**
- text: “Keep both the physical Postal Service sign and the presenter’s purple gift message board visible in the cut.”
- why: Same ads and requirement; the added animated-only exclusion is stated in the same limit.

### creative_requirement · case_625 · different params
- fixture: `['{"ad_ids": ["ad_76"], "checks": [{"kind": "media_shows", "value": "This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in the artwork itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1375"]}', '{"ad_ids": ["ad_75"], "checks": [{"kind": "media_shows", "value": "This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in the artwork itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1375"]}']`
- extractor: `['{"ad_ids": ["ad_76", "ad_75"], "checks": [{"kind": "cta_equals", "value": "Book Now"}, {"kind": "media_shows", "value": "the exact E-Tech Electric trim in the artwork itself"}, {"kind": "copy_contains", "value": "the participating-dealer invitation"}], "kind": "creative_requirement", "scope_ids": ["scope_1375"]}']`
- verdict: **fixture_wrong**
- text: “Keep the participating-dealer invitation.”
- why: Fixture missed the participating-dealer invitation requirement; the extractor captures it along with the Book Now CTA and the in-artwork trim check, which are all stated.

### creative_requirement · case_627 · different params
- fixture: `['{"ad_ids": ["ad_202"], "checks": [{"kind": "media_shows", "value": "The output-verification slot requires the generated draft with its Highlights section visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1377"]}', '{"ad_ids": ["ad_203"], "checks": [{"kind": "media_shows", "value": "The output-verification slot requires the generated draft with its Highlights section visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1377"]}']`
- extractor: `['{"ad_ids": ["ad_202", "ad_203"], "checks": [{"kind": "media_shows", "value": "the generated draft with its Highlights section visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1377"]}']`
- verdict: **equivalent**
- text: “The output-verification slot requires the generated draft with its Highlights section visible.”
- why: Same ads and identical requirement.

### creative_requirement · case_638 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "shows the correct location or displays no other store address"}], "kind": "creative_requirement", "scope_ids": ["scope_1453"]}', '{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "the top 76% of the image"}], "kind": "creative_requirement", "scope_ids": ["scope_1453"]}']`
- span: “A rollout ad can use confirmed Panchvati copy with a creative that shows the correct location or displays no other store address.”
- verdict: **model_wrong**
- text: “The creative team can ship a signed placement crop before the deadline: display only the top 76% of the image, and keep the copy and CTA unchanged.”
- why: The crop is an optional route ('can ship'), but the extractor made 'top 76% of the image' a mandatory check, which would exclude a full-image ad that shows no other store address.

### creative_requirement · case_639 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "media_excludes", "value": "alternate artwork, crop, or text-only version"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “No alternate artwork, crop, or text-only version is approved for this flight.”
- verdict: **model_wrong**
- text: “A rollout ad can use confirmed Panchvati copy with a creative that shows the correct location or displays no other store address.”
- why: Extractor missed the address requirement and instead built an exclude check from the approved-asset boilerplate (with no scope); the fixture is also empty, but the extractor's output is the wrong rule.

### creative_requirement · case_64 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "views-without-conversions creative and copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "views-without-conversions"}, {"kind": "copy_contains", "value": "views-without-conversions"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the draft-to-publish step appear before the high-level benefit? Placement approval requires the shipped creative to use views-without-conversions creative and copy.”
- verdict: **equivalent**
- text: “Placement approval requires the shipped creative to use views-without-conversions creative and copy.”
- why: Extractor splits the same creative-and-copy requirement into media and copy checks over the same all-ad scope.

### creative_requirement · case_71 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_200", "ad_201"], "checks": [{"kind": "media_shows", "value": "forward-facing outdoor running footage"}, {"kind": "copy_contains", "value": "training caption"}, {"kind": "media_excludes", "value": "fit-only side profile"}], "kind": "creative_requirement", "scope_ids": ["scope_1094"]}']`
- verdict: **fixture_wrong**
- text: “The training-story slot needs the forward-facing outdoor running footage with the training caption. A fit-only side profile does not satisfy this placement.”
- why: Fixture emitted nothing; extractor correctly requires the forward-facing running footage and training caption and excludes the side profile for both ads.

### creative_requirement · case_75 · different params
- fixture: `['{"ad_ids": ["ad_54"], "checks": [{"kind": "media_shows", "value": "Artwork must show a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}', '{"ad_ids": ["ad_55"], "checks": [{"kind": "media_shows", "value": "Artwork must show a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}']`
- extractor: `['{"ad_ids": ["ad_54"], "checks": [{"kind": "media_shows", "value": "a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}', '{"ad_ids": ["ad_55"], "checks": [{"kind": "media_shows", "value": "a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}']`
- verdict: **equivalent**
- text: “Artwork must show a team, project or key-level ownership breakdown. Keep the low-commitment Learn More action.”
- why: Same ads, scope, media check and Learn More CTA on both sides.

### creative_requirement · case_78 · different params
- fixture: `['{"ad_ids": ["ad_219"], "checks": [{"kind": "media_shows", "value": "The white SKU display is the only approved presentation for this placement"}, {"kind": "media_shows", "value": "The still must visibly show a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}', '{"ad_ids": ["ad_218"], "checks": [{"kind": "media_shows", "value": "The white SKU display is the only approved presentation for this placement"}, {"kind": "media_shows", "value": "The still must visibly show a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}']`
- extractor: `['{"ad_ids": ["ad_218", "ad_219"], "checks": [{"kind": "media_shows", "value": "white SKU display"}, {"kind": "media_shows", "value": "a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}']`
- verdict: **equivalent**
- text: “The white SKU display is the only approved presentation for this placement. The still must visibly show a light upper and contrasting Swoosh.”
- why: Same two ads and same white-SKU / light-upper-Swoosh checks; only the format differs.

### creative_requirement · case_86 · different params
- fixture: `['{"ad_ids": ["ad_208"], "checks": [{"kind": "media_shows", "value": "The commuter-story placement must introduce the bar with the train rider visibly holding it"}, {"kind": "media_shows", "value": "An isolated pack shot cannot fill this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}', '{"ad_ids": ["ad_209"], "checks": [{"kind": "media_shows", "value": "The commuter-story placement must introduce the bar with the train rider visibly holding it"}, {"kind": "media_shows", "value": "An isolated pack shot cannot fill this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}']`
- extractor: `['{"ad_ids": ["ad_208", "ad_209"], "checks": [{"kind": "media_shows", "value": "the train rider visibly holding it"}, {"kind": "media_excludes", "value": "isolated pack shot"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}']`
- verdict: **equivalent**
- text: “The commuter-story placement must introduce the bar with the train rider visibly holding it. An isolated pack shot cannot fill this reservation.”
- why: Same ads and requirements; extractor's phrase extraction and media_excludes polarity match the fixture's sentences.

### creative_requirement · case_93 · different params
- fixture: `['{"ad_ids": ["ad_214"], "checks": [{"kind": "media_shows", "value": "A silver-device front-and-back render is not approved for this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}', '{"ad_ids": ["ad_215"], "checks": [{"kind": "media_shows", "value": "A silver-device front-and-back render is not approved for this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "existing iPhone render"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}', '{"ad_ids": ["ad_214"], "checks": [{"kind": "media_shows", "value": "dark device hero"}, {"kind": "media_excludes", "value": "silver-device front-and-back render"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}', '{"ad_ids": ["ad_215"], "checks": [{"kind": "media_shows", "value": "dark device hero"}, {"kind": "media_excludes", "value": "silver-device front-and-back render"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}']`
- verdict: **model_wrong**
- text: “The California trade-in placement needs one existing iPhone render.”
- why: Extractor added an extra scope-wide media_shows 'existing iPhone render' check from request boilerplate; its dark-hero check is right, but the fixture's silver exclusion already separates the ads, so the invented check is the bigger error.

### min_outcomes · case_114 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- verdict: **model_wrong**
- text: “Require at least 10 confirmed outcomes before funding an unproven option.”
- why: Explicit minimum stated; extractor produced none (its span was not verbatim request text).

### min_outcomes · case_129 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- verdict: **model_wrong**
- text: “Require at least 9 confirmed outcomes before funding an unproven option.”
- why: Explicit minimum stated; extractor produced none (its span was not verbatim request text).

### min_outcomes · case_621 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- verdict: **model_wrong**
- text: “Require at least 11 confirmed outcomes before funding an unproven option.”
- why: Explicit minimum stated; extractor produced none (pass A did not tag it).

### projected_options · case_442 · different params
- fixture: `['{"kind": "projected_options", "options": [{"label": "Seattle video", "legs": [{"ad_id": "ad_13", "outcomes": 12, "scope_id": "scope_293", "secondary_denominator": 20, "secondary_numerator": 3, "spend_usd": 60.0}]}, {"label": "Boston text", "legs": [{"ad_id": "ad_12", "outcomes": 8, "scope_id": "scope_294", "secondary_denominator": 20, "secondary_numerator": 1, "spend_usd": 60.0}]}, {"label": "Two-market bundle", "legs": [{"ad_id": "ad_13", "outcomes": 10, "scope_id": "scope_293", "secondary_denominator": 12, "secondary_numerator": 1, "spend_usd": 42.0}, {"ad_id": "ad_12", "outcomes": 7, "scope_id": "scope_294", "secondary_denominator": 18, "secondary_numerator": 1, "spend_usd": 58.0}]}], "overlaps": [["Two-market bundle", "Seattle video"], ["Two-market bundle", "Boston text"]], "per_leg_limit_pct": 12.0}']`
- extractor: `['{"kind": "projected_options", "options": [{"label": "Seattle video", "legs": [{"ad_id": "ad_13", "outcomes": 12, "scope_id": "scope_293", "secondary_denominator": 20, "secondary_numerator": 3, "spend_usd": 60.0}]}, {"label": "Boston text", "legs": [{"ad_id": "ad_12", "outcomes": 8, "scope_id": "scope_294", "secondary_denominator": 20, "secondary_numerator": 1, "spend_usd": 60.0}]}, {"label": "Two-market bundle", "legs": [{"ad_id": "ad_13", "outcomes": 10, "scope_id": "scope_293", "secondary_denominator": 12, "secondary_numerator": 1, "spend_usd": 42.0}, {"ad_id": "ad_12", "outcomes": 7, "scope_id": "scope_294", "secondary_denominator": 18, "secondary_numerator": 1, "spend_usd": 58.0}]}], "overlaps": [["Seattle video", "Two-market bundle"], ["Boston text", "Two-market bundle"]], "per_leg_limit_pct": 12.0}']`
- span: “The signed media plan offers three fixed booking options. Seattle video: spend $60 on ad_13 in Seattle for 12 qualifying orders from 20 installs with 3 expected uninstalls. Boston text: spend $60 on ad_12 in Boston for 8 qualifying orders from 20 installs with 1 expected uninstall. Two-market bundle: spend $42 on Seattle ad_13 for 10 qualifying orders and $58 on Boston ad_12 for 7. The bundle projects 1 uninstall from 12 Seattle installs and 1 from 18 Boston installs. Buy each option at most once. The bundle overlaps both standalone buys. The booking options and projected counts are fixed and cannot be prorated. Use the SQLite scope and current ad caps. Apply the 10% secondary limit to the rollout using its combined projected uninstall and install counts. There is also a 12% uninstall cap in every funded market.”
- verdict: **equivalent**
- text: “The bundle overlaps both standalone buys.”
- why: Same options, legs, counts and 12% per-leg limit; the only difference is the order of each overlap pair, which has no effect on money.

### source_precedence · case_164 · different params
- fixture: `['{"kind": "source_precedence", "over": "dashboard export", "prefer": "signed seven-day reconciliation"}']`
- extractor: `['{"kind": "source_precedence", "over": null, "prefer": "Signed seven-day reconciliation"}']`
- span: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots. A dashboard export marked operational can help explain demand.”
- verdict: **equivalent**
- text: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots.”
- why: Same preferred source (prefer is matched case-insensitively); 'over' is only a fallback when no report matches 'prefer'.

### source_precedence · case_323 · missed
- fixture: `['{"kind": "source_precedence", "over": "dashboard export", "prefer": "signed seven-day reconciliation"}']`
- extractor: `[]`
- span: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots. A dashboard export marked operational can help explain demand.”
- verdict: **model_wrong**
- text: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots.”
- why: Request states which signed source replaces earlier/dashboard counts; extractor produced no source_precedence.

### value_terms · case_145 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_92": 28.0, "ad_93": 18.0}}']`
- extractor: `['{"effective_on": "2026-09-24", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_92": 28.0, "ad_93": 18.0}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Signed account finance terms for this full $125 booking. Contribution is $28.00 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive. Use these terms for this reservation only.”
- why: Same per-ad values and incentive flag (split or carrying the cited record's own effective date, on or before the cutoff); no money difference.

### value_terms · case_282 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_33": 6.0, "ad_34": 9.4}}']`
- extractor: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_33": 6.0}}', '{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_34": 9.4}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Signed account finance terms for this full $150 booking. Contribution is $6.00 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive. Use these terms for this reservation only.”
- why: Same per-ad values and incentive flag (split or carrying the cited record's own effective date, on or before the cutoff); no money difference.

### value_terms · case_291 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 5.2, "ad_128": 7.55}}']`
- extractor: `['{"effective_on": "2026-05-06", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 5.2, "ad_128": 7.55}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- why: Same per-ad values and incentive flag; the extractor also carries the cited limit record's own effective date (on or before the cutoff), which the verifier now grounds in that record. No money difference.

### value_terms · case_343 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_81": 6.1, "ad_82": 9.4}}']`
- extractor: `['{"effective_on": "2026-07-02", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_81": 6.1, "ad_82": 9.4}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Signed account finance terms for this full $160 booking. Contribution is $6.10 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive. Use these terms for this reservation only.”
- why: Same per-ad values and incentive flag (split or carrying the cited record's own effective date, on or before the cutoff); no money difference.

### value_terms · case_346 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_92": 17.8, "ad_93": 27.85}}']`
- extractor: `['{"effective_on": "2026-09-24", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_92": 17.8, "ad_93": 27.85}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Signed account finance terms for this full $125 booking. Contribution is $17.80 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive. Use these terms for this reservation only.”
- why: Same per-ad values and incentive flag (split or carrying the cited record's own effective date, on or before the cutoff); no money difference.

### value_terms · case_470 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 5.85, "ad_102": 7.1}}']`
- extractor: `['{"effective_on": "2026-07-23", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 5.85}}', '{"effective_on": "2026-07-23", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_102": 7.1}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Signed account finance terms for this full $135 booking. Contribution is $5.85 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive. Use these terms for this reservation only.”
- why: Same per-ad values and incentive flag (split or carrying the cited record's own effective date, on or before the cutoff); no money difference.

### value_terms · case_518 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 8.15, "ad_128": 6.1}}']`
- extractor: `['{"effective_on": "2026-05-06", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 8.15, "ad_128": 6.1}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- why: Same per-ad values and incentive flag; the extractor also carries the cited limit record's own effective date (on or before the cutoff), which the verifier now grounds in that record. No money difference.

### value_terms · case_59 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 9.2, "ad_102": 6.3}}']`
- extractor: `['{"effective_on": "2026-07-23", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 9.2, "ad_102": 6.3}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Signed account finance terms for this full $135 booking. Contribution is $9.20 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive. Use these terms for this reservation only.”
- why: Same per-ad values and incentive flag (split or carrying the cited record's own effective date, on or before the cutoff); no money difference.

### value_terms · case_626 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_81": 11.6, "ad_82": 6.75}}']`
- extractor: `['{"effective_on": "2026-07-02", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_81": 11.6}}', '{"effective_on": "2026-07-02", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_82": 6.75}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Signed account finance terms for this full $160 booking. Contribution is $11.60 per qualifying order, after merchandise and fulfillment costs and before the per-order incentive. Use these terms for this reservation only.”
- why: Same per-ad values and incentive flag (split or carrying the cited record's own effective date, on or before the cutoff); no money difference.

