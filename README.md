# Creative Research Skill

Licensed under [Apache-2.0](LICENSE).

Evidence-backed creative strategy skill for social-media video workflows.

`creative-research` translates a market-research payload into traceable creative territories, directions, execution options, test hypotheses, and an approval-bound production handoff.

It does **not** scrape platforms, write final scripts, create storyboards, produce shot lists, or generate production prompts.

## Pipeline

```text
market-research
      |
      v
research-payload.json
      |
      v
creative-research
      |
      v
creative-strategy.json
      |
      v
explicit user approval
      |
      v
video-production / screenwriter
      |
      v
script / storyboard / shot list / production assets
```

### Responsibility boundaries

| Stage | Owns | Must not do |
|---|---|---|
| `market-research` | Collection, normalization, metrics, comments, content patterns, and data-gap reporting | Choose final creative direction or execution style |
| `creative-research` | Evidence interpretation, diagnosis, audience tension, territories, angle, execution, tests, claim guardrails, and approval state | Re-scrape data, invent evidence, or write final production assets |
| `video-production` / `screenwriter` | Script, storyboard, shot list, visual assets, and production prompts for an approved direction | Change approved strategic fields without renewed user approval |

## Install

Copy `creative-research/` into a Claude Code skill directory:

```text
your-project/
└── .claude/
    └── skills/
        └── creative-research/
            ├── SKILL.md
            ├── references/
            ├── schemas/
            ├── examples/
            ├── templates/
            └── scripts/
```

For a personal install, use `~/.claude/skills/creative-research/` instead. Keep supporting files beside `SKILL.md`; the skill refers to them with relative paths.

## Quick validation

Run from repository root:

```powershell
python -I creative-research/scripts/validate_strategy.py --self-test
```

```powershell
python -I creative-research/scripts/validate_strategy.py --structural-test
```

```powershell
python -I creative-research/scripts/validate_strategy.py --reasoning-test
```

```powershell
python -I creative-research/scripts/validate_strategy.py path/to/creative-strategy.json
```

Validator uses Python standard library only. No package installation is required for these checks.

The JSON Schema is at [`creative-research/schemas/creative-strategy.schema.json`](creative-research/schemas/creative-strategy.schema.json). The validator checks cross-field rules that JSON Schema cannot express, including approval binding and scaling eligibility.

## Runtime core

[`creative_research_runtime.py`](creative-research/scripts/creative_research_runtime.py) mengatur pencarian sumber riset, folder penyimpanan, catatan posisi proses, penyimpanan hasil, dan pemeriksaan akhir. Program ini tidak membuat diagnosis atau arah kreatif, tidak menanyakan pilihan lewat terminal, dan tidak mengisi persetujuan pengguna.

Claude Code coordinator owns user-visible interaction:

1. Run `start` with payload and manifest paths; show `research-summary.md` content.
2. Produce model strategy, then run `save`; runtime writes diagnosis, directions, and one concept brief per direction.
3. Show those outputs in Indonesian awam, then stop with a detailed direction checkpoint. User replies freely with direction name/ID, `bandingkan`, or `revisi`.
4. Setelah pengguna membalas dan memilih arah, panggil `action select`; status tetap `PROPOSED` (masih berupa usulan).
5. Call `action preview`; show complete `approval-preview.json` content.
6. Runtime menampilkan pratinjau lengkap lalu berhenti; user membalas teks `Setujui`, `Ya, setuju`, `Saya setuju`, atau `revisi`.
7. Call `action approve --user-response "Ya, setuju"`; runtime writes approval fields and fingerprint.
8. Use `revise` before approval to reset selection/approval and regenerate user-facing outputs.
9. Keep production closed until a separate `READY_FOR_PRODUCTION` strategy is supplied and validated.

Invocation uses paths supplied by caller; runtime creates a unique run directory and never assumes `research/latest-market-research.json`.

```powershell
python -I creative-research/scripts/creative_research_runtime.py start --payload path/to/research-payload.json --manifest path/to/research-run-manifest.json --output-root path/to/research/runs --artifact-root .
```

```powershell
python -I creative-research/scripts/creative_research_runtime.py resume --run-dir path/to/research/runs/<creative-run-id>
```

```powershell
python -I creative-research/scripts/creative_research_runtime.py action --run-dir path/to/research/runs/<creative-run-id> select --direction-id dir_1
```

```powershell
python -I creative-research/scripts/creative_research_runtime.py action --run-dir path/to/research/runs/<creative-run-id> preview --direction-id dir_1
```

`preview` writes `approval-preview.json` and `approval-checkpoint.json`, returns complete user-facing values, and stops until user sends explicit text approval.

```powershell
python -I creative-research/scripts/creative_research_runtime.py action --run-dir path/to/research/runs/<creative-run-id> approve --direction-id dir_1 --user-response "Ya, setuju"
```

Run artifacts:

```text
<run-dir>/
├── creative-strategy.json
├── research-summary.md
├── creative-diagnosis.md
├── creative-directions.md
├── creative-concept-brief-dir_*.md
├── approval-preview.json
├── approval-checkpoint.json
├── qa-report.md
├── validation-result.json
└── execution-state.json
```

`APPROVED` means user approved strategy scope while production handoff remains closed. `READY_FOR_PRODUCTION` means selected handoff is ready; downstream production remains outside this runtime.

Runtime acceptance check:

```powershell
python -I creative-research/scripts/creative_research_runtime.py --self-test
```

## Input contract

Provide three groups of input.

### 1. Product and brand context

Required:

- `product_name`
- `product_category`
- `user_goal`

Optional:

- `target_audience`
- `existing_brand_personality`
- `existing_tone`
- `user_format_preference`
- `user_execution_preferences`
- `user_creative_idea`
- `past_learnings`
- `verified_product_facts`
- `first_party_evidence`
- `account_stage`

`account_stage` defaults to `EXPLORATION`.

`SCALING` is allowed only with sufficient first-party performance evidence. Competitor views, competitor engagement, and competitor sales claims never qualify an account for `SCALING`.

### 2. Market research payload

Expected research fields:

- `factual_metrics`
- `outlier_dataset`
- `market_demand`
- `audience_intelligence`
- `derived_insights`
- `ai_inferred_hypotheses`
- `data_gaps_flagged`
- `source_manifest` mapping JSON Pointers to source video IDs when pointers do not contain video objects
- `research_run_manifest` containing `research_run_id`, `upstream_artifact_hash`, `created_at`, and `query_set_hash`

The skill treats them as different epistemic layers:

| Research field | Interpretation |
|---|---|
| Raw metrics, transcripts, comments, search data | `FACT` |
| `derived_insights` and derived video fields | `INSIGHT`; verify against raw observations |
| `ai_inferred_hypotheses` | `HYPOTHESIS`; never treat as fact |
| `data_gaps_flagged` | Limitations that reduce confidence or require mitigation |

Missing fields must remain missing or be reported as data gaps. Never fill them with guessed values.

If any required upstream section is absent, output must set `input_quality: "PARTIAL"`, list `missing_sections`, set `strategy_confidence_cap: "LOW"`, and preserve `input_provenance` as separate `raw_observed`, `upstream_analysis`, and `upstream_hypothesis` lists.

### 3. Research identity

Pass a stable `research_run_id` from an upstream run manifest. The manifest must include an SHA-256 `upstream_artifact_hash`, `created_at`, `query_set_hash`, and artifact path. Strategy metadata copies and validator-checks these values; a label invented inside creative-research is not sufficient.

## Evidence references

Every material research signal needs an `evidence[]` entry with a generic `source_ref`:

```json
{
  "source_ref": {
    "artifact": "research/research-payload.json",
    "json_pointer": "/factual_metrics/category_median_er_pct",
    "source_type": "AGGREGATED_METRIC",
    "source_video_ids": [],
    "source_url": null
  },
  "observation": 0.0059,
  "limitations": [
    "Median represents the available research sample, not the entire market."
  ]
}
```

Use:

- One video ID for individual video evidence.
- Multiple video IDs for a cross-video observation.
- An empty `source_video_ids` list for aggregate metrics, search data, cross-source comments, and data gaps.
- A deterministic JSON Pointer into the original research artifact.
- `source_video_ids` must match the pointed data or the upstream `source_manifest`.
- Validator resolves each pointer, compares `observation` to the source value, and rejects unresolved or mismatched provenance.
- `limitations` for sample scope, missing OCR, missing private analytics, or other constraints.

Supported `source_type` values:

```text
VIDEO_CONTENT
VIDEO_METRIC
AGGREGATED_METRIC
COMMENT
SEARCH_DEMAND
COMPETITOR_REVIEW
DATA_GAP
UPSTREAM_ANALYSIS
UPSTREAM_HYPOTHESIS
USER_INPUT
```

## Creative modes

The skill chooses the first matching mode using this precedence:

```text
VALIDATE > ADAPT > EXPLORE
```

- `EXPLORE`: no specific idea or execution preference. Generate evidence-backed opportunities and directions.
- `ADAPT`: user requests an execution style such as cinematic, anime, UGC, or POV. Keep angle and execution separate; unsupported execution remains allowed but experimental.
- `VALIDATE`: user provides an existing concept. Preserve `preserves_user_intent: true`; identify support, assumptions, risks, and refinements without replacing the idea silently.

## Execution model

Do not collapse angle and format into one label. Every execution uses six dimensions:

```json
{
  "content_type": "food_demonstration",
  "narrative_structure": "storytelling",
  "presentation_mode": "UGC",
  "visual_treatment": "cinematic",
  "tone": "warm_relatable",
  "audio_treatment": "natural_sound"
}
```

Each format and recommended direction also carries `execution_evidence` for all six dimensions. Every dimension includes `source_signal_ids`; use `NOT_EVALUATED` with an empty list when research has no relevant evidence. Angle evidence never transfers automatically to format evidence. Keep these categories separate:

- Evidence-backed choice.
- Reasonable creative interpretation.
- Experimental choice.
- User-preference choice.

## Output contract

Output must conform to [`creative-strategy.schema.json`](creative-research/schemas/creative-strategy.schema.json).

Important metadata:

- `strategy_id`
- `research_run_id`
- `strategy_version`
- `created_at`
- `updated_at`
- `research_run_manifest`
- `input_quality`, `missing_sections`, `strategy_confidence_cap`, `input_provenance`
- `experimental_directions` to separate experiments from ranked recommendations

`TIER_4_ORGANIC_TRACTION` caps evidence strength at `MEDIUM`; `TIER_5_ADJACENT_PATTERN` caps it at `LOW`; `TIER_6_INTERNAL_HYPOTHESIS` caps it at `EXPLORATORY`. `minimum_sample: null` requires `minimum_sample_status: "TO_BE_DEFINED_BEFORE_TEST"`.

Recommended storage prevents accidental overwrites:

```text
strategies/
└── <product-slug>/
    └── <research-run-id>/
        └── creative-strategy.json
```

The repository provides the contract and validator. It does not create or manage this storage path for you.

## Approval and production handoff

Initial output must be proposed:

```json
{
  "strategy_status": "PROPOSED",
  "selected_direction_id": null,
  "user_approval": {
    "approved": false,
    "approved_direction_id": null,
    "approved_scope": [],
    "approved_at": null
  }
}
```

`APPROVED` records explicit user approval of strategy scope while keeping production closed. `READY_FOR_PRODUCTION` is a separate handoff state. `production_handoff` belongs to the matching item in `recommended_directions[]`:

```json
{
  "strategy_status": "APPROVED",
  "selected_direction_id": "dir_01",
  "user_approval": {
    "approved": true,
    "approval_source": "USER_SELECTION",
    "approved_direction_id": "dir_01",
    "approved_at": "<actual user approval timestamp>",
    "approved_scope": [
      "creative_angle",
      "core_message",
      "creative_execution",
      "brand_voice",
      "cta_guidance",
      "production_tier"
    ],
    "approved_strategy_version": "1.0.0",
    "approval_actor": "USER",
    "approved_direction_fingerprint": "<validator-generated fingerprint>"
  },
  "recommended_directions": [
    {
      "id": "dir_01",
      "production_handoff": {
        "ready": false,
        "direction_id": "dir_01"
      }
    }
  ]
}
```

Never copy the timestamp above. Record the actual approval event.

A downstream handoff must satisfy all conditions:

```text
strategy_status == READY_FOR_PRODUCTION
user_approval.approved == true
selected_direction_id == user_approval.approved_direction_id
selected_direction_id == production_handoff.direction_id
production_handoff.ready == true
```

`APPROVED` alone never starts scriptwriting or production.

If angle, core message, strategic positioning, approved brand voice, selected direction, or another approved-scope field changes, invalidate approval and request approval again. Downstream production statuses such as `IN_PRODUCTION` and `COMPLETED` belong to `video-production`, not this skill.

## Claims and production tiers

Unverified product claims must use:

```json
{
  "status": "REQUIRES_VERIFICATION",
  "verification_status": "UNVERIFIED",
  "verification_owner": "brand_owner",
  "required_evidence": "Product test or distribution record",
  "allowed_in_production_copy": false
}
```

This applies to ingredients, certifications, BPOM, halal status, price, availability, COD, product performance, and composition.

Production tier is investment advice, not a restriction:

- `LOW_FI_TEST`
- `ITERATION`
- `FULL_PRODUCTION`

When a user chooses a tier above the recommendation, preserve the choice and record `override_risk`. Do not relabel experimental creative execution as evidence-backed.

## Integration checklist

### Upstream: `market-research`

- [ ] Emit a stable `research_run_id` from a run manifest.
- [ ] Emit `upstream_artifact_hash`, `created_at`, and `query_set_hash` in the run manifest.
- [ ] Preserve raw observations separately from derived insights and hypotheses.
- [ ] Include `data_gaps_flagged`.
- [ ] Include `source_manifest` when source IDs cannot be inferred from pointed objects.
- [ ] Make source fields addressable by JSON Pointer.
- [ ] Do not claim private analytics that were not collected.

### `creative-research`

- [ ] Validate input completeness before interpretation.
- [ ] Create generic traceable evidence references.
- [ ] Keep facts, insights, hypotheses, opportunities, territories, directions, and experiments separate.
- [ ] Keep angle separate from six-dimensional execution.
- [ ] Mark unverified claims with owner and required evidence.
- [ ] Separate `recommended_directions` from `experimental_directions`.
- [ ] Emit `PROPOSED` until the user explicitly approves.
- [ ] Run structural and reasoning validation.

### Downstream: `video-production` / `screenwriter`

- [ ] Read only the selected approved direction.
- [ ] Verify all direction and approval IDs match.
- [ ] Treat `approved_scope` as the strategic boundary.
- [ ] Preserve approved angle, core message, and brand voice.
- [ ] Stop and request renewed approval for material strategic changes.
- [ ] Keep production lifecycle status outside `creative-research`.

## Repository layout

```text
creative-research/
├── SKILL.md
├── references/
│   ├── evidence-hierarchy.md
│   └── modes-and-formats.md
├── schemas/
│   └── creative-strategy.schema.json
├── examples/
│   ├── wowin-research-input.json
│   ├── wowin-research-run-manifest.json
│   └── wowin-explore-output.json
├── templates/
│   └── creative-strategy.template.json
└── scripts/
    ├── creative_research_runtime.py
    └── validate_strategy.py
```

## Scope and limitations

This repository contains the `creative-research` skill only. It does not contain implementations of `market-research`, `video-production`, or `screenwriter`; those integrations must map to the contracts above.

The Wowin fixture is a reasoning and contract fixture, not evidence that the same strategy works for every product or market. Engagement is not sales conversion, competitor reach is not causal proof, and a valid JSON document is not proof of valid strategic reasoning.
