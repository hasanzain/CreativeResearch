# Evidence Hierarchy, Traceability, & Rubric

## 1. Epistemic Layers (Mandatory Separation)

Never collapse these layers into one statement:

| Layer | Definition | Example |
|---|---|---|
| `FACT` | Directly observed metric, comment, or data point from `market-research` | "Video `wowin_creator_01` received 45.4k plays and 5.85% ER; category median ER is 0.59%." |
| `INSIGHT` | Pattern derived by synthesizing 2+ facts | "High-reach competitor videos rely on price/promo/bundling, while organic taste engagement outperforms category median ER." |
| `HYPOTHESIS` | Plausible causal explanation or human tension not yet proven | "Shoppers may value reliable savory taste without complex cooking steps more than chasing the cheapest bottle." |
| `OPPORTUNITY` | Strategic opening derived from signal + gap | "Differentiate on nostalgic, familiar taste rather than entering a low-margin price war." |
| `RECOMMENDATION` | Actionable strategic direction backed by `HIGH`/`MEDIUM` evidence | "Lead with familiar street-food/home-cooking taste cues + clear COD/store availability." |
| `EXPERIMENT` | Creative extension where angle or execution lacks direct proof | "Test the nostalgia angle in an anime or cinematic visual treatment to measure retention." |

---

## 2. Source Traceability (Mandatory)

Every `research_signals[]` item MUST attach structured `evidence[]` entries and `limitations[]`:
- `source_ref.artifact`: research artifact name
- `source_ref.json_pointer`: deterministic JSON Pointer or equivalent path into that artifact
- `source_ref.source_type`: `VIDEO_CONTENT | VIDEO_METRIC | AGGREGATED_METRIC | COMMENT | SEARCH_DEMAND | COMPETITOR_REVIEW | DATA_GAP | UPSTREAM_ANALYSIS | UPSTREAM_HYPOTHESIS | USER_INPUT`
- `source_ref.source_video_ids`: zero or more IDs; empty for aggregate, search, cross-video, and gap evidence
- `source_ref.source_url`: URL when available, otherwise `null`
- `observation`: exact value or concise observed quote
- `limitations`: explicit limits for this evidence item

Use one evidence item per material source. Keep `source_video_ids` plural when an observation aggregates multiple videos. Do not invent a video ID for category metrics, search data, cross-video comments, or missing data.

---

## 3. Six-Tier Source Hierarchy & Six-Factor Evidence Rubric

### 3.1. Business Signal Tiering (Rank Evidence by Commercial Reliability)
| Tier | Source Type | Implication |
|---|---|---|
| `TIER_1_OWN_CONVERTING` | Own account ads/content with proven sales/conversions | Strongest — iterate and scale |
| `TIER_2_CUSTOMER_VOICE` | Recurring buyer words from reviews, comments, or support | Strong — build messaging & objection handling |
| `TIER_3_COMPETITOR_LONGEVITY` | Competitor ads active 60+ days (longevity proxy) | Good — adapt underlying angle, never clone |
| `TIER_4_ORGANIC_TRACTION` | Unpaid niche organic outlier (e.g., 1 creator video with 5.85% ER) | Moderate — cap at `MEDIUM`; validate cheaply first (`LOW_FI_TEST`) |
| `TIER_5_ADJACENT_PATTERN` | Pattern borrowed from adjacent category | Weak — cap at `LOW`; keep exploratory until corroborated |
| `TIER_6_INTERNAL_HYPOTHESIS` | Internal idea/guess without external data | Weakest — cap at `EXPLORATORY`; test low-fi or drop |

### 3.2. Six-Factor Quality Rubric
Evaluate `evidence_strength` using 6 factors—never count metrics from the same video as independent signals:
1. **Quantity**: Number of distinct sources/videos/comments supporting the pattern.
2. **Independence**: Distinct creators, audiences, or data types (1 video's ER + comments = 1 source, not 2 independent signals).
3. **Consistency**: Whether the pattern repeats across multiple samples.
4. **Quality**: Completeness of transcript/OCR/metrics.
5. **Representativeness**: Category pattern vs isolated outlier.
6. **Recency**: How recent the sampled content is.

Evidence caps are hard rules, not presentation guidance. Multiple metrics or comments from one video remain one independent source.

Separate three distinct assessments on every `recommended_directions[]` item:
- `evidence_strength` (`HIGH | MEDIUM | LOW | EXPLORATORY`): Strength of market data backing the direction.
- `strategic_fit` (`HIGH | MEDIUM | LOW`): Fit with product, brand voice, and user goal.
- `creative_confidence` (`HIGH | MEDIUM | LOW | EXPLORATORY`): Qualitative confidence that this direction is a sound strategic bet. **Must never exceed `evidence_strength`** (`HIGH >= MEDIUM >= LOW >= EXPLORATORY`). Qualitative labels replace arbitrary decimals to prevent false precision.

**Causal Discipline**:
- High ER or save rate != proven sales conversion (unless verified sales data exists).
- High competitor views + promo hook != proof that promo alone caused the views (account size, paid boost, hook quality, and algorithm timing confound).
- `SCALING` requires first-party performance evidence. Competitor performance is market context only and never qualifies the account for scaling.

---

## 4. Three-Layer Upstream Input Adapter (`market-research` → `creative-research`)

Separate incoming `market-research` fields into three trust tiers:
1. **Raw / Observed (`FACT`)**: `outlier_dataset[]` (`metrics`, `transcript_*`, `anchors`, `music`), `market_demand`, `audience_intelligence`, `factual_metrics`.
2. **Upstream Analysis (`INSIGHT`)**: `derived_insights[]`, `outlier_dataset[].derived`. Usable, but verify against raw observations.
3. **Upstream Hypotheses (`HYPOTHESIS`)**: `ai_inferred_hypotheses[]`. Treat as unverified hypotheses, never as facts.

If any expected layer or required source section is absent, output `input_quality: PARTIAL`, enumerate `missing_sections`, set `strategy_confidence_cap: LOW`, and preserve layer membership in `input_provenance`.

When `data_gaps_flagged` includes missing OCR (`ocr_pending_on_silent_videos` / `needs_ocr: true`), missing TikTok Shop ID data, or missing private retention (`watch_time_not_available`):
- Downgrade `evidence_strength` on affected claims.
- List each gap in `data_gaps[]` with `impact_on_strategy` and `mitigation`.
- If the gap itself informs a recommendation, cite it with `source_ref.source_type: DATA_GAP` and a pointer to the gap field.

---

## 5. Anti-Cloning Guardrail

Forbidden: `viral competitor video → copy hook → copy wording → swap product`
Required: `market pattern → underlying audience tension → strategic opportunity → original creative expression`
