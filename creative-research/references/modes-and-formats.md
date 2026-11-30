# Creative Modes, Multidimensional Execution, & Approval Lifecycle

## 1. Mode Detection & Parallel Preferences

Primary mode precedence: **`VALIDATE` > `ADAPT` > `EXPLORE`**.
**Important**: Always capture `input_context.user_execution_preferences` separately so `VALIDATE` mode never drops a user's visual/tone preference (e.g., an idea + "cinematic").

| Condition | Mode | Behavior |
|---|---|---|
| User provides a concrete video concept, scene, or storyline | `VALIDATE` | Preserve user intent (`preserves_user_intent: true`). Evaluate `supported_by_research`, `unsupported_assumptions`, `risks`, `opportunities_to_strengthen`, and `recommended_refinement`. Also respect `user_execution_preferences` if given. |
| User specifies an execution preference (e.g., `cinematic`, `UGC`, `anime`) without a story | `ADAPT` | Retain evidence-backed **angle**; adapt delivery to requested execution dimensions. Separate `evidence_for_angle` from `evidence_for_format`. |
| User provides only product/brand/goal (no idea, no format) | `EXPLORE` | Diagnose market, propose 1–5 evidence-justified territories, rank top 1–3 directions. |

---

## 2. Angle vs. Multidimensional Creative Execution

**WHAT to communicate** = Creative Territory / Angle (e.g., *"Nostalgia Rasa Abang Bakso"*).
**HOW to communicate it** = `creative_execution` (6 composable, open-ended dimensions):

| Dimension | Meaning | Examples (non-exhaustive) |
|---|---|---|
| `content_type` | Core content category | `food_demonstration`, `product_demo`, `comparison`, `testimonial`, `street_interview` |
| `narrative_structure` | Story arc | `storytelling`, `mini_drama`, `problem_solution`, `before_after`, `hook_proof_cta` |
| `presentation_mode` | Perspective / delivery | `UGC`, `POV`, `talking_head`, `voiceover_broll` |
| `visual_treatment` | Visual style | `cinematic`, `raw_handheld`, `found_footage`, `anime`, `clean_studio` |
| `tone` | Emotional register | `warm_relatable`, `warm_with_light_humor`, `playful_absurd`, `direct_practical` |
| `audio_treatment` | Sound design | `natural_sound`, `ASMR`, `trending_commerce_audio`, `dialogue_led` |

### Handling Unsupported / Experimental Executions (e.g., `cinematic`, `anime`)
Never reject a user-requested execution style because research lacks examples of it. Output:
1. `evidence_for_angle`: Strength of the strategic angle (e.g., `HIGH`).
2. `evidence_for_format`: Strength of the execution style in observed research (e.g., `LOW` or `EXPLORATORY`).
3. `is_experimental_format`: `true`.
4. `execution_evidence`: one entry per dimension with `source_signal_ids`; use `NOT_EVALUATED` and an empty `source_signal_ids` list when it does not. Angle evidence never supplies format evidence.
5. `works_with_territory`: Whether the angle translates cleanly, plus `execution_risk` and `epistemic_type: "EXPERIMENT"`.

Separate evidence-backed choices, reasonable creative interpretations, experiments, and user-preference choices. Do not force a rating where no relevant data exists.

---

## 3. Brand Personality / Tone Handling

- **Situation A — User provides brand personality/tone** (e.g., *"playful, casual, sedikit absurd"*):
  - Set `brand_direction.brand_voice.source = "USER_DEFINED"`.
  - Respect it without overriding. If it conflicts with market evidence or goal, surface the tension in `brand_voice.market_conflict_note` rather than replacing it.
- **Situation B — User has no defined brand personality**:
  - Set `brand_direction.brand_voice.source = "AI_RECOMMENDATION"`.
  - Recommend 2–4 tone adjectives grounded in category and audience tension, explicitly labeled as an AI recommendation.

---

## 4. Approval Lifecycle & Production Handoff

Lifecycle: `DRAFT` → `PROPOSED` → `USER_REVIEW` → `APPROVED` → `READY_FOR_PRODUCTION`.
`IN_PRODUCTION` and `COMPLETED` belong to `video-production` or downstream systems, not `creative-research`.

- Initial strategy generation MUST set:
  - `strategy_status`: `"PROPOSED"` (or `"USER_REVIEW"`)
  - `selected_direction_id`: `null`
  - `user_approval.approved`: `false`
  - `user_approval.approved_direction_id`: `null`
  - `user_approval.approved_scope`: `[]`
  - `production_handoff.ready`: `false` on all directions.
- After explicit user selection and scope approval:
  - Set `strategy_status`: `"APPROVED"`
  - Set `selected_direction_id` and `user_approval.approved_direction_id` to the same `dir_*`
  - Set `user_approval.approved`: `true`, real `approved_at`, `approval_source`, and non-empty `approved_scope`
  - Keep `production_handoff.ready`: `false` until a separate downstream handoff approval.
- Set `strategy_status`: `"READY_FOR_PRODUCTION"` only after the approved direction is fully prepared for downstream handoff; set `production_handoff.ready`: `true` on that direction only.
- Changing angle, core message, strategic positioning, approved brand voice, selected direction, or any other approved-scope field invalidates approval. Set approval false, clear or replace its binding, and request approval again.
- A production tier override is allowed. Record `selected_production_tier` and `override_risk`; do not relabel experimental execution as evidence-backed.
- `video-production` (`screenwriter`) MUST only produce a direction where `production_handoff.ready == true` and all approval bindings match.
- Before approval, show human-readable preview containing direction, angle, core message, all execution dimensions, brand voice, CTA, production tier, duration, ratio, guardrails, limitations, and scope values. A field name without its value is invalid preview output.
- Direction selection is a user-facing stop checkpoint. Show detailed directions and wait for free-text reply (nama/nomor arah, `bandingkan`, atau `revisi`). Selection then sets temporary `selected_direction_id`; it leaves `strategy_status: PROPOSED`, `user_approval.approved: false`, and handoff closed.
- Approval is also a stop checkpoint. Show complete preview, then wait for explicit text (`Setujui`, `Ya, setuju`, or `Saya setuju`). Do not use a question-only interaction or treat a positive comment as approval.
- Approval must include `approved_strategy_version`, `approval_actor: USER`, full production scope, and validator-generated `approved_direction_fingerprint`. Any fingerprint mismatch invalidates approval. Positive comments or direction selection are not approval.
- Before approval, runtime must emit user-facing research summary, diagnosis, direction list, and a concept brief. If user revises audience, product role, tone, CTA, execution preference, core message, claim boundary, or production tier, reset approval and regenerate affected outputs.
