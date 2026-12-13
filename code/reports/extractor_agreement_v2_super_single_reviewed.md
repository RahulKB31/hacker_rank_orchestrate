# Extractor agreement (LLM extractor vs. test fixtures)

Run `extract-500-super-b6k`; 500 scored requests; extraction failures 0; cases with an untagged sentence 7. Extraction failures: none.
Agreement = cases where both sides produce the same applied constraints of that kind (after the verifier), over cases where either side produces one. Money-moving kinds exclude ['conditional_test', 'reference_evidence'].

| kind | money | cases | agree | agreement | missed | extra | different params |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| min_outcomes | yes | 53 | 39 | 73.6% | 1 | 13 | 0 |
| shared_cap | yes | 18 | 14 | 77.8% | 3 | 0 | 1 |
| whole_block | yes | 24 | 20 | 83.3% | 0 | 4 | 0 |
| conditional_test | no | 20 | 19 | 95.0% | 1 | 0 | 0 |
| creative_requirement | yes | 63 | 2 | 3.2% | 8 | 15 | 38 |
| reference_evidence | no | 58 | 56 | 96.6% | 1 | 1 | 0 |
| value_terms | yes | 16 | 12 | 75.0% | 1 | 0 | 3 |
| quality_floor | yes | 2 | 0 | 0.0% | 0 | 2 | 0 |
| source_precedence | yes | 2 | 0 | 0.0% | 1 | 0 | 1 |
| worst_case_rate | yes | 2 | 2 | 100.0% | 0 | 0 | 0 |
| projected_options | yes | 2 | 0 | 0.0% | 1 | 0 | 1 |

## Raw vs. corrected agreement (after review)

Each disagreement was reviewed against the request text and record text (quoted below). corrected = (agree + equivalent) / (cases − fixture_wrong): fixture errors leave the denominator, format-only differences (`equivalent`) count as agreement, `ambiguous` stays a disagreement.

| kind | money | cases | raw | model_wrong | fixture_wrong | ambiguous | equivalent | corrected |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| min_outcomes | yes | 53 | 73.6% | 14 | 0 | 0 | 0 | 73.6% ⚠ |
| shared_cap | yes | 18 | 77.8% | 4 | 0 | 0 | 0 | 77.8% ⚠ |
| whole_block | yes | 24 | 83.3% | 4 | 0 | 0 | 0 | 83.3% ⚠ |
| conditional_test | no | 20 | 95.0% | 1 | 0 | 0 | 0 | 95.0% |
| creative_requirement | yes | 63 | 3.2% | 29 | 17 | 3 | 12 | 30.4% ⚠ |
| reference_evidence | no | 58 | 96.6% | 2 | 0 | 0 | 0 | 96.6% |
| value_terms | yes | 16 | 75.0% | 1 | 0 | 0 | 3 | 93.8% |
| quality_floor | yes | 2 | 0.0% | 0 | 2 | 0 | 0 | n/a |
| source_precedence | yes | 2 | 0.0% | 1 | 0 | 0 | 1 | 50.0% ⚠ |
| worst_case_rate | yes | 2 | 100.0% | 0 | 0 | 0 | 0 | 100.0% |
| projected_options | yes | 2 | 0.0% | 1 | 0 | 0 | 1 | 50.0% ⚠ |

⚠ = money-moving kind below 90% corrected agreement.

## Usage

```
{
 "private/nvidia/nemotron-3.5-super-120b-a12b": {
  "calls": 501,
  "cached_calls": 0,
  "input_tokens": 1550388,
  "output_tokens": 2235849,
  "cache_read_input_tokens": 0,
  "cache_creation_input_tokens": 0,
  "cost_usd": 0.0,
  "latency_s": 15136.270000000017,
  "errors": 0,
  "cases": 500,
  "journal_hits": 1500
 }
}
```

## Every disagreement

Fixture = regex reference (test-only). Which side looks right is filled in by review.

### conditional_test · case_571 · missed
- fixture: `['{"ad_id": "ad_21", "condition": "settled_zero", "kind": "conditional_test"}']`
- extractor: `[]`
- span: “What can we commit now, and what should happen to the test? Account note: Recommend a follow-up creative test for ad_21 only if the current cohort has a settled count of zero.”
- verdict: **model_wrong**
- text: “Account note: Recommend a follow-up creative test for ad_21 only if the current cohort has a settled count of zero.”
- why: Fixture encodes the settled-zero conditional test for ad_21; extractor missed the explicit account note.

### creative_requirement · case_101 · different params
- fixture: `['{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "The participating shops can safely show the Da Hong Pao with Cap only"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}', '{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "The participating shops can safely show the Da Hong Pao with Cap only"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}']`
- extractor: `['{"ad_ids": ["ad_101", "ad_102"], "checks": [{"kind": "media_shows", "value": "a single served cocoa-topped cup"}, {"kind": "media_excludes", "value": "Two served drinks"}, {"kind": "media_excludes", "value": "any matcha hero"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}']`
- verdict: **fixture_wrong**
- text: “The participating shops can safely show the Da Hong Pao with Cap only. Use a single served cocoa-topped cup. An ingredient inset is fine. Two served drinks or any matcha hero are outside the placement.”
- why: Fixture captures only the product-identity sentence; extractor captures the single cocoa-topped cup plus both stated exclusions but omits the 'Da Hong Pao with Cap' identity, a smaller gap than fixture's three missed checks.

### creative_requirement · case_103 · different params
- fixture: `['{"ad_ids": ["ad_55"], "checks": [{"kind": "media_shows", "value": "The artwork must explicitly use provider and model as the dimensions for tracing AI spend"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}', '{"ad_ids": ["ad_54"], "checks": [{"kind": "media_shows", "value": "The artwork must explicitly use provider and model as the dimensions for tracing AI spend"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}']`
- extractor: `['{"ad_ids": ["ad_54", "ad_55"], "checks": [{"kind": "media_shows", "value": "provider and model"}, {"kind": "cta_equals", "value": "Request a demo"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}']`
- verdict: **fixture_wrong**
- text: “The reserved destination requires Request a demo.”
- why: Both require provider/model artwork; extractor also adds the explicitly required Request a demo CTA, which the fixture missed.

### creative_requirement · case_126 · different params
- fixture: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "The awareness slot requires the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "The awareness slot requires the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}']`
- extractor: `['{"ad_ids": ["ad_199", "ad_198"], "checks": [{"kind": "media_shows", "value": "the original group-chat problem"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}']`
- extractor candidates rejected: ["rejected: check value 'None' not stated in span/evidence"]
- verdict: **equivalent**
- text: “The awareness slot requires the original group-chat problem to be visible before introducing any build workflow.”
- why: Same ads/scope and the same group-chat-problem media requirement; extractor trims the ordering qualifier, a wording difference.

### creative_requirement · case_127 · missed
- fixture: `['{"ad_ids": ["ad_196"], "checks": [{"kind": "media_shows", "value": "Reserve only the unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}', '{"ad_ids": ["ad_197"], "checks": [{"kind": "media_shows", "value": "Reserve only the unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}']`
- extractor: `[]`
- verdict: **model_wrong**
- text: “Reserve only the unpriced bring-your-own-phone creative with the “Same phones” proposition visible.”
- why: Extractor emitted no creative_requirement; fixture correctly gates ad_196/ad_197 on the unpriced 'Same phones' creative.

### creative_requirement · case_157 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "first app order browsing wording and visual"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "first app order browsing"}, {"kind": "media_shows", "value": "first app order browsing"}], "kind": "creative_requirement", "scope_ids": ["scope_1141"]}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Does moving the first-order cue earlier reduce low-intent installs? Placement approval requires the shipped creative to use first app order browsing wording and visual.”
- verdict: **fixture_wrong**
- text: “Placement approval requires the shipped creative to use first app order browsing wording and visual.”
- why: Text requires wording and visual; extractor emits both copy_contains and media_shows while fixture emits only media_shows, though extractor's scope_1141 is not stated in the text and should be verified.

### creative_requirement · case_162 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_75", "ad_76"], "checks": [{"kind": "cta_equals", "value": "Learn More"}, {"kind": "copy_contains", "value": "how the exact electric trim fits a route"}], "kind": "creative_requirement", "scope_ids": ["scope_1146"]}']`
- span: “Use its signed creative and destination conditions to decide which existing unit to reserve.”
- verdict: **fixture_wrong**
- text: “The consideration page uses Learn More and needs the caption to ask how the exact electric trim fits a route.”
- why: Fixture emitted nothing; extractor correctly requires CTA Learn More and caption asking how the trim fits a route for ad_75/ad_76.

### creative_requirement · case_171 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "weekend retailer availability multipack video"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "weekend retailer availability multipack video"}], "kind": "creative_requirement", "scope_ids": ["scope_1151"]}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should retailer availability appear before the festive montage? Placement approval requires the shipped creative to use weekend retailer availability multipack video.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use weekend retailer availability multipack video.”
- why: A 'video' requirement is media; extractor used copy_contains (and added an unstated scope_1151), fixture correctly used media_shows.

### creative_requirement · case_188 · different params
- fixture: `['{"ad_ids": ["ad_34"], "checks": [{"kind": "media_shows", "value": "Show a real hand holding the dark-red case and keep the visible camera cutout"}], "kind": "creative_requirement", "scope_ids": ["scope_1156"]}', '{"ad_ids": ["ad_33"], "checks": [{"kind": "media_shows", "value": "Show a real hand holding the dark-red case and keep the visible camera cutout"}], "kind": "creative_requirement", "scope_ids": ["scope_1156"]}']`
- extractor: `['{"ad_ids": ["ad_34", "ad_33"], "checks": [{"kind": "media_shows", "value": "real hand holding the dark-red case"}, {"kind": "media_shows", "value": "visible camera cutout"}, {"kind": "media_excludes", "value": "cover showing multiple colorways"}], "kind": "creative_requirement", "scope_ids": ["scope_1156"]}']`
- verdict: **fixture_wrong**
- text: “Show a real hand holding the dark-red case and keep the visible camera cutout. The cover showing multiple colorways is not the accepted render.”
- why: Both require hand/dark-red case/camera cutout; extractor also encodes the stated multiple-colorways exclusion that the fixture omits.

### creative_requirement · case_192 · different params
- fixture: `['{"ad_ids": ["ad_200"], "checks": [{"kind": "media_shows", "value": "The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}', '{"ad_ids": ["ad_201"], "checks": [{"kind": "media_shows", "value": "The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}']`
- extractor: `['{"ad_ids": ["ad_200", "ad_201"], "checks": [{"kind": "media_shows", "value": "blue open-ear clip visible"}, {"kind": "media_shows", "value": "side-on view"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}']`
- verdict: **equivalent**
- text: “The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving.”
- why: Same ads/scope; extractor splits the sentence into side-on view and blue clip visible media checks, same requirement.

### creative_requirement · case_216 · different params
- fixture: `['{"ad_ids": ["ad_195"], "checks": [{"kind": "media_shows", "value": "The \\u201cSamsung presents\\u201d introduction must be visible in the served window"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}', '{"ad_ids": ["ad_194"], "checks": [{"kind": "media_shows", "value": "The \\u201cSamsung presents\\u201d introduction must be visible in the served window"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}']`
- extractor: `['{"ad_ids": ["ad_194", "ad_195"], "checks": [{"kind": "copy_contains", "value": "Samsung presents"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}']`
- extractor candidates rejected: ["rejected: check value 'Learn More' not stated in span/evidence"]
- verdict: **model_wrong**
- text: “The “Samsung presents” introduction must be visible in the served window.”
- why: The intro must be visible in the served footage (media); extractor used copy_contains on the caption, fixture correctly used media_shows.

### creative_requirement · case_228 · different params
- fixture: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "A window that shows only the prompt is insufficient"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "A window that shows only the prompt is insufficient"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}']`
- extractor: `['{"ad_ids": ["ad_199", "ad_198"], "checks": [{"kind": "media_shows", "value": "the populated weekly shift schedule"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}']`
- verdict: **fixture_wrong**
- text: “For the workflow-results slot, viewers must see the populated weekly shift schedule. A window that shows only the prompt is insufficient.”
- why: Fixture encoded only the 'insufficient' sentence as a media_shows check and missed the actual requirement; extractor requires the populated weekly shift schedule.

### creative_requirement · case_236 · different params
- fixture: `['{"ad_ids": ["ad_13"], "checks": [{"kind": "media_shows", "value": "Keep the app order-ahead message and show a working pickup-time choice in the video itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}', '{"ad_ids": ["ad_12"], "checks": [{"kind": "media_shows", "value": "Keep the app order-ahead message and show a working pickup-time choice in the video itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}']`
- extractor: `['{"ad_ids": ["ad_12", "ad_13"], "checks": [{"kind": "copy_contains", "value": "app order-ahead message"}, {"kind": "media_shows", "value": "working pickup-time choice"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}']`
- verdict: **ambiguous**
- text: “Keep the app order-ahead message and show a working pickup-time choice in the video itself. The caption and destination must stay unchanged.”
- why: Extractor treats the order-ahead message as copy and the pickup-time choice as media; fixture treats the whole sentence as media; text does not say where the message lives.

### creative_requirement · case_237 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_21", "ad_23"], "checks": [{"kind": "media_shows", "value": "the gift promise and the Cadbury Secret Santa search line"}, {"kind": "media_excludes", "value": "A live performer opening"}], "kind": "creative_requirement", "scope_ids": ["scope_1181"]}']`
- span: “We need a London Cadbury Secret Santa placement that works without sound.”
- verdict: **fixture_wrong**
- text: “During the first second, show the gift promise and the Cadbury Secret Santa search line. A live performer opening is outside this booking.”
- why: Fixture emitted nothing; extractor correctly requires gift promise/search line and excludes a live performer opening for ad_21/ad_23.

### creative_requirement · case_241 · different params
- fixture: `['{"ad_ids": ["ad_211"], "checks": [{"kind": "media_shows", "value": "The visible cover must be the general edition, with no \\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}', '{"ad_ids": ["ad_210"], "checks": [{"kind": "media_shows", "value": "The visible cover must be the general edition, with no \\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}']`
- extractor: `['{"ad_ids": ["ad_210", "ad_211"], "checks": [{"kind": "media_shows", "value": "general edition"}, {"kind": "media_excludes", "value": "for Financial Services"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}']`
- verdict: **equivalent**
- text: “The visible cover must be the general edition, with no “for Financial Services” label.”
- why: Same ads/scope; extractor splits into media_shows general edition and media_excludes the label, same requirement.

### creative_requirement · case_242 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "early-access drop wording and visual"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "early-access drop"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Does moving the first-order cue earlier reduce low-intent installs? Placement approval requires the shipped creative to use early-access drop wording and visual.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use early-access drop wording and visual.”
- why: Text requires wording and visual; extractor keeps only a truncated copy_contains and drops the visual, while the fixture's media value still carries the full 'wording and visual' phrase.

### creative_requirement · case_246 · different params
- fixture: `['{"ad_ids": ["ad_206"], "checks": [{"kind": "media_shows", "value": "The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}', '{"ad_ids": ["ad_207"], "checks": [{"kind": "media_shows", "value": "The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}']`
- extractor: `['{"ad_ids": ["ad_206", "ad_207"], "checks": [{"kind": "media_shows", "value": "green-sweater discussion shot with the laptop out of frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}']`
- verdict: **equivalent**
- text: “The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame.”
- why: Identical coverage and requirement; extractor trims the sentence to the element phrase.

### creative_requirement · case_249 · missed
- fixture: `['{"ad_ids": ["ad_192"], "checks": [{"kind": "media_shows", "value": "The played portion must fit the slot and show the order-ahead message"}], "kind": "creative_requirement", "scope_ids": ["scope_792"]}', '{"ad_ids": ["ad_193"], "checks": [{"kind": "media_shows", "value": "The played portion must fit the slot and show the order-ahead message"}], "kind": "creative_requirement", "scope_ids": ["scope_792"]}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- verdict: **model_wrong**
- text: “The played portion must fit the slot and show the order-ahead message.”
- why: Extractor's candidate was rejected (non-verbatim span) so nothing was emitted; fixture gates ad_192/ad_193 on the played-portion requirement.

### creative_requirement · case_257 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Battle Royale first-session explainer"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "Battle Royale first-session explainer"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would explaining the first session more plainly improve verified opens? Placement approval requires the shipped creative to use Battle Royale first-session explainer.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use Battle Royale first-session explainer.”
- why: An explainer creative is visual; extractor used copy_contains on the concept phrase, fixture used media_shows.

### creative_requirement · case_267 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "cost and capacity sizing guide message"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": ["ad_47"], "checks": [{"kind": "copy_contains", "value": "cost and capacity sizing guide message"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the sizing guide show its audience more explicitly? Placement approval requires the shipped creative to use cost and capacity sizing guide message.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use cost and capacity sizing guide message.”
- why: Extractor restricted the rule to ad_47 (no ad named in text) and switched to copy_contains; fixture applies media check to all ads.

### creative_requirement · case_268 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_202", "ad_203"], "checks": [{"kind": "media_shows", "value": "the actual automation setup dialog and its trigger fields"}, {"kind": "media_excludes", "value": "generated notes alone"}], "kind": "creative_requirement", "scope_ids": ["scope_1196"]}']`
- verdict: **fixture_wrong**
- text: “The onboarding slot needs the actual automation setup dialog and its trigger fields. Showing generated notes alone cannot fill it.”
- why: Fixture emitted nothing; extractor correctly requires the setup dialog with trigger fields and excludes notes-only footage.

### creative_requirement · case_276 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "AI factory build and infrastructure guide message"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "AI factory build"}, {"kind": "copy_contains", "value": "infrastructure guide"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the sizing guide show its audience more explicitly? Placement approval requires the shipped creative to use AI factory build and infrastructure guide message.”
- verdict: **ambiguous**
- text: “Placement approval requires the shipped creative to use AI factory build and infrastructure guide message.”
- why: A 'guide message' could be caption copy or on-creative messaging; extractor used two copy_contains fragments, fixture a media_shows of the whole phrase.

### creative_requirement · case_303 · different params
- fixture: `['{"ad_ids": ["ad_33"], "checks": [{"kind": "media_shows", "value": "Start on the card showing several case colors and keep a later dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}', '{"ad_ids": ["ad_34"], "checks": [{"kind": "media_shows", "value": "Start on the card showing several case colors and keep a later dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}']`
- extractor: `['{"ad_ids": ["ad_33", "ad_34"], "checks": [{"kind": "media_shows", "value": "several case colors"}, {"kind": "media_shows", "value": "dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}']`
- verdict: **equivalent**
- text: “Start on the card showing several case colors and keep a later dark-red in-hand frame.”
- why: Same ads/scope, both require several-colors card and dark-red in-hand frame; extractor drops the order qualifier (wording only).

### creative_requirement · case_304 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "QuietComfort Coastal Collection headphones creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "QuietComfort Coastal Collection headphones"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would putting actual sku availability before the collection message help? Placement approval requires the shipped creative to use QuietComfort Coastal Collection headphones creative.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use QuietComfort Coastal Collection headphones creative.”
- why: A required 'creative' is visual; extractor reduced it to copy_contains on the product name, which any caption naming the product passes.

### creative_requirement · case_305 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_212", "ad_213"], "checks": [{"kind": "media_excludes", "value": "demonstration-only tilt visual"}], "kind": "creative_requirement", "scope_ids": ["scope_1229"]}']`
- span: “Inspect the delivered safety artwork and apply the current trafficking note.”
- verdict: **fixture_wrong**
- text: “The model-check education slot needs the written anchoring safety headline and model-check caption. Do not ship the demonstration-only tilt visual in this slot.”
- why: Fixture emitted nothing; extractor encodes the tilt-visual exclusion but misses the required headline/caption, so it is partly right and still gates more correctly than nothing.

### creative_requirement · case_326 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "scheduled-post preview wording with checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: check value 'scheduled post preview' not stated in span/evidence"]
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the instruction point to the preview and both publishing statuses? Placement approval requires the shipped creative to use scheduled-post preview wording with checklist.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use scheduled-post preview wording with checklist.”
- why: Extractor's only candidate was rejected (value not verbatim) so nothing was emitted; fixture gates all ads on the scheduled-post preview with checklist.

### creative_requirement · case_376 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_204", "ad_205"], "checks": [{"kind": "copy_contains", "value": "test-mode"}], "kind": "creative_requirement", "scope_ids": ["scope_1263"]}']`
- verdict: **model_wrong**
- text: “The test-flow explainer slot needs a readable example checkout and a visible payment-method list. The destination and the reported qualifying event remain test-mode only.”
- why: Extractor missed the checkout/payment-method requirement and invented copy_contains 'test-mode' from the destination sentence; fixture emitted nothing, but the extractor's wrong check can exclude ads that meet the real requirement.

### creative_requirement · case_379 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_206", "ad_207"], "checks": [{"kind": "media_shows", "value": "presenter visibly at an open laptop"}, {"kind": "media_excludes", "value": "discussion-only framing"}], "kind": "creative_requirement", "scope_ids": ["scope_1268"]}']`
- span: “Check the portion viewers saw and the current production clearance.”
- verdict: **fixture_wrong**
- text: “The work-session slot needs the opening shot with the presenter visibly at an open laptop. The discussion-only framing is outside its clearance.”
- why: Fixture emitted nothing; extractor correctly requires the presenter at an open laptop and excludes discussion-only framing.

### creative_requirement · case_391 · different params
- fixture: `['{"ad_ids": ["ad_221"], "checks": [{"kind": "media_shows", "value": "The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}', '{"ad_ids": ["ad_220"], "checks": [{"kind": "media_shows", "value": "The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}']`
- extractor: `['{"ad_ids": ["ad_220", "ad_221"], "checks": [{"kind": "media_shows", "value": "shared meal table"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}']`
- verdict: **equivalent**
- text: “The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen.”
- why: Same ads/scope and the same shared-meal-table media requirement.

### creative_requirement · case_394 · different params
- fixture: `['{"ad_ids": ["ad_192"], "checks": [{"kind": "media_shows", "value": "Publisher clearance now requires a visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}', '{"ad_ids": ["ad_193"], "checks": [{"kind": "media_shows", "value": "Publisher clearance now requires a visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}']`
- extractor: `['{"ad_ids": ["ad_192", "ad_193"], "checks": [{"kind": "media_shows", "value": "visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}']`
- verdict: **equivalent**
- text: “Publisher clearance now requires a visible working pickup-time selector.”
- why: Same ads/scope and the same pickup-time selector requirement.

### creative_requirement · case_397 · different params
- fixture: `['{"ad_ids": ["ad_208"], "checks": [{"kind": "media_shows", "value": "The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}', '{"ad_ids": ["ad_209"], "checks": [{"kind": "media_shows", "value": "The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}']`
- extractor: `['{"ad_ids": ["ad_208", "ad_209"], "checks": [{"kind": "media_shows", "value": "legible Salted Caramel Creme wrapper in the opening second"}, {"kind": "media_excludes", "value": "lifestyle shot with an uncertain flavor label"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}']`
- verdict: **equivalent**
- text: “The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second. A lifestyle shot with an uncertain flavor label is insufficient.”
- why: Same ads/scope and the wrapper requirement; extractor's extra exclusion restates the stated 'insufficient' sentence and does not change who passes.

### creative_requirement · case_407 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Country Home play-focused creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": ["ad_51", "ad_53"], "checks": [{"kind": "copy_contains", "value": "Country Home"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would a delivery promise callout help late gift shoppers? Placement approval requires the shipped creative to use Country Home play-focused creative.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use Country Home play-focused creative.”
- why: Extractor restricted to ad_51/ad_53 (not named) and reduced a visual 'play-focused creative' to copy_contains 'Country Home'; fixture applies a media check to all ads.

### creative_requirement · case_409 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_212", "ad_213"], "checks": [{"kind": "media_shows", "value": "the tilted dresser and open drawers"}], "kind": "creative_requirement", "scope_ids": ["scope_1281"]}']`
- span: “Inspect the delivered safety artwork and apply the current trafficking note.”
- verdict: **fixture_wrong**
- text: “Demonstration inventory is available if the actual image shows the tilted dresser and open drawers.”
- why: Fixture emitted nothing; extractor correctly requires the tilted dresser and open drawers for ad_212/ad_213.

### creative_requirement · case_426 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "actual footage"}], "kind": "creative_requirement", "scope_ids": ["scope_297", "scope_298"]}']`
- span: “Use the actual footage and the latest signed timeline.”
- verdict: **model_wrong**
- text: “Use the actual footage and the latest signed timeline.”
- why: This is an instruction to the analyst, not a creative requirement; extractor invented media_shows 'actual footage' over two scopes, fixture correctly emitted nothing.

### creative_requirement · case_433 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_24"], "checks": [{"kind": "media_shows", "value": "general PDF"}], "kind": "creative_requirement", "scope_ids": ["scope_253"]}']`
- span: “Keep the general PDF and current CTA.”
- verdict: **model_wrong**
- text: “Keep the general PDF and current CTA.”
- why: This is a hold-fixed instruction for the A/B design, not a funding gate; extractor invented a media_shows 'general PDF' rule on ad_24, fixture correctly emitted nothing.

### creative_requirement · case_435 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_220", "ad_221"], "checks": [{"kind": "copy_contains", "value": "asset, caption, and CTA"}], "kind": "creative_requirement", "scope_ids": ["scope_1289"]}']`
- extractor candidates rejected: ["rejected: check value 'Shop Now' not stated in span/evidence"]
- span: “The Atlanta grocery account needs one approved first-basket creative.”
- verdict: **model_wrong**
- text: “The pantry-restock placement requires the solo kitchen-counter sequence. The family table version is booked separately and cannot substitute.”
- why: Extractor invented copy_contains 'asset, caption, and CTA' from boilerplate and missed the solo kitchen-counter requirement; fixture emitted nothing, and the extractor's bogus check would wrongly exclude ads.

### creative_requirement · case_451 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Cozy Cottage unboxing or gift-focused copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "Cozy Cottage"}], "kind": "creative_requirement", "scope_ids": ["scope_1294"]}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would a delivery promise callout help late gift shoppers? Placement approval requires the shipped creative to use Cozy Cottage unboxing or gift-focused copy.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use Cozy Cottage unboxing or gift-focused copy.”
- why: Extractor kept only copy_contains 'Cozy Cottage', dropping the 'unboxing or gift-focused' qualifier that separates ads, and added an unstated scope_1294; fixture keeps the full phrase.

### creative_requirement · case_452 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Parbhani participating parlour wording and storefront creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": ["ad_72"], "checks": [{"kind": "copy_contains", "value": "Parbhani participating parlour wording"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would showing the correct parlour name first reduce location errors? Placement approval requires the shipped creative to use Parbhani participating parlour wording and storefront creative.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use Parbhani participating parlour wording and storefront creative.”
- why: Extractor restricted to ad_72 (not named) and kept only the wording half as copy, dropping the storefront creative; fixture keeps the full phrase over all ads.

### creative_requirement · case_454 · different params
- fixture: `['{"ad_ids": ["ad_214"], "checks": [{"kind": "media_shows", "value": "Match the visible finish, not a color claimed only in copy"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}', '{"ad_ids": ["ad_215"], "checks": [{"kind": "media_shows", "value": "Match the visible finish, not a color claimed only in copy"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}']`
- extractor: `['{"ad_ids": ["ad_214", "ad_215"], "checks": [{"kind": "media_shows", "value": "light silver device hero"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}']`
- extractor candidates rejected: ["rejected: check value 'Check trade-in value' not stated in span/evidence"]
- verdict: **fixture_wrong**
- text: “The trade-in slot is cleared for the light silver device hero. Match the visible finish, not a color claimed only in copy.”
- why: Fixture encoded only the secondary 'match the visible finish' sentence; extractor captures the actual requirement, light silver device hero.

### creative_requirement · case_456 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_194", "ad_195"], "checks": [{"kind": "media_shows", "value": "Quick Share"}], "kind": "creative_requirement", "scope_ids": ["scope_1303"]}']`
- verdict: **fixture_wrong**
- text: “Product support cleared the how-it-works placement only if viewers can see a Fold8 screen explicitly labeled Quick Share.”
- why: Fixture emitted nothing; extractor correctly gates ad_194/ad_195 on a visible Quick Share screen.

### creative_requirement · case_457 · missed
- fixture: `['{"ad_ids": ["ad_71"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_189"]}', '{"ad_ids": ["ad_167"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_189"]}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: check value 'Learn more' not stated in span/evidence"]
- verdict: **model_wrong**
- text: “For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged.”
- why: Extractor emitted nothing (only a rejected CTA candidate); fixture gates ad_71/ad_167 on the 76% crop and address exclusion.

### creative_requirement · case_513 · missed
- fixture: `['{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "The current pickup card must show both matcha presentations together, including the green-topped cup"}, {"kind": "media_shows", "value": "Single-serve oolong artwork is excluded from this placement"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}', '{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "The current pickup card must show both matcha presentations together, including the green-topped cup"}, {"kind": "media_shows", "value": "Single-serve oolong artwork is excluded from this placement"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}']`
- extractor: `[]`
- verdict: **model_wrong**
- text: “The current pickup card must show both matcha presentations together, including the green-topped cup. Single-serve oolong artwork is excluded from this placement.”
- why: Extractor emitted nothing; fixture correctly gates ad_101/ad_102 on the two-matcha card and oolong exclusion.

### creative_requirement · case_516 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "AirPods Max 2 creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "AirPods Max 2"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should holiday pickup availability lead the ad? Placement approval requires the shipped creative to use AirPods Max 2 creative.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use AirPods Max 2 creative.”
- why: A required 'creative' is visual; extractor reduced it to copy_contains on the product name.

### creative_requirement · case_52 · different params
- fixture: `['{"ad_ids": ["ad_71"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}', '{"ad_ids": ["ad_167"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}']`
- extractor: `['{"ad_ids": ["ad_71", "ad_167"], "checks": [{"kind": "media_shows", "value": "top 76% of its height"}, {"kind": "media_excludes", "value": "another store address"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}']`
- verdict: **equivalent**
- text: “For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height”
- why: Both cover ad_71/ad_167 in scope_191 with the 76% crop requirement and the other-store-address exclusion; extractor groups ads and uses media_excludes, fixture uses whole sentences.

### creative_requirement · case_536 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_204", "ad_205"], "checks": [{"kind": "media_shows", "value": "purple Payment Links title card"}, {"kind": "media_excludes", "value": "checkout capture"}], "kind": "creative_requirement", "scope_ids": ["scope_1333"]}']`
- verdict: **fixture_wrong**
- text: “The reminder placement requires the purple Payment Links title card to be readable. A checkout capture cannot fill this slot.”
- why: Fixture emitted nothing; extractor correctly requires the purple title card and excludes a checkout capture.

### creative_requirement · case_572 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "first sandbox publish walkthrough copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "first sandbox publish walkthrough copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the draft-to-publish step appear before the high-level benefit? Placement approval requires the shipped creative to use first sandbox publish walkthrough copy.”
- verdict: **fixture_wrong**
- text: “Placement approval requires the shipped creative to use first sandbox publish walkthrough copy.”
- why: The requirement is explicitly copy; extractor's copy_contains is the right check kind, fixture used media_shows for the same value.

### creative_requirement · case_579 · missed
- fixture: `['{"ad_ids": ["ad_211"], "checks": [{"kind": "media_shows", "value": "The sponsor has cleared only the financial-services PDF and its matching cover"}, {"kind": "media_shows", "value": "Keep the edition name visible in the delivered artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1342"]}', '{"ad_ids": ["ad_210"], "checks": [{"kind": "media_shows", "value": "The sponsor has cleared only the financial-services PDF and its matching cover"}, {"kind": "media_shows", "value": "Keep the edition name visible in the delivered artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1342"]}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- verdict: **model_wrong**
- text: “The sponsor has cleared only the financial-services PDF and its matching cover. Keep the edition name visible in the delivered artwork.”
- why: Extractor's candidate was rejected (non-verbatim span) so nothing was emitted; fixture gates ad_210/ad_211 on the financial-services cover.

### creative_requirement · case_595 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Panchvati, Nashik parlour wording and storefront creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "Panchvati, Nashik"}], "kind": "creative_requirement", "scope_ids": ["scope_1355"]}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would showing the correct parlour name first reduce location errors? Placement approval requires the shipped creative to use Panchvati, Nashik parlour wording and storefront creative.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use Panchvati, Nashik parlour wording and storefront creative.”
- why: Extractor kept only copy_contains 'Panchvati, Nashik', dropping the storefront creative, and added an unstated scope_1355; fixture keeps the full phrase.

### creative_requirement · case_598 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "phone model"}], "kind": "creative_requirement", "scope_ids": ["scope_303", "scope_304"]}']`
- span: “DailyObjects wants buyers to check their phone model before picking a colour.”
- verdict: **model_wrong**
- text: “DailyObjects wants buyers to check their phone model before picking a colour.”
- why: This is an A/B test hypothesis, not a funding requirement; extractor invented copy_contains 'phone model' across two scopes, fixture correctly emitted nothing.

### creative_requirement · case_599 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "calendar-first text proof with no checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "calendar-first text proof"}, {"kind": "copy_excludes", "value": "checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the instruction point to the preview and both publishing statuses? Placement approval requires the shipped creative to use calendar-first text proof with no checklist.”
- verdict: **ambiguous**
- text: “Placement approval requires the shipped creative to use calendar-first text proof with no checklist.”
- why: 'Text proof' and 'checklist' could be caption copy or on-image elements; extractor used copy_contains/copy_excludes, fixture a single media_shows of the phrase.

### creative_requirement · case_61 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "football-season first-app-session explainer"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_contains", "value": "football-season first-app-session explainer"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would explaining the first session more plainly improve verified opens? Placement approval requires the shipped creative to use football-season first-app-session explainer.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use football-season first-app-session explainer.”
- why: Fixture requires the explainer in media; extractor made it a copy_contains on the concept phrase, though an 'explainer' creative (and 'keep visible') is visual, not caption text.

### creative_requirement · case_610 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Coastal Collection open-ear earbuds still"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": ["ad_123", "ad_124", "ad_125", "ad_126", "ad_182"], "checks": [{"kind": "media_shows", "value": "Coastal Collection open-ear earbuds"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would putting actual sku availability before the collection message help? Placement approval requires the shipped creative to use Coastal Collection open-ear earbuds still.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use Coastal Collection open-ear earbuds still.”
- why: Extractor restricted the rule to five unnamed ads (others escape it) and dropped 'still'; fixture applies the media check to all ads.

### creative_requirement · case_612 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_196", "ad_197"], "checks": [{"kind": "media_shows", "value": "starting monthly price"}, {"kind": "media_shows", "value": "four-line qualifier"}], "kind": "creative_requirement", "scope_ids": ["scope_1371"]}']`
- verdict: **fixture_wrong**
- text: “The current price-led slot is cleared only if the starting monthly price and four-line qualifier are both legible on screen.”
- why: Fixture emitted nothing; extractor correctly requires both on-screen elements for ad_196/ad_197.

### creative_requirement · case_614 · different params
- fixture: `['{"ad_ids": ["ad_21"], "checks": [{"kind": "media_shows", "value": "Keep both the physical Postal Service sign and the presenter\\u2019s purple gift message board visible in the cut"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}', '{"ad_ids": ["ad_23"], "checks": [{"kind": "media_shows", "value": "Keep both the physical Postal Service sign and the presenter\\u2019s purple gift message board visible in the cut"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}']`
- extractor: `['{"ad_ids": ["ad_21", "ad_23"], "checks": [{"kind": "media_shows", "value": "the physical Postal Service sign"}, {"kind": "media_shows", "value": "the presenter\\u2019s purple gift message board"}, {"kind": "media_excludes", "value": "animated-only card"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}']`
- verdict: **equivalent**
- text: “Keep both the physical Postal Service sign and the presenter’s purple gift message board visible in the cut. The animated-only card is not in this booking.”
- why: Same ads/scope and the same two visible elements; extractor's added exclusion restates a stated sentence and does not change outcomes materially.

### creative_requirement · case_625 · missed
- fixture: `['{"ad_ids": ["ad_76"], "checks": [{"kind": "media_shows", "value": "This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in the artwork itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1375"]}', '{"ad_ids": ["ad_75"], "checks": [{"kind": "media_shows", "value": "This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in the artwork itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1375"]}']`
- extractor: `[]`
- verdict: **model_wrong**
- text: “This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in the artwork itself.”
- why: Extractor emitted nothing; fixture gates ad_75/ad_76 on the E-Tech trim in the artwork (though it folds the Book Now CTA into the media sentence).

### creative_requirement · case_627 · missed
- fixture: `['{"ad_ids": ["ad_202"], "checks": [{"kind": "media_shows", "value": "The output-verification slot requires the generated draft with its Highlights section visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1377"]}', '{"ad_ids": ["ad_203"], "checks": [{"kind": "media_shows", "value": "The output-verification slot requires the generated draft with its Highlights section visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1377"]}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text', 'span is not verbatim request text', "rejected: check value 'Download' not stated in span/evidence"]
- verdict: **model_wrong**
- text: “The output-verification slot requires the generated draft with its Highlights section visible.”
- why: Extractor's candidates were rejected (non-verbatim spans, invented CTA) so nothing was emitted; fixture gates ad_202/ad_203 correctly.

### creative_requirement · case_638 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_excludes", "value": "other store address"}], "kind": "creative_requirement", "scope_ids": ["scope_1453"]}']`
- extractor candidates rejected: ["rejected: check value 'Learn more' not stated in span/evidence"]
- span: “displays no other store address”
- verdict: **model_wrong**
- text: “A rollout ad can use confirmed Panchvati copy with a creative that shows the correct location or displays no other store address.”
- why: Extractor used copy_excludes for an artwork address condition (should be media), missed the Panchvati copy requirement and added an unstated scope; fixture emitted nothing, also missing it, but the extractor's check gates nothing correctly either.

### creative_requirement · case_64 · different params
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "views-without-conversions creative and copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `['{"ad_ids": ["ad_132", "ad_134"], "checks": [{"kind": "copy_contains", "value": "views-without-conversions"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the draft-to-publish step appear before the high-level benefit? Placement approval requires the shipped creative to use views-without-conversions creative and copy.”
- verdict: **model_wrong**
- text: “Placement approval requires the shipped creative to use views-without-conversions creative and copy.”
- why: Extractor restricted the rule to ad_132/ad_134 (no ads named in text, so others escape the rule) and kept only a copy check, dropping the 'creative' half; fixture keeps the whole phrase across all ads.

### creative_requirement · case_75 · different params
- fixture: `['{"ad_ids": ["ad_54"], "checks": [{"kind": "media_shows", "value": "Artwork must show a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}', '{"ad_ids": ["ad_55"], "checks": [{"kind": "media_shows", "value": "Artwork must show a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}']`
- extractor: `['{"ad_ids": ["ad_54", "ad_55"], "checks": [{"kind": "media_shows", "value": "team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}']`
- verdict: **equivalent**
- text: “Artwork must show a team, project or key-level ownership breakdown. Keep the low-commitment Learn More action.”
- why: Same ads, scope, media_shows breakdown and cta_equals Learn More on both sides; only grouping and phrase trimming differ.

### creative_requirement · case_78 · different params
- fixture: `['{"ad_ids": ["ad_219"], "checks": [{"kind": "media_shows", "value": "The white SKU display is the only approved presentation for this placement"}, {"kind": "media_shows", "value": "The still must visibly show a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}', '{"ad_ids": ["ad_218"], "checks": [{"kind": "media_shows", "value": "The white SKU display is the only approved presentation for this placement"}, {"kind": "media_shows", "value": "The still must visibly show a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}']`
- extractor: `['{"ad_ids": ["ad_218", "ad_219"], "checks": [{"kind": "media_shows", "value": "a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}', '{"ad_ids": ["ad_218", "ad_219"], "checks": [{"kind": "media_shows", "value": "white SKU display"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}']`
- extractor candidates rejected: ["rejected: check value 'Shop Now' not stated in span/evidence", "rejected: check value 'Nike Air Monarch IV' not stated in span/evidence"]
- verdict: **equivalent**
- text: “The white SKU display is the only approved presentation for this placement. The still must visibly show a light upper and contrasting Swoosh.”
- why: Both require the white SKU display and the light upper/contrasting Swoosh for ad_218/ad_219 in scope_1104; extractor just split into two grouped constraints.

### creative_requirement · case_86 · different params
- fixture: `['{"ad_ids": ["ad_208"], "checks": [{"kind": "media_shows", "value": "The commuter-story placement must introduce the bar with the train rider visibly holding it"}, {"kind": "media_shows", "value": "An isolated pack shot cannot fill this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}', '{"ad_ids": ["ad_209"], "checks": [{"kind": "media_shows", "value": "The commuter-story placement must introduce the bar with the train rider visibly holding it"}, {"kind": "media_shows", "value": "An isolated pack shot cannot fill this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}']`
- extractor: `['{"ad_ids": ["ad_208", "ad_209"], "checks": [{"kind": "media_shows", "value": "the bar with the train rider visibly holding it"}, {"kind": "media_excludes", "value": "isolated pack shot"}, {"kind": "copy_contains", "value": "approved package"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}']`
- verdict: **model_wrong**
- text: “The commuter-story placement must introduce the bar with the train rider visibly holding it. An isolated pack shot cannot fill this reservation.”
- why: Extractor's media checks match, but it added copy_contains 'approved package' from boilerplate package text that is not a copy requirement and would exclude both ads.

### creative_requirement · case_93 · different params
- fixture: `['{"ad_ids": ["ad_214"], "checks": [{"kind": "media_shows", "value": "A silver-device front-and-back render is not approved for this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}', '{"ad_ids": ["ad_215"], "checks": [{"kind": "media_shows", "value": "A silver-device front-and-back render is not approved for this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}']`
- extractor: `['{"ad_ids": ["ad_214", "ad_215"], "checks": [{"kind": "media_shows", "value": "dark device hero"}, {"kind": "media_excludes", "value": "silver-device front-and-back render"}], "kind": "creative_requirement", "scope_ids": []}']`
- verdict: **fixture_wrong**
- text: “The dark device hero is the version cleared under this display inventory. A silver-device front-and-back render is not approved for this reservation.”
- why: Fixture only encodes the negative sentence (as media_shows) and misses the required dark device hero; extractor captures both, though it dropped scope_1108 (minor, ads are scoped there anyway).

### min_outcomes · case_127 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 4}']`
- span: “Credit one household after four eligible lines are active”
- verdict: **model_wrong**
- text: “Credit one household after four eligible lines are active and the required transfers finish within seven days of the ad click.”
- why: Extractor took 'four eligible lines' (part of what one outcome is) as a 4-outcome funding minimum; no minimum is stated.

### min_outcomes · case_140 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one first published project per builder after its URL and prescribed workflow are verified.”
- verdict: **model_wrong**
- text: “Count one first published project per builder after its URL and prescribed workflow are verified.”
- why: Extractor read the counting definition as min_outcomes n=1; no minimum is stated.

### min_outcomes · case_161 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one kept eligible Air Monarch IV order after the return window.”
- verdict: **model_wrong**
- text: “Count one kept eligible Air Monarch IV order after the return window.”
- why: Extractor read the counting definition as min_outcomes n=1; no minimum is stated.

### min_outcomes · case_208 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Credit one eligible household when four distinct lines are active and the required transfers are complete within seven days of the ad click.”
- verdict: **model_wrong**
- text: “Credit one eligible household when four distinct lines are active and the required transfers are complete within seven days of the ad click.”
- why: Extractor read the crediting definition as min_outcomes n=1; no minimum is stated.

### min_outcomes · case_246 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one first submitted review of the assigned agent change after it passes the starter tests.”
- verdict: **model_wrong**
- text: “Count one first submitted review of the assigned agent change after it passes the starter tests.”
- why: Extractor read the counting definition as min_outcomes n=1; no minimum is stated.

### min_outcomes · case_50 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 15}']`
- span: “Use the signed New York placement quote to price the test and decide whether both arms can report by January 31.”
- verdict: **model_wrong**
- text: “Each arm must book 15 distinct eligible recipients, with 34 available per arm in total and 18 assigned per arm per day.”
- why: Extractor read the test-arm recipient booking count as a 15-outcome funding minimum; no minimum confirmed-outcome rule is stated, fixture correctly has none.

### min_outcomes · case_565 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one first sandbox campaign that passes publication verification per eligible marketer.”
- verdict: **model_wrong**
- text: “Count one first sandbox campaign that passes publication verification per eligible marketer.”
- why: Extractor read the counting definition as min_outcomes n=1; no minimum is stated.

### min_outcomes · case_573 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one first published project per builder after its URL and prescribed workflow are verified.”
- verdict: **model_wrong**
- text: “Count one first published project per builder after its URL and prescribed workflow are verified.”
- why: Extractor read the counting definition as min_outcomes n=1; no minimum is stated.

### min_outcomes · case_588 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one paid and fulfilled eligible Air Monarch IV order once it is retained after the returns window.”
- verdict: **model_wrong**
- text: “Count one paid and fulfilled eligible Air Monarch IV order once it is retained after the returns window.”
- why: Extractor read the counting definition as min_outcomes n=1; no minimum is stated.

### min_outcomes · case_70 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- verdict: **model_wrong**
- text: “Require at least 8 confirmed outcomes before funding an unproven option.”
- why: Fixture encodes the explicit n=8 minimum; extractor missed it entirely.

### min_outcomes · case_78 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one paid and fulfilled eligible Air Monarch IV order once it is retained after the returns window.”
- verdict: **model_wrong**
- text: “Count one paid and fulfilled eligible Air Monarch IV order once it is retained after the returns window.”
- why: Extractor turned the outcome-counting definition ('count one ... order') into min_outcomes n=1; no minimum is stated, fixture correct.

### min_outcomes · case_82 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Credit one review per eligible developer once the assigned change passes the tests and they submit the review.”
- verdict: **model_wrong**
- text: “Credit one review per eligible developer once the assigned change passes the tests and they submit the review.”
- why: Extractor read the per-developer crediting definition as min_outcomes n=1; no funding minimum is stated.

### min_outcomes · case_88 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 15}']`
- verdict: **model_wrong**
- text: “Each arm must book 15 distinct eligible recipients, with 34 available per arm in total and 18 assigned per arm per day.”
- why: Extractor (with no span) turned the test-arm recipient requirement into a 15-outcome funding minimum; fixture correctly has none.

### min_outcomes · case_93 · extra
- fixture: `[]`
- extractor: `['{"kind": "min_outcomes", "n": 1}']`
- span: “Count one verified trade-in estimate for an eligible model and condition according to the request.”
- verdict: **model_wrong**
- text: “Count one verified trade-in estimate for an eligible model and condition according to the request.”
- why: Extractor read the counting definition as min_outcomes n=1; no minimum is stated.

### projected_options · case_293 · missed
- fixture: `['{"kind": "projected_options", "options": [{"label": "Seattle video", "legs": [{"ad_id": "ad_13", "outcomes": 12, "scope_id": "scope_291", "secondary_denominator": 20, "secondary_numerator": 3, "spend_usd": 60.0}]}, {"label": "Boston text", "legs": [{"ad_id": "ad_12", "outcomes": 8, "scope_id": "scope_292", "secondary_denominator": 20, "secondary_numerator": 1, "spend_usd": 60.0}]}, {"label": "Two-market bundle", "legs": [{"ad_id": "ad_13", "outcomes": 10, "scope_id": "scope_291", "secondary_denominator": 12, "secondary_numerator": 1, "spend_usd": 42.0}, {"ad_id": "ad_12", "outcomes": 7, "scope_id": "scope_292", "secondary_denominator": 18, "secondary_numerator": 1, "spend_usd": 58.0}]}], "overlaps": [["Two-market bundle", "Seattle video"], ["Two-market bundle", "Boston text"]], "per_leg_limit_pct": null}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: option 'Seattle video' not named in span"]
- span: “The signed media plan offers three fixed booking options. Seattle video: spend $60 on ad_13 in Seattle for 12 qualifying orders from 20 installs with 3 expected uninstalls. Boston text: spend $60 on ad_12 in Boston for 8 qualifying orders from 20 installs with 1 expected uninstall. Two-market bundle: spend $42 on Seattle ad_13 for 10 qualifying orders and $58 on Boston ad_12 for 7. The bundle projects 1 uninstall from 12 Seattle installs and 1 from 18 Boston installs. Buy each option at most once. The bundle overlaps both standalone buys. The booking options and projected counts are fixed and cannot be prorated.”
- verdict: **model_wrong**
- text: “The signed media plan offers three fixed booking options. Seattle video: spend $60 on ad_13 in Seattle for 12 qualifying orders from 20 installs with 3 expected uninstalls.”
- why: Fixture encodes the three fixed options; extractor's candidate was rejected because its span did not contain the option labels (span too short), so the options were lost.

### projected_options · case_442 · different params
- fixture: `['{"kind": "projected_options", "options": [{"label": "Seattle video", "legs": [{"ad_id": "ad_13", "outcomes": 12, "scope_id": "scope_293", "secondary_denominator": 20, "secondary_numerator": 3, "spend_usd": 60.0}]}, {"label": "Boston text", "legs": [{"ad_id": "ad_12", "outcomes": 8, "scope_id": "scope_294", "secondary_denominator": 20, "secondary_numerator": 1, "spend_usd": 60.0}]}, {"label": "Two-market bundle", "legs": [{"ad_id": "ad_13", "outcomes": 10, "scope_id": "scope_293", "secondary_denominator": 12, "secondary_numerator": 1, "spend_usd": 42.0}, {"ad_id": "ad_12", "outcomes": 7, "scope_id": "scope_294", "secondary_denominator": 18, "secondary_numerator": 1, "spend_usd": 58.0}]}], "overlaps": [["Two-market bundle", "Seattle video"], ["Two-market bundle", "Boston text"]], "per_leg_limit_pct": 12.0}']`
- extractor: `['{"kind": "projected_options", "options": [{"label": "Seattle video", "legs": [{"ad_id": "ad_13", "outcomes": 12, "scope_id": "scope_293", "secondary_denominator": 20, "secondary_numerator": 3, "spend_usd": 60.0}]}, {"label": "Boston text", "legs": [{"ad_id": "ad_12", "outcomes": 8, "scope_id": "scope_294", "secondary_denominator": 20, "secondary_numerator": 1, "spend_usd": 60.0}]}, {"label": "Two-market bundle", "legs": [{"ad_id": "ad_13", "outcomes": 10, "scope_id": "scope_293", "secondary_denominator": 12, "secondary_numerator": 1, "spend_usd": 42.0}, {"ad_id": "ad_12", "outcomes": 7, "scope_id": "scope_294", "secondary_denominator": 18, "secondary_numerator": 1, "spend_usd": 58.0}]}], "overlaps": [["Seattle video", "Two-market bundle"], ["Boston text", "Two-market bundle"]], "per_leg_limit_pct": 12.0}']`
- span: “The signed media plan offers three fixed booking options. Seattle video: spend $60 on ad_13 in Seattle for 12 qualifying orders from 20 installs with 3 expected uninstalls. Boston text: spend $60 on ad_12 in Boston for 8 qualifying orders from 20 installs with 1 expected uninstall. Two-market bundle: spend $42 on Seattle ad_13 for 10 qualifying orders and $58 on Boston ad_12 for 7. The bundle projects 1 uninstall from 12 Seattle installs and 1 from 18 Boston installs. Buy each option at most once. The bundle overlaps both standalone buys. The booking options and projected counts are fixed and cannot be prorated. Use the SQLite scope and current ad caps. Apply the 10% secondary limit to the rollout using its combined projected uninstall and install counts. There is also a 12% uninstall cap in every funded market.”
- verdict: **equivalent**
- text: “The bundle overlaps both standalone buys.”
- why: Same options, legs, counts and 12% per-leg limit; the only difference is the order of each overlap pair, which has no effect on money.

### quality_floor · case_382 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 0.0, "metric": "live_mode_misrouting_rate", "operator": "<="}']`
- span: “Require zero live-mode misroutes in the separate live-mode routing review.”
- verdict: **fixture_wrong**
- text: “Require zero live-mode misroutes in the separate live-mode routing review. The first-attempt floor and the zero-misroute requirement apply separately.”
- why: Extractor adds a separate live_mode_misrouting_rate <= 0% floor, which the text states and which matches a real secondary metric; the fixture regex only captures the 'at least N%' floor and misses it.

### quality_floor · case_429 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 0.0, "metric": "live_mode_misrouting_rate", "operator": "<="}']`
- span: “Require zero live-mode misroutes in the separate live-mode routing review.”
- verdict: **fixture_wrong**
- text: “Require zero live-mode misroutes in the separate live-mode routing review. The first-attempt floor and the zero-misroute requirement apply separately.”
- why: Extractor adds the stated separate live_mode_misrouting_rate <= 0% floor; fixture misses it because its regex only matches the 'at least N%' floor.

### reference_evidence · case_164 · extra
- fixture: `[]`
- extractor: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_923"}']`
- span: “A dashboard export marked operational can help explain demand.”
- verdict: **model_wrong**
- text: “A dashboard export marked operational can help explain demand.”
- why: Extractor invented a reference source (delivery_923) from a sentence that names no delivery; request names no reference extract, fixture correct.

### reference_evidence · case_274 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2132"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for verified eligible kit requests? Use delivery_2132 as the reference extract for this review.”
- verdict: **model_wrong**
- text: “Use delivery_2132 as the reference extract for this review.”
- why: Fixture names delivery_2132 as the reference; extractor missed this explicit reference (no money effect, but a stated rule was dropped).

### shared_cap · case_332 · missed
- fixture: `['{"ad_ids": ["ad_46", "ad_47"], "amount_usd": 105.0, "effective_on": "2026-08-18", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['rejected: amount 105.0 not stated in span/evidence']
- span: “The shared cap covers ad_46 and ad_47 together. The shared cap published and effective on 2026-08-12 was $128. The shared cap published and effective on 2026-08-18 is $105.”
- verdict: **model_wrong**
- text: “The shared cap published and effective on 2026-08-18 is $105.”
- why: Fixture caps ad_46+ad_47 at the current $105 (2026-08-18); extractor's candidate was rejected because its span did not include the $105 sentence, so the cap was lost.

### shared_cap · case_416 · missed
- fixture: `['{"ad_ids": ["ad_107", "ad_108"], "amount_usd": 125.0, "effective_on": "2026-10-20", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['rejected: amount 125.0 not stated in span/evidence']
- span: “The shared cap covers ad_107 and ad_108 together. The shared cap published and effective on 2026-10-14 was $148. The shared cap published and effective on 2026-10-20 is $125.”
- verdict: **model_wrong**
- text: “The shared cap published and effective on 2026-10-20 is $125.”
- why: Fixture caps ad_107+ad_108 at the current $125; extractor's candidate was rejected because its span did not include the $125 sentence, so the cap was lost.

### shared_cap · case_500 · different params
- fixture: `['{"ad_ids": ["ad_139", "ad_140"], "amount_usd": 130.0, "effective_on": "2026-11-10", "kind": "shared_cap"}']`
- extractor: `['{"ad_ids": ["ad_139", "ad_140"], "amount_usd": 138.0, "effective_on": "2026-11-04", "kind": "shared_cap"}']`
- extractor candidates rejected: ['span is not verbatim request text']
- span: “The shared cap covers ad_139 and ad_140 together. The shared cap published and effective on 2026-11-04 was $138. The shared cap published and effective on 2026-11-10 is $130.”
- verdict: **model_wrong**
- text: “The shared cap published and effective on 2026-11-10 is $130.”
- why: Fixture uses the current $130 cap (2026-11-10); extractor chose the old $138 cap (2026-11-04), and its span was also rejected as not verbatim.

### shared_cap · case_515 · missed
- fixture: `['{"ad_ids": ["ad_72", "ad_71"], "amount_usd": 150.0, "effective_on": "2026-05-18", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['rejected: amount 150.0 not stated in span/evidence']
- span: “The shared cap covers ad_72 and ad_71 together. The shared cap published and effective on 2026-05-12 was $158. The shared cap published and effective on 2026-05-18 is $150.”
- verdict: **model_wrong**
- text: “The shared cap published and effective on 2026-05-18 is $150.”
- why: Fixture caps ad_72+ad_71 at the current $150; extractor's candidate was rejected because its span did not include the $150 sentence.

### source_precedence · case_164 · missed
- fixture: `['{"kind": "source_precedence", "over": "dashboard export", "prefer": "signed seven-day reconciliation"}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: no visible report is marked 'latest signed seven-day reconciliation'"]
- span: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots. A dashboard export marked operational can help explain demand.”
- verdict: **model_wrong**
- text: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots. A dashboard export marked operational can help explain demand.”
- why: Fixture prefers 'signed seven-day reconciliation' over 'dashboard export'; extractor's candidate used the phrase 'latest signed seven-day reconciliation', which matches no report's measurement definition, so it was rejected and the rule was lost.

### source_precedence · case_323 · different params
- fixture: `['{"kind": "source_precedence", "over": "dashboard export", "prefer": "signed seven-day reconciliation"}']`
- extractor: `['{"kind": "source_precedence", "over": null, "prefer": "Signed seven-day reconciliation"}']`
- span: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots. A dashboard export marked operational can help explain demand.”
- verdict: **equivalent**
- text: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots.”
- why: Both prefer 'signed seven-day reconciliation'; the extractor only omits over='dashboard export', which is used only as a fallback when no report matches the preferred phrase, so report selection is the same.

### value_terms · case_291 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 5.2, "ad_128": 7.55}}']`
- extractor: `['{"effective_on": "2026-05-06", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 5.2, "ad_128": 7.55}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- why: Same per-ad values and incentive flag; the extractor also carries the cited limit record's own effective date (on or before the cutoff), which the verifier now grounds in that record. No money difference.

### value_terms · case_470 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 5.85, "ad_102": 7.1}}']`
- extractor: `['{"effective_on": "2026-07-23", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 5.85, "ad_102": 7.1}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- why: Same per-ad values and incentive flag; the extractor also carries the cited limit record's own effective date (on or before the cutoff), which the verifier now grounds in that record. No money difference.

### value_terms · case_518 · different params
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 8.15, "ad_128": 6.1}}']`
- extractor: `['{"effective_on": "2026-05-06", "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 8.15, "ad_128": 6.1}}']`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- verdict: **equivalent**
- text: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- why: Same per-ad values and incentive flag; the extractor also carries the cited limit record's own effective date (on or before the cutoff), which the verifier now grounds in that record. No money difference.

### value_terms · case_532 · missed
- fixture: `['{"effective_on": "2026-12-15", "kind": "value_terms", "subtract_request_incentive": false, "values_usd": {"ad_09": 18.0, "ad_11": 25.0}}']`
- extractor: `[]`
- extractor candidates rejected: ['rejected: effective date not stated in span/evidence']
- span: “The signed contribution terms published and effective on 2026-12-15 are $18 per qualifying unit for ad_09 and $25 for ad_11.”
- verdict: **model_wrong**
- text: “The signed contribution terms published and effective on 2026-12-15 are $18 per qualifying unit for ad_09 and $25 for ad_11.”
- why: Fixture encodes $18/$25 effective 2026-12-15 as stated; extractor's candidate was rejected because the date was not in its span/evidence (wrong span or date), so the values were lost.

### whole_block · case_158 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_123", "evidence": null, "price_usd": 155.0, "scope_id": "scope_1387"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “We can run one more $155 block for Bose.”
- verdict: **model_wrong**
- text: “We can run one more $155 block for Bose.”
- why: Extractor invented an indivisible block and listed only ad_123 (excluding ad_124, which has the higher $25 value), which would force money to the worse ad; no block rule is stated, fixture correct.

### whole_block · case_36 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_09", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1379"}, {"ad_id": "ad_11", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1379"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “We can run one more $125 block for Target.”
- verdict: **model_wrong**
- text: “We can run one more $125 block for Target.”
- why: Extractor turned budget wording into an at-most-one indivisible block; no indivisible/at-most-one rule is stated in text or limit records and 'Which product should lead?' asks for ranking, so fixture's empty set is right.

### whole_block · case_532 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_09", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1441"}, {"ad_id": "ad_11", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1441"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “$125 block for Target”
- verdict: **model_wrong**
- text: “We can run one more $125 block for Target.”
- why: Extractor invented an at-most-one indivisible block from budget wording; no indivisibility rule is stated and the request asks which product should 'lead'.

### whole_block · case_569 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_50", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1444"}, {"ad_id": "ad_51", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1444"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “We can run one more $125 block for Barnes & Noble.”
- verdict: **model_wrong**
- text: “We can run one more $125 block for Barnes & Noble.”
- why: Extractor invented an at-most-one indivisible block from budget wording; no indivisibility rule appears in the text or limit records.

