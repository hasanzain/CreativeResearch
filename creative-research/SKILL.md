---
name: creative-research
description: Translates market research into evidence-backed creative strategy for social-media video content. Produces traceable creative directions and approved production handoff data, not final scripts, storyboards, shot lists, or production prompts.
when_to_use: Use after market-research and before video-production to explore evidence-backed creative opportunities, adapt a direction to a requested execution style, validate an existing video idea, or prepare an explicitly approved strategy for production.
---

# Creative Research — Evidence-Backed Creative Strategy Engine

Translates `market-research` evidence + product/brand context + optional user creative input into an actionable, auditable `creative-strategy.json` for downstream `video-production` (`screenwriter`).

**Core Rule**: Research is evidence, not a command. Never clone viral competitor videos. Separate `FACT` from `INSIGHT`, `HYPOTHESIS`, `OPPORTUNITY`, `RECOMMENDATION`, and `EXPERIMENT`. Every key signal must trace to its source, and no strategy enters production without explicit user approval.

---

## 1. Purpose & Scope Boundaries

| Stage | Responsibility | Forbidden |
|---|---|---|
| `market-research` | Scrape TikTok/social data, normalize `canonical_video`, output `research/research-payload.json` | Choosing creative territories or execution styles |
| **`creative-research`** | Diagnose market, extract traceable signals/territories, recommend angle + multidimensional execution + brand voice, validate user ideas, surface risks & approval gate → `creative-strategy.json` | Scraping live APIs, writing shot lists, dialogue, camera angles, voiceover, or Veo/Imagen prompts |
| `video-production` (`screenwriter`) | Consume approved direction (`production_handoff.ready == true`) → produce script, storyboard, visual assets, video prompts | Re-doing market research or overriding approved strategy without user consent |

---

## 2. When to Use

Invoke `creative-research` after `market-research` completes (or when the user supplies a research payload + product context) and before `video-production` starts.

If the research file is missing or incomplete, report the exact missing data and proceed only with explicit `LOW`/`EXPLORATORY` labels—never fabricate evidence.

---

## 3. Inputs

1. **Product / Brand Context** (required): Product name, category, key benefits/USP, target audience (if known), price/distribution context (if known).
2. **Market Research Output** (required): `research/research-payload.json` (and optional `research/raw-market-data.md`) from `market-research`, or structured JSON with `factual_metrics`, `derived_insights`, `ai_inferred_hypotheses`, and `data_gaps_flagged`.
3. **Upstream provenance contract**: `market-research` must provide a run manifest with `research_run_id`, `upstream_artifact_hash`, `created_at`, and `query_set_hash`; include `source_manifest` when source IDs cannot be inferred from JSON pointers. The adapter emits `input_quality`, `missing_sections`, `strategy_confidence_cap`, and separate `input_provenance` layers. Missing sections force `PARTIAL` and cap strategy confidence at `LOW`.
4. **Optional User Creative Inputs**:
   - `existing_brand_personality` / `existing_tone`
   - `user_format_preference` / `user_execution_preferences`
   - `user_creative_idea` (concrete scene, story, or concept)
   - `account_stage`: `EXPLORATION` by default. `SCALING` requires sufficient first-party performance evidence in `first_party_evidence`; competitor performance alone never qualifies.
   - `first_party_evidence`: verified repeated brand-content tests, account analytics, or conversion/campaign results. If unavailable or insufficient, keep `EXPLORATION` and explain why.
   - `past_learnings`: prior test outcomes so failed angles are not blindly repeated
   - `research_run_id`: identifier of the upstream research run when available.

---

## 4. Outputs

1. **Machine-readable artifact**: versioned `creative-strategy.json` conforming to `schemas/creative-strategy.schema.json`. Preserve prior runs using `strategy_id`, `research_run_id`, `created_at`, `updated_at`, and `strategy_version`; do not overwrite an existing strategy unless explicitly updating that version. Runtime storage and resume are handled by `scripts/creative_research_runtime.py`; it receives payload and manifest paths from its caller.
2. **Concise Strategist Summary** (in chat, matching user's language):
   - Ringkasan riset dalam bahasa awam: fakta, kesimpulan sementara, dugaan yang perlu diuji, dan batasan.
   - Creative diagnosis: kebutuhan audiens, masalah, pola, peluang, hal yang belum terbukti, dan alasan strategi aman.
   - Maksimal tiga creative directions dengan ide, masalah audiens, peran produk, alasan, dasar data, interpretasi AI, batas bukti, risiko, dan status recommendation/experiment.
   - Creative concept brief tingkat menengah sebagai jembatan ke `screenwriter`, tanpa dialog, shot list, storyboard, atau prompt produksi.
   - Explicit uncertainty, claim guardrails (`REQUIRES_VERIFICATION`), data gaps, dan compact **User Decision Point**.
   - Setelah direction dipilih, tampilkan approval preview lengkap beserta nilai konkret; pemilihan direction tidak berarti approval.

---

## 5. Creative Modes (Auto-Detected)

Primary mode precedence: **`VALIDATE` > `ADAPT` > `EXPLORE`**. Always store `user_execution_preferences` separately so `VALIDATE` does not discard a user's visual/tone preference.

- **`EXPLORE`**: Product/brand only → diagnose market, generate 1–5 evidence-justified territories, rank 1–3 directions.
- **`ADAPT`**: Execution preference without a story (e.g., `cinematic`, `anime`) → keep evidence-backed angle separate from requested execution, score `evidence_for_angle` vs `evidence_for_format`, never reject experimental styles.
- **`VALIDATE`**: Concrete user idea → preserve `preserves_user_intent: true`, evaluate `supported_by_research`, `unsupported_assumptions`, `risks`, `opportunities_to_strengthen`, and `recommended_refinement`.

See `references/modes-and-formats.md`.

---

## 6. Research Interpretation Methodology (11-Step Pipeline)

1. **Three-Layer Input Normalization**: Separate `raw_observed` (`FACT`), `upstream_analysis` (`INSIGHT`), and `upstream_hypotheses` (`HYPOTHESIS`). Never treat `derived_insights` or `ai_inferred_hypotheses` as raw facts.
2. **Creative Diagnosis**: Assess category behavior, competitor patterns, ER benchmarks, saturation, conversion/distribution friction, and content gaps. Flag thin data explicitly.
3. **Audience Tension / Need**: Translate functional pain points & comment friction into human tensions; mark psychological leaps as `HYPOTHESIS`.
4. **Traceable Creative Signals**: Extract `research_signals[]` (`sig_*`) where every `evidence[]` item contains a generic `source_ref` with `artifact`, deterministic `json_pointer` (or equivalent), `source_type`, zero or more `source_video_ids`, and optional `source_url`, plus `observation` and `limitations[]`. Validator opens artifact, resolves pointer, compares observation, and checks IDs against pointed data or `source_manifest`; unresolved or mismatched provenance fails. Use individual IDs when available, but never require a video ID for aggregate metrics, multi-video comments, search data, upstream analysis, or data gaps.
5. **Creative Opportunities**: Convert signals into `creative_opportunities[]` (`opp_*`) with `why_it_exists`, `potential_advantage`, and `risk`.
6. **Creative Territories**: Synthesize **up to 3–5 territories** when justified by evidence. **If evidence only supports 1–2 defensible territories, present only those** (optionally mark extra exploratory ones separately)—never pad to hit a quota.
7. **Brand / Positioning Direction**:
   - *User-defined personality*: Preserve as `USER_DEFINED`; note any market conflict in `market_conflict_note` without overriding.
   - *No personality*: Propose `AI_RECOMMENDATION` grounded in category & audience needs.
   - Mark unverified product/distribution claims `REQUIRES_VERIFICATION` with `verification_status`, `verification_owner`, and `required_evidence`; production copy remains blocked.
8. **Multidimensional Execution Options**: Map territories to composable `creative_execution` dimensions (`content_type`, `narrative_structure`, `presentation_mode`, `visual_treatment`, `tone`, `audio_treatment`) instead of a single flat `format` string. Always separate `evidence_for_angle` from `evidence_for_format`. Every dimension carries `source_signal_ids`; use `NOT_EVALUATED` with an empty list when no relevant data exists. Never inherit angle evidence into format evidence. Distinguish evidence-backed, interpreted, experimental, and user-preference choices.
9. **Recommended Concept Directions**: Rank 1–3 directions (`dir_*`) using explicit `ranking_rationale` (`evidence_fit`, `brand_fit`, `differentiation`, `feasibility`, `risk_level`). Separate `recommendation_status` and top-level `experimental_directions` so experiments are not presented as equal recommendations. Output `evidence_strength`, `strategic_fit`, and qualitative `creative_confidence` separately. Apply tier caps: `TIER_4` max `MEDIUM`, `TIER_5` max `LOW`, `TIER_6` max `EXPLORATORY`. Attach a falsifiable `test_hypothesis` plus `measurement_plan` (`target_metric`, `baseline`, `measurement_window`, `minimum_sample`, `minimum_sample_status`, `data_source`, `pass_signal`, `guardrail_metric`, `measurement_availability`). Null `minimum_sample` requires `TO_BE_DEFINED_BEFORE_TEST`. Treat `recommended_production_tier` as resource advice, not a restriction: record any user-selected override and its `override_risk`. Never invent thresholds or private analytics.
10. **Risk & Data Gaps**: Audit evidence, creative, brand, claim, and format risks; carry forward `data_gaps_flagged` with `impact_on_strategy` and `mitigation`.
11. **Approval Gate (`strategy_status`)**: Emit initial file with `strategy_status: "PROPOSED"`, `selected_direction_id: null`, `user_approval.approved: false`, `approved_direction_id: null`, empty `approved_scope`, and `production_handoff.ready: false`. Explicit user approval must bind one direction ID, full production scope, strategy version, `approval_actor: "USER"`, and a direction fingerprint before status becomes `APPROVED`; `APPROVED` records user approval while keeping `production_handoff.ready: false`. Set `READY_FOR_PRODUCTION` only in a later handoff step when the same approved direction is fully prepared and explicitly allowed downstream. Material changes invalidate fingerprint and approval, requiring renewed approval. Approval cannot be authored by a tool or model. Downstream production statuses are owned by `video-production`, not this skill.

---

## 7. Evidence Hierarchy & Causal Discipline

See `references/evidence-hierarchy.md` for the 6-tier source hierarchy (`TIER_1_OWN_CONVERTING` down to `TIER_6_INTERNAL_HYPOTHESIS`) and 6-factor rubric (Quantity, Independence, Consistency, Quality, Representativeness, Recency).

- Multiple metrics/comments from 1 video = **1 source**, not independent signals.
- Organic creator traction (`TIER_4_ORGANIC_TRACTION`) warrants `LOW_FI_TEST` validation before heavy production spend.
- `creative_confidence` is qualitative (`HIGH | MEDIUM | LOW | EXPLORATORY`) and **must never exceed `evidence_strength`**. It is never virality or conversion probability.
- High ER != proven sales conversion; high competitor views + promo != proof promo caused the views.

---

## 8. Interaction Protocol (Recommendation-First)

1. Do **not** interrogate the user with a 5-question form ("What tone? What format? What style?").
2. Deliver the best evidence-backed recommendation first.
3. Show direction list as a detailed user-facing checkpoint and stop for a free-text user reply. Accept nama/nomor arah, `bandingkan`, or `revisi`. Setelah pratinjau persetujuan lengkap ditampilkan, stop lagi dan tunggu balasan teks `Setujui`, `Ya, setuju`, `Saya setuju`, atau `revisi`. Direction choice is not approval.

---

## 9. Output Schema & Validation

Run two separate validation layers before presenting a strategy:

1. **Structural validation**: JSON syntax, required fields, enums, generic evidence references, direction IDs, approval bindings, handoff readiness, version metadata, measurement plan, and claim guardrails.
2. **Reasoning evaluation**: evidence strength, causal discipline, hypothesis labeling, preservation of user intent, experimental execution labeling, scaling eligibility, and canonical Wowin interpretation.

Commands:
```bash
python creative-research/scripts/validate_strategy.py --structural-test
python creative-research/scripts/validate_strategy.py --reasoning-test
python creative-research/scripts/validate_strategy.py path/to/creative-strategy.json
```

A valid JSON file does not prove strategic reasoning is correct.

---

## 10. Relationship with `market-research` & `video-production`

- **Upstream (`market-research`)**: Reads `research/research-payload.json`. Uses `data_gaps_flagged` directly. Never re-scrapes.
- **Downstream (`video-production` / `screenwriter`)**: Consumes only a direction where `strategy_status` is `READY_FOR_PRODUCTION`, `production_handoff.ready == true`, `production_handoff.direction_id == user_approval.approved_direction_id == selected_direction_id`, and approval scope covers requested strategic fields. `APPROVED` keeps production closed. It must request renewed approval before changing an approved angle, core message, brand voice, or other approved scope.

---

## 11. Examples & Failure Modes

- Canonical input fixture: `examples/wowin-research-input.json`
- Canonical EXPLORE output: `examples/wowin-explore-output.json`

**Critical Failure Modes to Prevent**:
1. Viral-content cloning (copying competitor hooks/wording instead of underlying principles).
2. Untraceable claims (evidence without generic `source_ref` / deterministic pointer / `limitations`).
3. Angle-format conflation or flat format lists that block multidimensional combinations.
4. False precision (decimal confidence scores or treating 1 video's metrics as independent signals).
5. Quota padding (inventing weak territories just to reach 3–5).
6. Unapproved production handoff (sending `PROPOSED` strategies straight to `screenwriter` without `user_approval.approved == true`).
