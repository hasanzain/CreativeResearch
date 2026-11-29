#!/usr/bin/env python3
"""Validate creative-strategy.json contract and run scenario checks (stdlib only)."""

import copy
import json
import sys
from pathlib import Path

REQUIRED_TOP_KEYS = [
    "meta",
    "strategy_status",
    "selected_direction_id",
    "user_approval",
    "input_context",
    "creative_mode",
    "creative_diagnosis",
    "audience_tension",
    "research_signals",
    "creative_opportunities",
    "brand_direction",
    "creative_territories",
    "format_options",
    "recommended_directions",
    "validated_user_idea",
    "risk_and_boundaries",
    "data_gaps",
    "user_decision_points",
]

EVIDENCE_ORDER = {"EXPLORATORY": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3}
EXEC_DIMS = (
    "content_type",
    "narrative_structure",
    "presentation_mode",
    "visual_treatment",
    "tone",
    "audio_treatment",
)
VALID_SOURCE_TYPES = {
    "VIDEO_CONTENT",
    "VIDEO_METRIC",
    "AGGREGATED_METRIC",
    "COMMENT",
    "SEARCH_DEMAND",
    "COMPETITOR_REVIEW",
    "DATA_GAP",
    "UPSTREAM_ANALYSIS",
    "UPSTREAM_HYPOTHESIS",
    "USER_INPUT",
}
VALID_EVIDENCE_TIERS = {
    "TIER_1_OWN_CONVERTING",
    "TIER_2_CUSTOMER_VOICE",
    "TIER_3_COMPETITOR_LONGEVITY",
    "TIER_4_ORGANIC_TRACTION",
    "TIER_5_ADJACENT_PATTERN",
    "TIER_6_INTERNAL_HYPOTHESIS",
}
VALID_PRODUCTION_TIERS = {"LOW_FI_TEST", "ITERATION", "FULL_PRODUCTION"}


def validate_strategy(data: dict) -> list[str]:
    errors: list[str] = []

    for key in REQUIRED_TOP_KEYS:
        if key not in data:
            errors.append(f"Missing required top-level key: {key}")
    if errors:
        return errors

    mode = data["creative_mode"]
    if mode not in {"EXPLORE", "ADAPT", "VALIDATE"}:
        errors.append(f"Invalid creative_mode: {mode}")

    if mode == "VALIDATE":
        v = data["validated_user_idea"]
        if not isinstance(v, dict):
            errors.append("VALIDATE mode requires non-null validated_user_idea object")
        else:
            for k in (
                "original_idea",
                "supported_by_research",
                "unsupported_assumptions",
                "risks",
                "opportunities_to_strengthen",
                "recommended_refinement",
                "preserves_user_intent",
            ):
                if k not in v:
                    errors.append(f"validated_user_idea missing '{k}'")
            if v.get("preserves_user_intent") is not True:
                errors.append("validated_user_idea.preserves_user_intent must be true")
    elif data["validated_user_idea"] is not None:
        errors.append(f"{mode} mode must have validated_user_idea = null")

    sig_ids = {s["id"] for s in data["research_signals"] if "id" in s}
    ten_ids = {t["id"] for t in data["audience_tension"] if "id" in t}
    ter_ids = {t["id"] for t in data["creative_territories"] if "id" in t}
    dir_ids = {d["id"] for d in data["recommended_directions"] if "id" in d}

    # Source traceability & tiering checks
    for sig in data["research_signals"]:
        if sig.get("evidence_tier") not in VALID_EVIDENCE_TIERS:
            errors.append(f"Signal {sig.get('id')} invalid evidence_tier: {sig.get('evidence_tier')}")
        ev_list = sig.get("evidence", [])
        if not isinstance(ev_list, list) or not ev_list:
            errors.append(f"Signal {sig.get('id')} must have non-empty evidence list")
            continue
        for idx, ev in enumerate(ev_list):
            if not isinstance(ev, dict):
                errors.append(f"Signal {sig.get('id')} evidence[{idx}] must be an object for traceability")
                continue
            ref = ev.get("source_ref")
            if not isinstance(ref, dict):
                errors.append(f"Signal {sig.get('id')} evidence[{idx}] missing source_ref")
                continue
            if not ref.get("artifact") or not ref.get("json_pointer"):
                errors.append(f"Signal {sig.get('id')} evidence[{idx}] source_ref needs artifact and json_pointer")
            if ref.get("source_type") not in VALID_SOURCE_TYPES:
                errors.append(f"Signal {sig.get('id')} evidence[{idx}] invalid source_type: {ref.get('source_type')}")
            if not isinstance(ref.get("source_video_ids"), list):
                errors.append(f"Signal {sig.get('id')} evidence[{idx}] source_video_ids must be a list")
            if "observation" not in ev:
                errors.append(f"Signal {sig.get('id')} evidence[{idx}] missing observation")
            if not isinstance(ev.get("limitations"), list):
                errors.append(f"Signal {sig.get('id')} evidence[{idx}] missing limitations list")
        if "limitations" not in sig or not isinstance(sig["limitations"], list):
            errors.append(f"Signal {sig.get('id')} missing limitations list")

    account_stage = data["input_context"].get("account_stage")
    first_party = data["input_context"].get("first_party_evidence", [])
    if account_stage == "SCALING" and not first_party:
        errors.append("account_stage=SCALING requires non-empty first_party_evidence")
    if account_stage == "EXPLORATION" and not isinstance(first_party, list):
        errors.append("input_context.first_party_evidence must be a list")

    for claim in data["brand_direction"].get("claims_guardrails", []):
        if claim.get("status") == "REQUIRES_VERIFICATION" and claim.get("allowed_in_production_copy") is not False:
            errors.append(f"Unverified claim cannot be allowed in production copy: {claim.get('claim')}")

    for opp in data["creative_opportunities"]:
        for sid in opp.get("supporting_signal_ids", []):

            if sid not in sig_ids:
                errors.append(f"Opportunity {opp.get('id')} references unknown signal {sid}")

    if not (1 <= len(data["creative_territories"]) <= 5):
        errors.append("creative_territories must contain 1 to 5 items")

    for ter in data["creative_territories"]:
        if ter.get("audience_tension_id") not in ten_ids:
            errors.append(f"Territory {ter.get('id')} references unknown tension {ter.get('audience_tension_id')}")
        for sid in ter.get("supporting_signal_ids", []):
            if sid not in sig_ids:
                errors.append(f"Territory {ter.get('id')} references unknown signal {sid}")

    for fmt in data["format_options"]:
        if fmt.get("territory_id") not in ter_ids:
            errors.append(f"Format option {fmt.get('id')} references unknown territory {fmt.get('territory_id')}")
        ce = fmt.get("creative_execution", {})
        for dim in EXEC_DIMS:
            if not ce.get(dim):
                errors.append(f"Format option {fmt.get('id')} creative_execution missing '{dim}'")
        execution_evidence = fmt.get("execution_evidence")
        if not isinstance(execution_evidence, dict) or set(execution_evidence) != set(EXEC_DIMS):
            errors.append(f"Format option {fmt.get('id')} must rate all execution dimensions")
        else:
            for dim, item in execution_evidence.items():
                if not isinstance(item, dict) or item.get("evidence_strength") not in set(EVIDENCE_ORDER) | {"NOT_EVALUATED"}:
                    errors.append(f"Format option {fmt.get('id')} invalid execution_evidence for '{dim}'")

    for d in data["recommended_directions"]:
        if d.get("territory_id") not in ter_ids:
            errors.append(f"Direction {d.get('id')} references unknown territory {d.get('territory_id')}")
        ce = d.get("creative_execution", {})
        for dim in EXEC_DIMS:
            if not ce.get(dim):
                errors.append(f"Direction {d.get('id')} creative_execution missing '{dim}'")
        execution_evidence = d.get("execution_evidence")
        if not isinstance(execution_evidence, dict) or set(execution_evidence) != set(EXEC_DIMS):
            errors.append(f"Direction {d.get('id')} must rate all execution dimensions")
        else:
            for dim, item in execution_evidence.items():
                if not isinstance(item, dict) or item.get("evidence_strength") not in set(EVIDENCE_ORDER) | {"NOT_EVALUATED"}:
                    errors.append(f"Direction {d.get('id')} invalid execution_evidence for '{dim}'")
        ev = d.get("evidence_strength")
        conf = d.get("creative_confidence")
        if ev not in EVIDENCE_ORDER or conf not in EVIDENCE_ORDER:
            errors.append(f"Direction {d.get('id')} invalid evidence_strength ({ev}) or creative_confidence ({conf})")
        elif EVIDENCE_ORDER[conf] > EVIDENCE_ORDER[ev]:
            errors.append(f"Direction {d.get('id')} creative_confidence ({conf}) exceeds evidence_strength ({ev})")
        if d.get("strategic_fit") not in {"HIGH", "MEDIUM", "LOW"}:
            errors.append(f"Direction {d.get('id')} invalid strategic_fit: {d.get('strategic_fit')}")
        th = d.get("test_hypothesis", {})
        for k in ("hypothesis", "isolated_variable", "target_metric", "pass_signal"):
            if not isinstance(th, dict) or k not in th:
                errors.append(f"Direction {d.get('id')} test_hypothesis missing '{k}'")
        handoff = d.get("production_handoff", {})
        for key in ("recommended_production_tier", "selected_production_tier"):
            if handoff.get(key) not in VALID_PRODUCTION_TIERS:
                errors.append(f"Direction {d.get('id')} invalid {key}: {handoff.get(key)}")
        if handoff.get("user_override_allowed") is not True:
            errors.append(f"Direction {d.get('id')} production_handoff.user_override_allowed must be true")
        if handoff.get("direction_id") != d.get("id"):
            errors.append(f"Direction {d.get('id')} production_handoff.direction_id must match direction id")
        th = d.get("test_hypothesis", {})
        mp = th.get("measurement_plan") if isinstance(th, dict) else None
        if not isinstance(mp, dict):
            errors.append(f"Direction {d.get('id')} test_hypothesis missing measurement_plan")
        else:
            for key in ("target_metric", "baseline", "measurement_window", "minimum_sample", "data_source", "pass_signal", "guardrail_metric", "measurement_availability"):
                if key not in mp:
                    errors.append(f"Direction {d.get('id')} measurement_plan missing '{key}'")

    # Approval lifecycle consistency
    status = data["strategy_status"]
    sel = data["selected_direction_id"]
    approval = data["user_approval"]
    approved = approval.get("approved")
    approved_id = approval.get("approved_direction_id")
    approved_scope = approval.get("approved_scope", [])
    ready_dirs = [d["id"] for d in data["recommended_directions"] if d.get("production_handoff", {}).get("ready")]

    if status in {"APPROVED", "READY_FOR_PRODUCTION"}:
        if not approved:
            errors.append(f"strategy_status={status} requires user_approval.approved=true")
        if sel not in dir_ids or approved_id != sel:
            errors.append(f"strategy_status={status} requires selected_direction_id and approved_direction_id to match a direction")
        if not approved_scope:
            errors.append(f"strategy_status={status} requires non-empty user_approval.approved_scope")
        if ready_dirs != [sel]:
            errors.append(f"strategy_status={status} requires production_handoff.ready=true only on selected_direction_id ({sel})")
        for d in data["recommended_directions"]:
            if d.get("production_handoff", {}).get("ready") and d.get("production_handoff", {}).get("direction_id") != approved_id:
                errors.append(f"Direction {d.get('id')} handoff does not match approved direction {approved_id}")
    else:
        if approved:
            errors.append(f"strategy_status={status} cannot have user_approval.approved=true")
        if approved_id is not None or approved_scope:
            errors.append(f"strategy_status={status} must have no active approved direction or scope")
        if ready_dirs:
            errors.append(f"strategy_status={status} must have production_handoff.ready=false on all directions")

    if status == "READY_FOR_PRODUCTION" and not approved:
        errors.append("READY_FOR_PRODUCTION requires active approval")
    if status not in {"APPROVED", "READY_FOR_PRODUCTION"} and any(d.get("production_handoff", {}).get("ready") for d in data["recommended_directions"]):
        errors.append("Unapproved strategy cannot contain ready production handoff")
    for d in data["recommended_directions"]:
        handoff = d.get("production_handoff", {})
        if handoff.get("selected_production_tier") != handoff.get("recommended_production_tier") and not handoff.get("override_risk"):
            errors.append(f"Direction {d.get('id')} production-tier override requires override_risk")

    meta = data["meta"]
    for key in ("strategy_id", "research_run_id", "strategy_version", "created_at", "updated_at"):
        if not meta.get(key) or "YYYY" in str(meta.get(key)):
            errors.append(f"meta.{key} must contain a real value")
    if meta.get("updated_at") < meta.get("created_at"):
        errors.append("meta.updated_at must not precede meta.created_at")
    for d in data["recommended_directions"]:
        if d.get("production_handoff", {}).get("direction_id") != d.get("id"):
            errors.append(f"Direction {d.get('id')} handoff direction_id mismatch")

    if data["input_context"].get("account_stage") == "SCALING" and not data["input_context"].get("first_party_evidence"):
        errors.append("SCALING cannot be justified without first-party evidence")
    if data["input_context"].get("account_stage") == "EXPLORATION" and data["input_context"].get("first_party_evidence") is None:
        errors.append("EXPLORATION input must include first_party_evidence list")


    ic = data["input_context"]
    bv = data["brand_direction"]["brand_voice"]
    has_user_brand = bool(ic.get("existing_brand_personality") or ic.get("existing_tone"))
    expected_source = "USER_DEFINED" if has_user_brand else "AI_RECOMMENDATION"
    if bv.get("source") != expected_source:
        errors.append(f"brand_voice.source is {bv.get('source')}, expected {expected_source}")

    return errors


def run_structural_tests() -> int:
    root = Path(__file__).resolve().parent.parent
    template = json.loads((root / "templates" / "creative-strategy.template.json").read_text(encoding="utf-8"))
    wowin_out = json.loads((root / "examples" / "wowin-explore-output.json").read_text(encoding="utf-8"))
    assert not validate_strategy(template), f"Template structural validation failed: {validate_strategy(template)}"
    assert not validate_strategy(wowin_out), f"Wowin structural validation failed: {validate_strategy(wowin_out)}"
    print("STRUCTURAL VALIDATION PASSED: template + Wowin output")
    return 0


def run_reasoning_tests() -> int:
    root = Path(__file__).resolve().parent.parent
    wowin_in = json.loads((root / "examples" / "wowin-research-input.json").read_text(encoding="utf-8"))
    wowin_out = json.loads((root / "examples" / "wowin-explore-output.json").read_text(encoding="utf-8"))
    assert wowin_in["factual_metrics"]["wowin_creator_video_plays"] == 45400
    assert wowin_out["creative_mode"] == "EXPLORE"
    assert wowin_out["strategy_status"] == "PROPOSED"
    assert wowin_out["input_context"]["account_stage"] == "EXPLORATION"
    assert wowin_out["brand_direction"]["brand_voice"]["source"] == "AI_RECOMMENDATION"
    assert all(c["status"] == "REQUIRES_VERIFICATION" and not c["allowed_in_production_copy"] for c in wowin_out["brand_direction"]["claims_guardrails"])
    assert wowin_out["recommended_directions"][2]["creative_execution"]["visual_treatment"] == "cinematic"
    assert wowin_out["recommended_directions"][2]["execution_evidence"]["visual_treatment"]["evidence_strength"] == "EXPLORATORY"
    assert wowin_out["research_signals"][3]["evidence"][0]["source_ref"]["source_type"] == "AGGREGATED_METRIC"
    assert wowin_out["research_signals"][1]["evidence"][2]["source_ref"]["source_video_ids"] == ["comp_promo_01", "comp_bundle_02"]
    scaling = copy.deepcopy(wowin_out)
    scaling["input_context"]["account_stage"] = "SCALING"
    assert validate_strategy(scaling), "Competitor-only performance must not qualify for SCALING"
    approved = copy.deepcopy(wowin_out)
    approved["strategy_status"] = "APPROVED"
    approved["selected_direction_id"] = "dir_1"
    approved["user_approval"] = {
        "approved": True,
        "approval_source": "USER_SELECTION",
        "approved_direction_id": "dir_1",
        "approved_at": "2026-11-29T01:00:00Z",
        "approved_scope": ["creative_angle", "creative_execution"],
        "invalidated_reason": None,
        "notes": None,
    }
    approved["recommended_directions"][0]["production_handoff"]["ready"] = True
    mismatch = copy.deepcopy(approved)
    mismatch["selected_direction_id"] = "dir_2"
    assert validate_strategy(mismatch), "Direction B must not inherit Direction A approval"
    print("REASONING EVALUATION PASSED: Wowin interpretation + guardrails")
    return 0


def run_self_tests() -> int:
    root = Path(__file__).resolve().parent.parent
    template = json.loads((root / "templates" / "creative-strategy.template.json").read_text(encoding="utf-8"))
    wowin_in = json.loads((root / "examples" / "wowin-research-input.json").read_text(encoding="utf-8"))
    wowin_out = json.loads((root / "examples" / "wowin-explore-output.json").read_text(encoding="utf-8"))

    assert not validate_strategy(template), f"Template failed: {validate_strategy(template)}"
    assert not validate_strategy(wowin_out), f"Wowin output failed: {validate_strategy(wowin_out)}"
    assert wowin_in["factual_metrics"]["wowin_creator_video_plays"] == 45400

    # Test 1: EXPLORE
    assert wowin_out["creative_mode"] == "EXPLORE"
    assert wowin_out["strategy_status"] == "PROPOSED"

    # Test 2: ADAPT (cinematic)
    adapt = copy.deepcopy(wowin_out)
    adapt["creative_mode"] = "ADAPT"
    adapt["input_context"]["user_format_preference"] = "cinematic"
    assert not validate_strategy(adapt)
    cinematic_fmt = next(f for f in adapt["format_options"] if f["creative_execution"]["visual_treatment"] == "cinematic")
    assert cinematic_fmt["evidence_for_angle"] == "MEDIUM"
    assert cinematic_fmt["evidence_for_format"] == "EXPLORATORY"

    # Test 3: VALIDATE + parallel execution preference preserved
    val = copy.deepcopy(wowin_out)
    val["creative_mode"] = "VALIDATE"
    val["input_context"]["user_creative_idea"] = "Ibu memasak untuk anaknya menggunakan Wowin"
    val["input_context"]["user_execution_preferences"] = {"visual_treatment": "cinematic"}
    val["validated_user_idea"] = {
        "original_idea": "Ibu memasak untuk anaknya menggunakan Wowin",
        "supported_by_research": ["Konteks masakan rumahan selaras dengan rasa akrab"],
        "unsupported_assumptions": ["Adegan ibu-anak spesifik belum teruji di sampel outlier"],
        "risks": ["Hook emosional lambat bisa menurunkan retensi 3 detik pertama"],
        "opportunities_to_strengthen": ["Buka dengan momen sensori tuang kecap kental + info cara beli/COD"],
        "recommended_refinement": "Pertahankan cerita ibu memasak untuk anak, percepat hook sensori di 3 detik awal",
        "preserves_user_intent": True,
    }
    assert not validate_strategy(val)

    # Test 4: Existing brand personality respected
    brand = copy.deepcopy(wowin_out)
    brand["input_context"]["existing_brand_personality"] = "playful, casual, sedikit absurd"
    brand["brand_direction"]["brand_voice"] = {
        "source": "USER_DEFINED",
        "tone": ["playful", "casual", "sedikit absurd"],
        "reasoning": "Mempertahankan kepribadian brand yang ditetapkan pengguna.",
        "evidence_strength": "MEDIUM",
        "market_conflict_note": None,
    }
    assert not validate_strategy(brand)

    # Test 5: No brand personality -> labeled AI_RECOMMENDATION
    assert wowin_out["brand_direction"]["brand_voice"]["source"] == "AI_RECOMMENDATION"

    # Test 6: Weak evidence rejects inflated creative_confidence
    weak = copy.deepcopy(wowin_out)
    weak["recommended_directions"][0]["evidence_strength"] = "LOW"
    weak["recommended_directions"][0]["creative_confidence"] = "HIGH"
    assert validate_strategy(weak), "Expected confidence hierarchy error for LOW evidence + HIGH confidence"

    # Test 7: Unsupported format (anime) -> multidimensional creative_execution
    anime = copy.deepcopy(wowin_out)
    anime["creative_mode"] = "ADAPT"
    anime["input_context"]["user_format_preference"] = "anime"
    anime["format_options"].append({
        "id": "fmt_anime",
        "territory_id": "ter_1",
        "format_label": "Anime nostalgic storytelling",
        "creative_execution": {
            "content_type": "food_demonstration",
            "narrative_structure": "storytelling",
            "presentation_mode": "POV",
            "visual_treatment": "anime",
            "tone": "warm_relatable",
            "audio_treatment": "voiceover_natural",
        },
        "strategic_role": "Distinctive stylized storytelling",
        "works_with_territory": True,
        "evidence_for_angle": "MEDIUM",
        "evidence_for_format": "EXPLORATORY",
        "execution_evidence": {
            "content_type": {"evidence_strength": "MEDIUM", "basis": "Food demonstration appears in the sampled video."},
            "narrative_structure": {"evidence_strength": "MEDIUM", "basis": "Storytelling is inferred from the sampled transcript."},
            "presentation_mode": {"evidence_strength": "NOT_EVALUATED", "basis": "No relevant source."},
            "visual_treatment": {"evidence_strength": "EXPLORATORY", "basis": "Anime is user-requested and absent from observed research."},
            "tone": {"evidence_strength": "MEDIUM", "basis": "Warm tone is inferred from the sampled transcript."},
            "audio_treatment": {"evidence_strength": "NOT_EVALUATED", "basis": "No relevant source."}
        },
        "is_experimental_format": True,
        "reasoning": "Sudut nostalgia didukung sinyal awal, tetapi visual treatment anime belum punya bukti di riset kategori.",
    })
    assert not validate_strategy(anime)

    # Test 8: Approval lifecycle transitions & guardrails
    approved = copy.deepcopy(wowin_out)
    approved["strategy_status"] = "APPROVED"
    approved["selected_direction_id"] = "dir_1"
    approved["user_approval"] = {
        "approved": True,
        "approval_source": "USER_SELECTION",
        "approved_direction_id": "dir_1",
        "approved_at": "2026-11-29T01:00:00Z",
        "approved_scope": ["creative_angle", "creative_execution", "brand_voice"],
        "invalidated_reason": None,
        "notes": "Approved for production",
    }
    assert validate_strategy(approved), "Expected error when APPROVED but production_handoff.ready is still false"
    approved["recommended_directions"][0]["production_handoff"]["ready"] = True
    assert not validate_strategy(approved)

    # Test 9: Competitor-only evidence cannot qualify for SCALING
    scaling = copy.deepcopy(wowin_out)
    scaling["input_context"]["account_stage"] = "SCALING"
    assert validate_strategy(scaling), "Expected SCALING to require first-party evidence"

    # Test 10: A different selected direction cannot inherit approval
    mismatch = copy.deepcopy(approved)
    mismatch["selected_direction_id"] = "dir_2"
    assert validate_strategy(mismatch), "Expected approval binding mismatch"

    print("ALL 10 SCENARIO TESTS + TEMPLATE + WOWIN FIXTURE PASSED")
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: validate_strategy.py <path/to/creative-strategy.json> | --self-test | --structural-test | --reasoning-test")
        return 2
    if sys.argv[1] == "--self-test":
        return run_self_tests()
    if sys.argv[1] == "--structural-test":
        return run_structural_tests()
    if sys.argv[1] == "--reasoning-test":
        return run_reasoning_tests()

    target = Path(sys.argv[1])
    data = json.loads(target.read_text(encoding="utf-8"))
    errors = validate_strategy(data)
    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        return 1
    print(f"VALID: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
