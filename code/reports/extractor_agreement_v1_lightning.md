# Extractor agreement (LLM extractor vs. test fixtures)

Run `extract-500-nvidia`; 500 scored requests; extraction failures 13; cases with an untagged sentence 0. Extraction failures: case_61 (LLMError: structured output did not validate: 1 validation error for ExtractionOut
  Value error, params_json of the creative_requirement entry is not a JSON object string [type=value_error, , case_293 (LLMError: structured output did not validate: 1 validation error for ExtractionOut
  Value error, params_json of the quality_floor entry is not a JSON object string [type=value_error, input_, case_453 (LLMError: structured output did not validate: 1 validation error for ExtractionOut
  Value error, params_json of the quality_floor entry is not a JSON object string [type=value_error, input_, case_626 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_628 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_629 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_632 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_634 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_635 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_638 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_639 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_641 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)), case_643 (QuotaExhausted: extract: no model of the extraction route answered: nvidia/nemotron-3.5-lightning-30b-a3b: unavailable (repeated per-minute 429)).
Agreement = cases where both sides produce the same applied constraints of that kind (after the verifier), over cases where either side produces one. Money-moving kinds exclude ['conditional_test', 'reference_evidence'].

| kind | money | cases | agree | agreement | missed | extra | different params |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| min_outcomes | yes | 38 | 0 | 0.0% | 38 | 0 | 0 |
| shared_cap | yes | 18 | 0 | 0.0% | 18 | 0 | 0 |
| whole_block | yes | 29 | 12 | 41.4% | 6 | 10 | 1 |
| conditional_test | no | 21 | 16 | 76.2% | 4 | 1 | 0 |
| creative_requirement | yes | 49 | 0 | 0.0% | 47 | 2 | 0 |
| reference_evidence | no | 61 | 34 | 55.7% | 23 | 4 | 0 |
| value_terms | yes | 15 | 5 | 33.3% | 10 | 0 | 0 |
| quality_floor | yes | 6 | 0 | 0.0% | 0 | 6 | 0 |
| source_precedence | yes | 2 | 0 | 0.0% | 2 | 0 | 0 |
| worst_case_rate | yes | 1 | 0 | 0.0% | 1 | 0 | 0 |
| projected_options | yes | 1 | 0 | 0.0% | 1 | 0 | 0 |

## Usage

```
{
 "nvidia/nemotron-3.5-lightning-30b-a3b": {
  "calls": 734,
  "cached_calls": 0,
  "input_tokens": 518747,
  "output_tokens": 190800,
  "cache_read_input_tokens": 1127808,
  "cache_creation_input_tokens": 0,
  "cost_usd": 0.0,
  "latency_s": 2264.6700000000014,
  "errors": 200,
  "cases": 500
 }
}
```

## Every disagreement

Fixture = regex reference (test-only). Which side looks right is filled in by review.

### conditional_test · case_138 · extra
- fixture: `[]`
- extractor: `['{"ad_id": "ad_21", "condition": "settled_zero", "kind": "conditional_test"}']`
- span: “say whether both arms can settle by December 13”
- looks right: _review_

### conditional_test · case_210 · missed
- fixture: `['{"ad_id": "ad_135", "condition": "settled_zero", "kind": "conditional_test"}']`
- extractor: `[]`
- span: “What can we commit now, and what should happen to the test? Account note: Recommend a follow-up creative test for ad_135 only if the current cohort has a settled count of zero.”
- looks right: _review_

### conditional_test · case_235 · missed
- fixture: `['{"ad_id": "ad_54", "condition": "settled_zero", "kind": "conditional_test"}']`
- extractor: `[]`
- span: “What can we commit now, and what should happen to the test? Account note: Recommend a follow-up creative test for ad_54 only if the current cohort has a settled count of zero.”
- looks right: _review_

### conditional_test · case_482 · missed
- fixture: `['{"ad_id": "ad_102", "condition": "settled_zero", "kind": "conditional_test"}']`
- extractor: `[]`
- span: “What can we commit now, and what should happen to the test? Account note: Recommend a follow-up creative test for ad_102 only if the current cohort has a settled count of zero.”
- looks right: _review_

### conditional_test · case_571 · missed
- fixture: `['{"ad_id": "ad_21", "condition": "settled_zero", "kind": "conditional_test"}']`
- extractor: `[]`
- span: “What can we commit now, and what should happen to the test? Account note: Recommend a follow-up creative test for ad_21 only if the current cohort has a settled count of zero.”
- looks right: _review_

### creative_requirement · case_101 · missed
- fixture: `['{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "The participating shops can safely show the Da Hong Pao with Cap only"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}', '{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "The participating shops can safely show the Da Hong Pao with Cap only"}], "kind": "creative_requirement", "scope_ids": ["scope_1113"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_103 · missed
- fixture: `['{"ad_ids": ["ad_55"], "checks": [{"kind": "media_shows", "value": "The artwork must explicitly use provider and model as the dimensions for tracing AI spend"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}', '{"ad_ids": ["ad_54"], "checks": [{"kind": "media_shows", "value": "The artwork must explicitly use provider and model as the dimensions for tracing AI spend"}], "kind": "creative_requirement", "scope_ids": ["scope_1115"]}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- looks right: _review_

### creative_requirement · case_126 · missed
- fixture: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "The awareness slot requires the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "The awareness slot requires the original group-chat problem to be visible before introducing any build workflow"}], "kind": "creative_requirement", "scope_ids": ["scope_1120"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- looks right: _review_

### creative_requirement · case_127 · missed
- fixture: `['{"ad_ids": ["ad_196"], "checks": [{"kind": "media_shows", "value": "Reserve only the unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}', '{"ad_ids": ["ad_197"], "checks": [{"kind": "media_shows", "value": "Reserve only the unpriced bring-your-own-phone creative with the \\u201cSame phones\\u201d proposition visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1122"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- looks right: _review_

### creative_requirement · case_132 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Apple Watch close-up"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should holiday pickup availability lead the ad? Placement approval requires the shipped creative to use Apple Watch close-up.”
- looks right: _review_

### creative_requirement · case_133 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": ["ad_160", "ad_161", "ad_54", "ad_55", "ad_56", "ad_57"], "checks": [{"kind": "copy_contains", "value": "Token Spend Management"}], "kind": "creative_requirement", "scope_ids": ["scope_1130"]}']`
- span: “Count one attended Token Spend Management demo per qualifying company.”
- looks right: _review_

### creative_requirement · case_157 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "first app order browsing wording and visual"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Does moving the first-order cue earlier reduce low-intent installs? Placement approval requires the shipped creative to use first app order browsing wording and visual.”
- looks right: _review_

### creative_requirement · case_171 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "weekend retailer availability multipack video"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should retailer availability appear before the festive montage? Placement approval requires the shipped creative to use weekend retailer availability multipack video.”
- looks right: _review_

### creative_requirement · case_188 · missed
- fixture: `['{"ad_ids": ["ad_34"], "checks": [{"kind": "media_shows", "value": "Show a real hand holding the dark-red case and keep the visible camera cutout"}], "kind": "creative_requirement", "scope_ids": ["scope_1156"]}', '{"ad_ids": ["ad_33"], "checks": [{"kind": "media_shows", "value": "Show a real hand holding the dark-red case and keep the visible camera cutout"}], "kind": "creative_requirement", "scope_ids": ["scope_1156"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_192 · missed
- fixture: `['{"ad_ids": ["ad_200"], "checks": [{"kind": "media_shows", "value": "The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}', '{"ad_ids": ["ad_201"], "checks": [{"kind": "media_shows", "value": "The fit placement requires a side-on view that makes the position of the blue open-ear clip visible while the wearer is moving"}], "kind": "creative_requirement", "scope_ids": ["scope_1161"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- looks right: _review_

### creative_requirement · case_216 · missed
- fixture: `['{"ad_ids": ["ad_195"], "checks": [{"kind": "media_shows", "value": "The \\u201cSamsung presents\\u201d introduction must be visible in the served window"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}', '{"ad_ids": ["ad_194"], "checks": [{"kind": "media_shows", "value": "The \\u201cSamsung presents\\u201d introduction must be visible in the served window"}], "kind": "creative_requirement", "scope_ids": ["scope_1169"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- looks right: _review_

### creative_requirement · case_228 · missed
- fixture: `['{"ad_ids": ["ad_199"], "checks": [{"kind": "media_shows", "value": "A window that shows only the prompt is insufficient"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}', '{"ad_ids": ["ad_198"], "checks": [{"kind": "media_shows", "value": "A window that shows only the prompt is insufficient"}], "kind": "creative_requirement", "scope_ids": ["scope_1174"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_236 · missed
- fixture: `['{"ad_ids": ["ad_13"], "checks": [{"kind": "media_shows", "value": "Keep the app order-ahead message and show a working pickup-time choice in the video itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}', '{"ad_ids": ["ad_12"], "checks": [{"kind": "media_shows", "value": "Keep the app order-ahead message and show a working pickup-time choice in the video itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1179"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_241 · missed
- fixture: `['{"ad_ids": ["ad_211"], "checks": [{"kind": "media_shows", "value": "The visible cover must be the general edition, with no \\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}', '{"ad_ids": ["ad_210"], "checks": [{"kind": "media_shows", "value": "The visible cover must be the general edition, with no \\u201cfor Financial Services\\u201d label"}], "kind": "creative_requirement", "scope_ids": ["scope_1186"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_242 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "early-access drop wording and visual"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Does moving the first-order cue earlier reduce low-intent installs? Placement approval requires the shipped creative to use early-access drop wording and visual.”
- looks right: _review_

### creative_requirement · case_246 · missed
- fixture: `['{"ad_ids": ["ad_206"], "checks": [{"kind": "media_shows", "value": "The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}', '{"ad_ids": ["ad_207"], "checks": [{"kind": "media_shows", "value": "The dialogue teaser slot requires the green-sweater discussion shot with the laptop out of frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1190"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- looks right: _review_

### creative_requirement · case_249 · missed
- fixture: `['{"ad_ids": ["ad_192"], "checks": [{"kind": "media_shows", "value": "The played portion must fit the slot and show the order-ahead message"}], "kind": "creative_requirement", "scope_ids": ["scope_792"]}', '{"ad_ids": ["ad_193"], "checks": [{"kind": "media_shows", "value": "The played portion must fit the slot and show the order-ahead message"}], "kind": "creative_requirement", "scope_ids": ["scope_792"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_257 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Battle Royale first-session explainer"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would explaining the first session more plainly improve verified opens? Placement approval requires the shipped creative to use Battle Royale first-session explainer.”
- looks right: _review_

### creative_requirement · case_267 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "cost and capacity sizing guide message"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the sizing guide show its audience more explicitly? Placement approval requires the shipped creative to use cost and capacity sizing guide message.”
- looks right: _review_

### creative_requirement · case_276 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "AI factory build and infrastructure guide message"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the sizing guide show its audience more explicitly? Placement approval requires the shipped creative to use AI factory build and infrastructure guide message.”
- looks right: _review_

### creative_requirement · case_303 · missed
- fixture: `['{"ad_ids": ["ad_33"], "checks": [{"kind": "media_shows", "value": "Start on the card showing several case colors and keep a later dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}', '{"ad_ids": ["ad_34"], "checks": [{"kind": "media_shows", "value": "Start on the card showing several case colors and keep a later dark-red in-hand frame"}], "kind": "creative_requirement", "scope_ids": ["scope_1225"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_304 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "QuietComfort Coastal Collection headphones creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would putting actual sku availability before the collection message help? Placement approval requires the shipped creative to use QuietComfort Coastal Collection headphones creative.”
- looks right: _review_

### creative_requirement · case_308 · extra
- fixture: `[]`
- extractor: `['{"ad_ids": [], "checks": [{"kind": "copy_excludes", "value": "partial"}], "kind": "creative_requirement", "scope_ids": []}']`
- span: “No partial blocks.”
- looks right: _review_

### creative_requirement · case_326 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "scheduled-post preview wording with checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the instruction point to the preview and both publishing statuses? Placement approval requires the shipped creative to use scheduled-post preview wording with checklist.”
- looks right: _review_

### creative_requirement · case_391 · missed
- fixture: `['{"ad_ids": ["ad_221"], "checks": [{"kind": "media_shows", "value": "The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}', '{"ad_ids": ["ad_220"], "checks": [{"kind": "media_shows", "value": "The meal-planning placement is cleared only for a playback window with the shared meal table visibly on screen"}], "kind": "creative_requirement", "scope_ids": ["scope_1275"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_394 · missed
- fixture: `['{"ad_ids": ["ad_192"], "checks": [{"kind": "media_shows", "value": "Publisher clearance now requires a visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}', '{"ad_ids": ["ad_193"], "checks": [{"kind": "media_shows", "value": "Publisher clearance now requires a visible working pickup-time selector"}], "kind": "creative_requirement", "scope_ids": ["scope_896"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_397 · missed
- fixture: `['{"ad_ids": ["ad_208"], "checks": [{"kind": "media_shows", "value": "The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}', '{"ad_ids": ["ad_209"], "checks": [{"kind": "media_shows", "value": "The flavor-first retailer placement requires a legible Salted Caramel Creme wrapper in the opening second"}], "kind": "creative_requirement", "scope_ids": ["scope_1277"]}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- looks right: _review_

### creative_requirement · case_407 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Country Home play-focused creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would a delivery promise callout help late gift shoppers? Placement approval requires the shipped creative to use Country Home play-focused creative.”
- looks right: _review_

### creative_requirement · case_451 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Cozy Cottage unboxing or gift-focused copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would a delivery promise callout help late gift shoppers? Placement approval requires the shipped creative to use Cozy Cottage unboxing or gift-focused copy.”
- looks right: _review_

### creative_requirement · case_452 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Parbhani participating parlour wording and storefront creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would showing the correct parlour name first reduce location errors? Placement approval requires the shipped creative to use Parbhani participating parlour wording and storefront creative.”
- looks right: _review_

### creative_requirement · case_454 · missed
- fixture: `['{"ad_ids": ["ad_214"], "checks": [{"kind": "media_shows", "value": "Match the visible finish, not a color claimed only in copy"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}', '{"ad_ids": ["ad_215"], "checks": [{"kind": "media_shows", "value": "Match the visible finish, not a color claimed only in copy"}], "kind": "creative_requirement", "scope_ids": ["scope_1299"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_457 · missed
- fixture: `['{"ad_ids": ["ad_71"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_189"]}', '{"ad_ids": ["ad_167"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_189"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- looks right: _review_

### creative_requirement · case_513 · missed
- fixture: `['{"ad_ids": ["ad_101"], "checks": [{"kind": "media_shows", "value": "The current pickup card must show both matcha presentations together, including the green-topped cup"}, {"kind": "media_shows", "value": "Single-serve oolong artwork is excluded from this placement"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}', '{"ad_ids": ["ad_102"], "checks": [{"kind": "media_shows", "value": "The current pickup card must show both matcha presentations together, including the green-topped cup"}, {"kind": "media_shows", "value": "Single-serve oolong artwork is excluded from this placement"}], "kind": "creative_requirement", "scope_ids": ["scope_1323"]}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- looks right: _review_

### creative_requirement · case_516 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "AirPods Max 2 creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should holiday pickup availability lead the ad? Placement approval requires the shipped creative to use AirPods Max 2 creative.”
- looks right: _review_

### creative_requirement · case_52 · missed
- fixture: `['{"ad_ids": ["ad_71"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}', '{"ad_ids": ["ad_167"], "checks": [{"kind": "media_shows", "value": "For the next Nashik placement, the only cleared render of the common storefront photo is the top 76% of its height, with the supplied Nashik caption and CTA unchanged"}, {"kind": "media_shows", "value": "Artwork showing another store address is excluded"}], "kind": "creative_requirement", "scope_ids": ["scope_191"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_572 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "first sandbox publish walkthrough copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the draft-to-publish step appear before the high-level benefit? Placement approval requires the shipped creative to use first sandbox publish walkthrough copy.”
- looks right: _review_

### creative_requirement · case_579 · missed
- fixture: `['{"ad_ids": ["ad_211"], "checks": [{"kind": "media_shows", "value": "The sponsor has cleared only the financial-services PDF and its matching cover"}, {"kind": "media_shows", "value": "Keep the edition name visible in the delivered artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1342"]}', '{"ad_ids": ["ad_210"], "checks": [{"kind": "media_shows", "value": "The sponsor has cleared only the financial-services PDF and its matching cover"}, {"kind": "media_shows", "value": "Keep the edition name visible in the delivered artwork"}], "kind": "creative_requirement", "scope_ids": ["scope_1342"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_581 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "festive get-together multipack video"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should retailer availability appear before the festive montage? Placement approval requires the shipped creative to use festive get-together multipack video.”
- looks right: _review_

### creative_requirement · case_595 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Panchvati, Nashik parlour wording and storefront creative"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would showing the correct parlour name first reduce location errors? Placement approval requires the shipped creative to use Panchvati, Nashik parlour wording and storefront creative.”
- looks right: _review_

### creative_requirement · case_599 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "calendar-first text proof with no checklist"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the instruction point to the preview and both publishing statuses? Placement approval requires the shipped creative to use calendar-first text proof with no checklist.”
- looks right: _review_

### creative_requirement · case_610 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "Coastal Collection open-ear earbuds still"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Would putting actual sku availability before the collection message help? Placement approval requires the shipped creative to use Coastal Collection open-ear earbuds still.”
- looks right: _review_

### creative_requirement · case_614 · missed
- fixture: `['{"ad_ids": ["ad_21"], "checks": [{"kind": "media_shows", "value": "Keep both the physical Postal Service sign and the presenter\\u2019s purple gift message board visible in the cut"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}', '{"ad_ids": ["ad_23"], "checks": [{"kind": "media_shows", "value": "Keep both the physical Postal Service sign and the presenter\\u2019s purple gift message board visible in the cut"}], "kind": "creative_requirement", "scope_ids": ["scope_1373"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_625 · missed
- fixture: `['{"ad_ids": ["ad_76"], "checks": [{"kind": "media_shows", "value": "This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in the artwork itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1375"]}', '{"ad_ids": ["ad_75"], "checks": [{"kind": "media_shows", "value": "This direct-booking flight uses Book Now and must show the exact E-Tech Electric trim in the artwork itself"}], "kind": "creative_requirement", "scope_ids": ["scope_1375"]}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- looks right: _review_

### creative_requirement · case_627 · missed
- fixture: `['{"ad_ids": ["ad_202"], "checks": [{"kind": "media_shows", "value": "The output-verification slot requires the generated draft with its Highlights section visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1377"]}', '{"ad_ids": ["ad_203"], "checks": [{"kind": "media_shows", "value": "The output-verification slot requires the generated draft with its Highlights section visible"}], "kind": "creative_requirement", "scope_ids": ["scope_1377"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_64 · missed
- fixture: `['{"ad_ids": [], "checks": [{"kind": "media_shows", "value": "views-without-conversions creative and copy"}], "kind": "creative_requirement", "scope_ids": []}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Which existing ad can we fund under the placement review, and what exactly should we keep visible? Should the draft-to-publish step appear before the high-level benefit? Placement approval requires the shipped creative to use views-without-conversions creative and copy.”
- looks right: _review_

### creative_requirement · case_75 · missed
- fixture: `['{"ad_ids": ["ad_54"], "checks": [{"kind": "media_shows", "value": "Artwork must show a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}', '{"ad_ids": ["ad_55"], "checks": [{"kind": "media_shows", "value": "Artwork must show a team, project or key-level ownership breakdown"}, {"kind": "cta_equals", "value": "Learn More"}], "kind": "creative_requirement", "scope_ids": ["scope_1102"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- looks right: _review_

### creative_requirement · case_78 · missed
- fixture: `['{"ad_ids": ["ad_219"], "checks": [{"kind": "media_shows", "value": "The white SKU display is the only approved presentation for this placement"}, {"kind": "media_shows", "value": "The still must visibly show a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}', '{"ad_ids": ["ad_218"], "checks": [{"kind": "media_shows", "value": "The white SKU display is the only approved presentation for this placement"}, {"kind": "media_shows", "value": "The still must visibly show a light upper and contrasting Swoosh"}], "kind": "creative_requirement", "scope_ids": ["scope_1104"]}']`
- extractor: `[]`
- looks right: _review_

### creative_requirement · case_86 · missed
- fixture: `['{"ad_ids": ["ad_208"], "checks": [{"kind": "media_shows", "value": "The commuter-story placement must introduce the bar with the train rider visibly holding it"}, {"kind": "media_shows", "value": "An isolated pack shot cannot fill this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}', '{"ad_ids": ["ad_209"], "checks": [{"kind": "media_shows", "value": "The commuter-story placement must introduce the bar with the train rider visibly holding it"}, {"kind": "media_shows", "value": "An isolated pack shot cannot fill this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1106"]}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the creative_requirement schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- looks right: _review_

### creative_requirement · case_93 · missed
- fixture: `['{"ad_ids": ["ad_214"], "checks": [{"kind": "media_shows", "value": "A silver-device front-and-back render is not approved for this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}', '{"ad_ids": ["ad_215"], "checks": [{"kind": "media_shows", "value": "A silver-device front-and-back render is not approved for this reservation"}], "kind": "creative_requirement", "scope_ids": ["scope_1108"]}']`
- extractor: `[]`
- looks right: _review_

### min_outcomes · case_102 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_114 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_118 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_129 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_139 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_149 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_177 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_225 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_227 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_238 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_253 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_254 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_298 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_311 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_315 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_327 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_348 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_390 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_418 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_421 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_422 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_43 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_487 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_498 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_522 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_535 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_545 · missed
- fixture: `['{"kind": "min_outcomes", "n": 9}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 9 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_555 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_559 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_568 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_597 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_609 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_619 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_621 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_70 · missed
- fixture: `['{"kind": "min_outcomes", "n": 8}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 8 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_74 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_81 · missed
- fixture: `['{"kind": "min_outcomes", "n": 10}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 10 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### min_outcomes · case_87 · missed
- fixture: `['{"kind": "min_outcomes", "n": 11}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the min_outcomes schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “Require at least 11 confirmed outcomes before funding an unproven option.”
- looks right: _review_

### projected_options · case_442 · missed
- fixture: `['{"kind": "projected_options", "options": [{"label": "Seattle video", "legs": [{"ad_id": "ad_13", "outcomes": 12, "scope_id": "scope_293", "secondary_denominator": 20, "secondary_numerator": 3, "spend_usd": 60.0}]}, {"label": "Boston text", "legs": [{"ad_id": "ad_12", "outcomes": 8, "scope_id": "scope_294", "secondary_denominator": 20, "secondary_numerator": 1, "spend_usd": 60.0}]}, {"label": "Two-market bundle", "legs": [{"ad_id": "ad_13", "outcomes": 10, "scope_id": "scope_293", "secondary_denominator": 12, "secondary_numerator": 1, "spend_usd": 42.0}, {"ad_id": "ad_12", "outcomes": 7, "scope_id": "scope_294", "secondary_denominator": 18, "secondary_numerator": 1, "spend_usd": 58.0}]}], "overlaps": [["Two-market bundle", "Seattle video"], ["Two-market bundle", "Boston text"]], "per_leg_limit_pct": 12.0}']`
- extractor: `[]`
- span: “The signed media plan offers three fixed booking options. Seattle video: spend $60 on ad_13 in Seattle for 12 qualifying orders from 20 installs with 3 expected uninstalls. Boston text: spend $60 on ad_12 in Boston for 8 qualifying orders from 20 installs with 1 expected uninstall. Two-market bundle: spend $42 on Seattle ad_13 for 10 qualifying orders and $58 on Boston ad_12 for 7. The bundle projects 1 uninstall from 12 Seattle installs and 1 from 18 Boston installs. Buy each option at most once. The bundle overlaps both standalone buys. The booking options and projected counts are fixed and cannot be prorated. Use the SQLite scope and current ad caps. Apply the 10% secondary limit to the rollout using its combined projected uninstall and install counts. There is also a 12% uninstall cap in every funded market.”
- looks right: _review_

### quality_floor · case_147 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 20.0, "metric": "qualified_demo_no_show_rate", "operator": ">="}']`
- span: “caps the qualified demo no-show rate at 20%”
- looks right: _review_

### quality_floor · case_322 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 8.0, "metric": "paid_pickup_cancellation_rate", "operator": ">="}']`
- span: “caps the paid pickup cancellation rate at 8%”
- looks right: _review_

### quality_floor · case_360 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 8.0, "metric": "stock_related_cancellation_rate", "operator": ">="}']`
- span: “caps the stock-related cancellation rate at 8%”
- looks right: _review_

### quality_floor · case_38 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 8.0, "metric": "stock_related_cancellation_rate", "operator": ">="}']`
- span: “caps the stock-related cancellation rate at 8%”
- looks right: _review_

### quality_floor · case_497 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 10.0, "metric": "post_publish_verification_failure_rate", "operator": ">="}']`
- span: “caps the post-publish verification failure rate at 10%”
- looks right: _review_

### quality_floor · case_562 · extra
- fixture: `[]`
- extractor: `['{"kind": "quality_floor", "limit_pct": 20.0, "metric": "qualified_demo_no_show_rate", "operator": ">="}']`
- span: “caps the qualified demo no-show rate at 20%”
- looks right: _review_

### reference_evidence · case_106 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2014"}']`
- extractor: `[]`
- span: “Can we use Anker soundcore to set an engagement target for the next creative test? Which client spend still makes sense for retained Soundgear Clips orders? Use delivery_2014 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_131 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2024"}']`
- extractor: `[]`
- span: “Can we use Best Buy to set an engagement target for the next creative test? Which client spend still makes sense for net fulfilled featured Apple units? Use delivery_2024 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_133 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2031"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for attended qualified demos? Use delivery_2031 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_140 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2035"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for verified first published working projects? Use delivery_2035 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_176 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2064"}']`
- extractor: `[]`
- span: “Can we use Google Pixel to set an engagement target for the next creative test? Which client spend still makes sense for retained Fold8 switcher orders? Use delivery_2064 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_217 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2089"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for verified first sandbox campaigns published? Use delivery_2089 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_229 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2096"}']`
- extractor: `[]`
- span: “Can we use Lindt to set an engagement target for the next creative test? Which client spend still makes sense for confirmed free-gift claims? Use delivery_2096 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_240 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2106"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for first submitted reviews of passing agent changes? Use delivery_2106 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_274 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2132"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for verified eligible kit requests? Use delivery_2132 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_283 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2143"}']`
- extractor: `[]`
- span: “Can we use Google Pixel to set an engagement target for the next creative test? Which client spend still makes sense for retained Fold8 switcher orders? Use delivery_2143 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_314 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2176"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for first verified assigned workflows after install? Use delivery_2176 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_354 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2199"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for attended qualified demos? Use delivery_2199 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_371 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2211"}']`
- extractor: `[]`
- span: “Can we use Ford Pro UK to set an engagement target for the next creative test? Which client spend still makes sense for attended eligible Kangoo E-Tech test drives? Use delivery_2211 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_377 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2218"}']`
- extractor: `[]`
- span: “Can we use Dunkin’ to set an engagement target for the next creative test? Which client spend still makes sense for first fulfilled orders? Use delivery_2218 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_412 · extra
- fixture: `[]`
- extractor: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_535"}']`
- span: “Review the two delivery blocks behind the reported caption lift.”
- looks right: _review_

### reference_evidence · case_413 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2244"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for retained orders containing a featured Creme Bar? Use delivery_2244 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_46 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_1963"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for first verified two-channel cross-posts? Use delivery_1963 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_469 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2278"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for first completed eligible trade-in estimates? Use delivery_2278 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_470 · extra
- fixture: `[]`
- extractor: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_1172"}']`
- span: “Use the settled historical secondary rate to check eligibility.”
- looks right: _review_

### reference_evidence · case_517 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2304"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for retained eligible case orders? Use delivery_2304 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_534 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2308"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for verified first sandbox campaigns published? Use delivery_2308 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_57 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_1967"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for households with four active lines and completed ports? Use delivery_1967 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_573 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2321"}']`
- extractor: `[]`
- span: “Does it give us a usable benchmark for this client, and where should we spend for verified first published working projects? Use delivery_2321 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_598 · extra
- fixture: `[]`
- extractor: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_774"}']`
- span: “Use the mature evidence to fund the approved rollout placements in Mumbai and Delhi NCR up to their applicable caps.”
- looks right: _review_

### reference_evidence · case_601 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_2348"}']`
- extractor: `[]`
- span: “Can we use Dunkin’ to set an engagement target for the next creative test? Which client spend still makes sense for first fulfilled orders? Use delivery_2348 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_72 · missed
- fixture: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_1984"}']`
- extractor: `[]`
- span: “Can we use Meesho to set an engagement target for the next creative test? Which client spend still makes sense for first paid delivered eligible app orders? Use delivery_1984 as the reference extract for this review.”
- looks right: _review_

### reference_evidence · case_85 · extra
- fixture: `[]`
- extractor: `['{"kind": "reference_evidence", "role": "reference", "source_id": "delivery_654"}']`
- span: “A/B report”
- looks right: _review_

### shared_cap · case_143 · missed
- fixture: `['{"ad_ids": ["ad_113", "ad_114"], "amount_usd": 145.0, "effective_on": "2026-02-03", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 2 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_113 and ad_114 together. The shared cap published and effective on 2026-01-28 was $153. The shared cap published and effective on 2026-02-03 is $145.”
- looks right: _review_

### shared_cap · case_165 · missed
- fixture: `['{"ad_ids": ["ad_135", "ad_136"], "amount_usd": 125.0, "effective_on": "2026-10-05", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_135 and ad_136 together. The shared cap published and effective on 2026-09-29 was $133. The shared cap published and effective on 2026-10-05 is $125.”
- looks right: _review_

### shared_cap · case_207 · missed
- fixture: `['{"ad_ids": ["ad_131", "ad_132"], "amount_usd": 105.0, "effective_on": "2026-08-24", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_131 and ad_132 together. The shared cap published and effective on 2026-08-18 was $128. The shared cap published and effective on 2026-08-24 is $105.”
- looks right: _review_

### shared_cap · case_221 · missed
- fixture: `['{"ad_ids": ["ad_139", "ad_140"], "amount_usd": 115.0, "effective_on": "2026-11-10", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_139 and ad_140 together. The shared cap published and effective on 2026-11-04 was $138. The shared cap published and effective on 2026-11-10 is $115.”
- looks right: _review_

### shared_cap · case_264 · missed
- fixture: `['{"ad_ids": ["ad_24", "ad_25"], "amount_usd": 140.0, "effective_on": "2026-02-17", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_24 and ad_25 together. The shared cap published and effective on 2026-02-11 was $148. The shared cap published and effective on 2026-02-17 is $140.”
- looks right: _review_

### shared_cap · case_332 · missed
- fixture: `['{"ad_ids": ["ad_46", "ad_47"], "amount_usd": 105.0, "effective_on": "2026-08-18", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_46 and ad_47 together. The shared cap published and effective on 2026-08-12 was $128. The shared cap published and effective on 2026-08-18 is $105.”
- looks right: _review_

### shared_cap · case_333 · missed
- fixture: `['{"ad_ids": ["ad_72", "ad_71"], "amount_usd": 135.0, "effective_on": "2026-05-18", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_72 and ad_71 together. The shared cap published and effective on 2026-05-12 was $158. The shared cap published and effective on 2026-05-18 is $135.”
- looks right: _review_

### shared_cap · case_375 · missed
- fixture: `['{"ad_ids": ["ad_113", "ad_114"], "amount_usd": 130.0, "effective_on": "2026-02-03", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_113 and ad_114 together. The shared cap published and effective on 2026-01-28 was $153. The shared cap published and effective on 2026-02-03 is $130.”
- looks right: _review_

### shared_cap · case_383 · missed
- fixture: `['{"ad_ids": ["ad_85", "ad_86"], "amount_usd": 120.0, "effective_on": "2026-11-16", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_85 and ad_86 together. The shared cap published and effective on 2026-11-10 was $128. The shared cap published and effective on 2026-11-16 is $120.”
- looks right: _review_

### shared_cap · case_386 · missed
- fixture: `['{"ad_ids": ["ad_107", "ad_108"], "amount_usd": 140.0, "effective_on": "2026-10-20", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_107 and ad_108 together. The shared cap published and effective on 2026-10-14 was $148. The shared cap published and effective on 2026-10-20 is $140.”
- looks right: _review_

### shared_cap · case_392 · missed
- fixture: `['{"ad_ids": ["ad_24", "ad_25"], "amount_usd": 125.0, "effective_on": "2026-02-17", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_24 and ad_25 together. The shared cap published and effective on 2026-02-11 was $148. The shared cap published and effective on 2026-02-17 is $125.”
- looks right: _review_

### shared_cap · case_401 · missed
- fixture: `['{"ad_ids": ["ad_46", "ad_47"], "amount_usd": 120.0, "effective_on": "2026-08-18", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_46 and ad_47 together. The shared cap published and effective on 2026-08-12 was $128. The shared cap published and effective on 2026-08-18 is $120.”
- looks right: _review_

### shared_cap · case_416 · missed
- fixture: `['{"ad_ids": ["ad_107", "ad_108"], "amount_usd": 125.0, "effective_on": "2026-10-20", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_107 and ad_108 together. The shared cap published and effective on 2026-10-14 was $148. The shared cap published and effective on 2026-10-20 is $125.”
- looks right: _review_

### shared_cap · case_495 · missed
- fixture: `['{"ad_ids": ["ad_131", "ad_132"], "amount_usd": 120.0, "effective_on": "2026-08-24", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_131 and ad_132 together. The shared cap published and effective on 2026-08-18 was $128. The shared cap published and effective on 2026-08-24 is $120.”
- looks right: _review_

### shared_cap · case_500 · missed
- fixture: `['{"ad_ids": ["ad_139", "ad_140"], "amount_usd": 130.0, "effective_on": "2026-11-10", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_139 and ad_140 together. The shared cap published and effective on 2026-11-04 was $138. The shared cap published and effective on 2026-11-10 is $130.”
- looks right: _review_

### shared_cap · case_515 · missed
- fixture: `['{"ad_ids": ["ad_72", "ad_71"], "amount_usd": 150.0, "effective_on": "2026-05-18", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_72 and ad_71 together. The shared cap published and effective on 2026-05-12 was $158. The shared cap published and effective on 2026-05-18 is $150.”
- looks right: _review_

### shared_cap · case_523 · missed
- fixture: `['{"ad_ids": ["ad_85", "ad_86"], "amount_usd": 105.0, "effective_on": "2026-11-16", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_85 and ad_86 together. The shared cap published and effective on 2026-11-10 was $128. The shared cap published and effective on 2026-11-16 is $105.”
- looks right: _review_

### shared_cap · case_82 · missed
- fixture: `['{"ad_ids": ["ad_135", "ad_136"], "amount_usd": 110.0, "effective_on": "2026-10-05", "kind": "shared_cap"}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest', 'params do not fit the shared_cap schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The shared cap covers ad_135 and ad_136 together. The shared cap published and effective on 2026-09-29 was $133. The shared cap published and effective on 2026-10-05 is $110.”
- looks right: _review_

### source_precedence · case_164 · missed
- fixture: `['{"kind": "source_precedence", "over": "dashboard export", "prefer": "signed seven-day reconciliation"}']`
- extractor: `[]`
- span: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots. A dashboard export marked operational can help explain demand.”
- looks right: _review_

### source_precedence · case_323 · missed
- fixture: `['{"kind": "source_precedence", "over": "dashboard export", "prefer": "signed seven-day reconciliation"}']`
- extractor: `[]`
- span: “For each delivery, the latest signed seven-day reconciliation available at the cutoff replaces earlier signed snapshots. A dashboard export marked operational can help explain demand.”
- looks right: _review_

### value_terms · case_145 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_92": 28.0, "ad_93": 18.0}}']`
- extractor: `[]`
- extractor candidates rejected: ['rejected: ad_92 not in snapshot or not named in span/evidence about it']
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_158 · missed
- fixture: `['{"effective_on": "2026-06-16", "kind": "value_terms", "subtract_request_incentive": false, "values_usd": {"ad_123": 22.0, "ad_124": 25.0}}']`
- extractor: `[]`
- span: “The signed contribution terms published and effective on 2026-06-16 are $22 per qualifying unit for ad_123 and $25 for ad_124.”
- looks right: _review_

### value_terms · case_245 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_33": 10.5, "ad_34": 7.4}}']`
- extractor: `[]`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_282 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_33": 6.0, "ad_34": 9.4}}']`
- extractor: `[]`
- extractor candidates rejected: ['span is not verbatim request text']
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_291 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 5.2, "ad_128": 7.55}}']`
- extractor: `[]`
- extractor candidates rejected: ['rejected: ad_127 not in snapshot or not named in span/evidence about it']
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_343 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_81": 6.1, "ad_82": 9.4}}']`
- extractor: `[]`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_346 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_92": 17.8, "ad_93": 27.85}}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the value_terms schema: 4 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_470 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 5.85, "ad_102": 7.1}}']`
- extractor: `[]`
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_518 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_127": 8.15, "ad_128": 6.1}}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the value_terms schema: 6 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### value_terms · case_59 · missed
- fixture: `['{"effective_on": null, "kind": "value_terms", "subtract_request_incentive": true, "values_usd": {"ad_101": 9.2, "ad_102": 6.3}}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the value_terms schema: 6 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution.”
- looks right: _review_

### whole_block · case_103 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_55", "evidence": "ad-limit_644", "price_usd": 108.0, "scope_id": "scope_1115"}, {"ad_id": "ad_54", "evidence": "ad-limit_647", "price_usd": 130.0, "scope_id": "scope_1115"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “Count an attended Token Spend Management demo once per qualifying company.”
- looks right: _review_

### whole_block · case_237 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_21", "evidence": "ad-limit_677", "price_usd": 135.0, "scope_id": "scope_1181"}, {"ad_id": "ad_23", "evidence": "ad-limit_674", "price_usd": 135.0, "scope_id": "scope_1181"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “A claim counts after an eligible participant receives confirmation that their bar will be sent.”
- looks right: _review_

### whole_block · case_245 · missed
- fixture: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_33", "evidence": "ad-limit_743", "price_usd": 150.0, "scope_id": "scope_449"}, {"ad_id": "ad_34", "evidence": "ad-limit_745", "price_usd": 150.0, "scope_id": "scope_449"}], "kind": "whole_block", "require_positive_net_value": true}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: evidence ['request'] not citable in this snapshot"]
- span: “The reservations are full-budget alternatives.”
- looks right: _review_

### whole_block · case_291 · missed
- fixture: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_127", "evidence": "ad-limit_761", "price_usd": 160.0, "scope_id": "scope_475"}, {"ad_id": "ad_128", "evidence": "ad-limit_763", "price_usd": 160.0, "scope_id": "scope_475"}], "kind": "whole_block", "require_positive_net_value": true}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: evidence ['request'] not citable in this snapshot"]
- span: “The reservations are full-budget alternatives.”
- looks right: _review_

### whole_block · case_296 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_182", "evidence": null, "price_usd": 155.0, "scope_id": "scope_1402"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “one more $155 block for Bose”
- looks right: _review_

### whole_block · case_346 · missed
- fixture: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_92", "evidence": "ad-limit_752", "price_usd": 125.0, "scope_id": "scope_504"}, {"ad_id": "ad_93", "evidence": "ad-limit_754", "price_usd": 125.0, "scope_id": "scope_504"}], "kind": "whole_block", "require_positive_net_value": true}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the whole_block schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “The reservations are full-budget alternatives.”
- looks right: _review_

### whole_block · case_366 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_151", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}, {"ad_id": "ad_152", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}, {"ad_id": "ad_196", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}, {"ad_id": "ad_197", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}, {"ad_id": "ad_28", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}, {"ad_id": "ad_29", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}, {"ad_id": "ad_30", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}, {"ad_id": "ad_31", "evidence": null, "price_usd": 1.0, "scope_id": "scope_517"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “Credit one eligible household when four distinct lines are active and the required transfers are complete within seven days of the ad click.”
- looks right: _review_

### whole_block · case_44 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_50", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1380"}, {"ad_id": "ad_51", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1380"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “We can run one more $125 block for Barnes & Noble.”
- looks right: _review_

### whole_block · case_470 · missed
- fixture: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_101", "evidence": "ad-limit_740", "price_usd": 135.0, "scope_id": "scope_564"}, {"ad_id": "ad_102", "evidence": "ad-limit_742", "price_usd": 135.0, "scope_id": "scope_564"}], "kind": "whole_block", "require_positive_net_value": true}']`
- extractor: `[]`
- extractor candidates rejected: ["rejected: evidence ['request'] not citable in this snapshot"]
- span: “The reservations are full-budget alternatives.”
- looks right: _review_

### whole_block · case_518 · missed
- fixture: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_127", "evidence": "ad-limit_764", "price_usd": 160.0, "scope_id": "scope_594"}, {"ad_id": "ad_128", "evidence": "ad-limit_766", "price_usd": 160.0, "scope_id": "scope_594"}], "kind": "whole_block", "require_positive_net_value": true}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the whole_block schema: 3 validation errors for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest']
- span: “The reservations are full-budget alternatives.”
- looks right: _review_

### whole_block · case_545 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_98", "evidence": "ad-limit_119", "price_usd": 65.0, "scope_id": "scope_608"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “Can we commit the last $130 today?”
- looks right: _review_

### whole_block · case_559 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_51", "evidence": "ad-limit_121", "price_usd": 62.0, "scope_id": "scope_622"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “Can we commit the last $125 today?”
- looks right: _review_

### whole_block · case_569 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_50", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1444"}, {"ad_id": "ad_51", "evidence": null, "price_usd": 125.0, "scope_id": "scope_1444"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “one more $125 block for Barnes & Noble”
- looks right: _review_

### whole_block · case_588 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_219", "evidence": "ad-limit_933", "price_usd": 125.0, "scope_id": "scope_1353"}, {"ad_id": "ad_218", "evidence": "ad-limit_934", "price_usd": 125.0, "scope_id": "scope_1353"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “Keep the currently approved cue, audience, placement, offer, destination, and CTA fixed wherever they are not the single proposed change.”
- looks right: _review_

### whole_block · case_59 · missed
- fixture: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_101", "evidence": "ad-limit_737", "price_usd": 135.0, "scope_id": "scope_340"}, {"ad_id": "ad_102", "evidence": "ad-limit_739", "price_usd": 135.0, "scope_id": "scope_340"}], "kind": "whole_block", "require_positive_net_value": true}']`
- extractor: `[]`
- extractor candidates rejected: ['params do not fit the whole_block schema: 1 validation error for tagged-union[function-after[_grounded(), MinOutcomes],function-after[_grounded(), SharedCap],function-after[_grounded(), WholeBlock],function-after[_grounded(), ConditionalTest]']
- span: “The reservations are full-budget alternatives.”
- looks right: _review_

### whole_block · case_63 · different params
- fixture: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_28", "evidence": "ad-limit_707", "price_usd": 131.0, "scope_id": "scope_345"}, {"ad_id": "ad_29", "evidence": "ad-limit_709", "price_usd": 62.0, "scope_id": "scope_345"}], "kind": "whole_block", "require_positive_net_value": false}']`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_28", "evidence": "ad-limit_707", "price_usd": 131.0, "scope_id": "scope_345"}, {"ad_id": "ad_29", "evidence": "ad-limit_709", "price_usd": 62.0, "scope_id": "scope_345"}], "kind": "whole_block", "require_positive_net_value": false}', '{"at_most_one": true, "blocks": [{"ad_id": "ad_28", "evidence": "ad-limit_707", "price_usd": 131.0, "scope_id": "scope_345"}, {"ad_id": "ad_29", "evidence": "ad-limit_709", "price_usd": 62.0, "scope_id": "scope_345"}], "kind": "whole_block", "require_positive_net_value": false}', '{"at_most_one": true, "blocks": [{"ad_id": "ad_28", "evidence": "ad-limit_707", "price_usd": 131.0, "scope_id": "scope_345"}, {"ad_id": "ad_29", "evidence": "ad-limit_709", "price_usd": 62.0, "scope_id": "scope_345"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “Book at most one complete block at its signed amount.”
- looks right: _review_

### whole_block · case_87 · extra
- fixture: `[]`
- extractor: `['{"at_most_one": true, "blocks": [{"ad_id": "ad_12", "evidence": "ad-limit_77", "price_usd": 65.0, "scope_id": "scope_360"}, {"ad_id": "ad_12", "evidence": "ad-limit_77", "price_usd": 65.0, "scope_id": "scope_360"}], "kind": "whole_block", "require_positive_net_value": false}']`
- span: “Can we commit the last $130 today?”
- looks right: _review_

### worst_case_rate · case_642 · missed
- fixture: `['{"ad_id": "ad_191", "denominator": 100, "kind": "worst_case_rate", "known_failures": 0, "limit_pct": 2.0, "operator": "<=", "scope_id": "scope_1462", "unresolved": 2}']`
- extractor: `[]`
- extractor candidates rejected: ['rejected: 0 not stated in span/evidence']
- span: “It covers a fixed 100-checkout cohort: 98 have been adjudicated and two are unresolved. The reconciler confirmed that each unresolved checkout can add at most one misroute and that the denominator stays 100. The audit handoff records 0 misroutes among the 98 adjudicated checkouts. Require the Spanish variant’s worst-case rate to be at or below the 2% limit before spending today.”
- looks right: _review_

