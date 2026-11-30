#!/usr/bin/env python3
"""Validate creative-strategy.json contract and run scenario checks (stdlib only)."""

import copy
import hashlib
import json
import sys
from pathlib import Path


RESEARCH_SECTIONS = (
    "raw_comments",
    "source_manifest",
    "first_party_metrics",
)
RESEARCH_LAYERS = {
    "raw_observed": ("factual_metrics", "outlier_dataset", "market_demand", "audience_intelligence", "source_manifest"),
    "upstream_analysis": ("derived_insights",),
    "upstream_hypothesis": ("ai_inferred_hypotheses",),
}
TIER_CONFIDENCE_CAP = {
    "TIER_1_OWN_CONVERTING": "HIGH",
    "TIER_2_CUSTOMER_VOICE": "HIGH",
    "TIER_3_COMPETITOR_LONGEVITY": "HIGH",
    "TIER_4_ORGANIC_TRACTION": "MEDIUM",
    "TIER_5_ADJACENT_PATTERN": "LOW",
    "TIER_6_INTERNAL_HYPOTHESIS": "EXPLORATORY",
}
REQUIRED_PRODUCTION_SCOPE = {
    "creative_angle",
    "core_message",
    "creative_execution",
    "brand_voice",
    "cta_guidance",
    "production_tier",
}


REQUIRED_TOP_KEYS = [
    "meta",
    "strategy_status",
    "selected_direction_id",
    "user_approval",
    "input_quality",
    "missing_sections",
    "strategy_confidence_cap",
    "input_provenance",
    "experimental_directions",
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
VALID_RECOMMENDATION_STATUSES = {"PRIMARY_RECOMMENDATION", "SECONDARY_RECOMMENDATION", "SECONDARY_EXPERIMENT"}


def direction_fingerprint(direction: dict, approved_scope: list[str], brand_voice=None) -> str:
    handoff = direction.get("production_handoff", {})
    scoped = {
        "creative_angle": direction.get("direction"),
        "core_message": handoff.get("core_message"),
        "creative_execution": direction.get("creative_execution"),
        "brand_voice": brand_voice,
        "cta_guidance": handoff.get("cta_guidance"),
        "production_tier": handoff.get("selected_production_tier"),
    }
    payload = {key: scoped[key] for key in sorted(approved_scope) if key in scoped}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def validate_input_adapter(data: dict, artifact_root: Path, errors: list[str]) -> None:
    quality = data.get("input_quality")
    if quality not in {"COMPLETE", "PARTIAL"}:
        errors.append("input_quality must be COMPLETE or PARTIAL")
    if not isinstance(data.get("missing_sections"), list):
        errors.append("missing_sections must be a list")
    if quality == "COMPLETE" and data.get("missing_sections"):
        errors.append("COMPLETE input_quality cannot list missing_sections")
    if quality == "PARTIAL" and data.get("strategy_confidence_cap") != "LOW":
        errors.append("PARTIAL input_quality requires strategy_confidence_cap LOW")
    if data.get("strategy_confidence_cap") not in EVIDENCE_ORDER:
        errors.append("strategy_confidence_cap must be an evidence level")
    provenance = data.get("input_provenance")
    if not isinstance(provenance, dict) or set(provenance) != {"raw_observed", "upstream_analysis", "upstream_hypothesis"}:
        errors.append("input_provenance must separate raw_observed, upstream_analysis, and upstream_hypothesis")

    meta = data.get("meta", {})
    strategy_id = str(meta.get("strategy_id", ""))
    if "template" in strategy_id:
        return
    upstream_path = resolve_artifact(artifact_root, meta.get("upstream_source", ""))
    if not upstream_path.is_file():
        errors.append(f"Upstream research artifact not found: {meta.get('upstream_source')}")
        return
    try:
        payload = json.loads(upstream_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"Cannot load upstream research artifact {upstream_path}: {exc}")
        return
    expected = assess_research_payload(payload)
    for key in ("input_quality", "missing_sections", "strategy_confidence_cap", "input_provenance"):
        if data.get(key) != expected[key]:
            errors.append(f"{key} does not match upstream input adapter assessment")
    manifest = meta.get("research_run_manifest")
    if not isinstance(manifest, dict):
        errors.append("meta.research_run_manifest is required")
        return
    manifest_path = resolve_artifact(artifact_root, manifest.get("manifest_artifact", ""))
    if not manifest_path.is_file():
        errors.append(f"Research run manifest not found: {manifest.get('manifest_artifact')}")
        return
    try:
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"Cannot load research run manifest {manifest_path}: {exc}")
        return
    for key in ("research_run_id", "upstream_artifact_hash", "created_at", "query_set_hash"):
        if manifest.get(key) != manifest_data.get(key):
            errors.append(f"meta.research_run_manifest.{key} does not match manifest artifact")
    if manifest_data.get("upstream_artifact") and manifest_data["upstream_artifact"] != meta.get("upstream_source"):
        errors.append("research run manifest upstream_artifact does not match meta.upstream_source")
    actual_hash = hashlib.sha256(upstream_path.read_bytes()).hexdigest()
    if manifest.get("upstream_artifact_hash") != actual_hash:
        errors.append("meta.research_run_manifest.upstream_artifact_hash does not match upstream artifact")
    if meta.get("research_run_id") != manifest.get("research_run_id"):
        errors.append("meta.research_run_id must come from research run manifest")


def resolve_artifact(root: Path, artifact: str) -> Path:
    path = Path(artifact)
    if path.is_absolute():
        return path
    candidates = (root / path, Path(__file__).resolve().parent.parent / path)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def assess_research_payload(payload: dict) -> dict:
    missing = [section for section in RESEARCH_SECTIONS if section not in payload]
    provenance = {
        layer: [field for field in fields if field in payload]
        for layer, fields in RESEARCH_LAYERS.items()
    }
    missing.extend(layer for layer, fields in provenance.items() if not fields)
    return {
        "input_quality": "COMPLETE" if not missing else "PARTIAL",
        "missing_sections": missing,
        "strategy_confidence_cap": "HIGH" if not missing else "LOW",
        "input_provenance": provenance,
    }


def resolve_json_pointer(document, pointer: str):
    if pointer == "":
        return document
    if not pointer.startswith("/"):
        raise ValueError("JSON Pointer must start with '/'")
    value = document
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            value = value[int(token)]
        elif isinstance(value, dict) and token in value:
            value = value[token]
        else:
            raise KeyError(token)
    return value


def pointer_video_ids(document, pointer: str) -> set[str]:
    if pointer == "":
        return set()
    value = document
    ids: set[str] = set()
    for token in pointer[1:].split("/"):
        if isinstance(value, dict) and isinstance(value.get("video_id"), str):
            ids.add(value["video_id"])
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            value = value[int(token)]
        elif isinstance(value, dict) and token in value:
            value = value[token]
        else:
            break
    return ids


def json_values_equal(left, right) -> bool:
    return type(left) is type(right) and left == right


def collect_video_ids(value) -> set[str]:
    if isinstance(value, dict):
        ids = {value["video_id"]} if isinstance(value.get("video_id"), str) else set()
        for child in value.values():
            ids.update(collect_video_ids(child))
        return ids
    if isinstance(value, list):
        ids: set[str] = set()
        for child in value:
            ids.update(collect_video_ids(child))
        return ids
    return set()


def validate_evidence_provenance(ev: dict, signal_id: str, idx: int, artifact_root: Path, errors: list[str]) -> None:
    ref = ev.get("source_ref")
    if not isinstance(ref, dict):
        return
    artifact_path = resolve_artifact(artifact_root, ref.get("artifact", ""))
    pointer = ref.get("json_pointer")
    try:
        source_data = json.loads(artifact_path.read_text(encoding="utf-8"))
        resolved = resolve_json_pointer(source_data, pointer)
    except (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError, IndexError) as exc:
        errors.append(f"Signal {signal_id} evidence[{idx}] json_pointer does not resolve in {ref.get('artifact')}: {exc}")
        return
    if not json_values_equal(ev.get("observation"), resolved):
        errors.append(f"Signal {signal_id} evidence[{idx}] observation does not match {ref.get('artifact')}#{pointer}")
    declared_ids = set(ref.get("source_video_ids", []))
    resolved_ids = pointer_video_ids(source_data, pointer) | collect_video_ids(resolved)
    manifest_ids = set(source_data.get("source_manifest", {}).get(pointer, [])) if isinstance(source_data.get("source_manifest"), dict) else set()
    if declared_ids and not declared_ids.issubset(resolved_ids | manifest_ids):
        errors.append(f"Signal {signal_id} evidence[{idx}] source_video_ids do not match data at {ref.get('artifact')}#{pointer}")
    if declared_ids and isinstance(resolved, list) and all(isinstance(value, str) for value in resolved) and set(resolved) != declared_ids:
        errors.append(f"Signal {signal_id} evidence[{idx}] source_video_ids do not match data at {ref.get('artifact')}#{pointer}")
    if manifest_ids and declared_ids != manifest_ids:
        errors.append(f"Signal {signal_id} evidence[{idx}] source_video_ids do not match source_manifest at {ref.get('artifact')}#{pointer}")
    if ref.get("source_type") in {"AGGREGATED_METRIC", "SEARCH_DEMAND", "DATA_GAP"} and declared_ids:
        errors.append(f"Signal {signal_id} evidence[{idx}] {ref.get('source_type')} cannot declare source_video_ids")


def validate_execution_evidence(item: dict, owner: str, dim: str, sig_ids: set[str], errors: list[str]) -> None:
    if not isinstance(item, dict):
        errors.append(f"{owner} invalid execution_evidence for '{dim}'")
        return
    strength = item.get("evidence_strength")
    if strength not in set(EVIDENCE_ORDER) | {"NOT_EVALUATED"}:
        errors.append(f"{owner} invalid execution_evidence for '{dim}'")
        return
    if "source_signal_ids" not in item:
        errors.append(f"{owner} execution_evidence '{dim}' missing source_signal_ids")
    source_signal_ids = item.get("source_signal_ids", [])
    if not isinstance(source_signal_ids, list) or any(sid not in sig_ids for sid in source_signal_ids):
        errors.append(f"{owner} execution_evidence '{dim}' has unknown source_signal_ids")
    if strength == "NOT_EVALUATED" and source_signal_ids:
        errors.append(f"{owner} execution_evidence '{dim}' must not cite signals when NOT_EVALUATED")
    if strength in {"HIGH", "MEDIUM", "LOW"} and not source_signal_ids:
        errors.append(f"{owner} execution_evidence '{dim}' needs source_signal_ids or NOT_EVALUATED")
    if not item.get("basis"):
        errors.append(f"{owner} execution_evidence '{dim}' needs basis")


def validate_strategy(data: dict, artifact_root: Path | None = None) -> list[str]:
    errors: list[str] = []
    artifact_root = artifact_root or Path(__file__).resolve().parent.parent

    for key in REQUIRED_TOP_KEYS:
        if key not in data:
            errors.append(f"Missing required top-level key: {key}")
    if errors:
        return errors

    validate_input_adapter(data, artifact_root, errors)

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

    sig_by_id = {s["id"]: s for s in data["research_signals"] if "id" in s}
    sig_ids = set(sig_by_id)
    ten_ids = {t["id"] for t in data["audience_tension"] if "id" in t}
    ter_ids = {t["id"] for t in data["creative_territories"] if "id" in t}
    dir_ids = {d["id"] for d in data["recommended_directions"] if "id" in d}
    experimental_ids = data.get("experimental_directions")
    if not isinstance(experimental_ids, list) or any(direction_id not in dir_ids for direction_id in experimental_ids):
        errors.append("experimental_directions must list existing direction IDs")
    if not experimental_ids and "template" not in str(data.get("meta", {}).get("strategy_id", "")):
        errors.append("experimental_directions must identify experimental directions")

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
            if "template" not in str(data.get("meta", {}).get("strategy_id", "")):
                validate_evidence_provenance(ev, sig.get("id"), idx, artifact_root, errors)
        if "limitations" not in sig or not isinstance(sig["limitations"], list):
            errors.append(f"Signal {sig.get('id')} missing limitations list")
        tier_cap = TIER_CONFIDENCE_CAP.get(sig.get("evidence_tier"))
        if tier_cap and EVIDENCE_ORDER.get(sig.get("evidence_strength"), -1) > EVIDENCE_ORDER[tier_cap]:
            errors.append(f"Signal {sig.get('id')} evidence_strength exceeds {sig.get('evidence_tier')} cap of {tier_cap}")
        signal_text = f"{sig.get('signal', '')} {sig.get('creative_implication', '')}".lower()
        is_competitor = "competitor" in signal_text or any(ev.get("source_ref", {}).get("source_type") == "COMPETITOR_REVIEW" for ev in ev_list)
        if is_competitor and any(word in signal_text for word in ("conversion", "konversi", "sales", "penjualan")):
            errors.append(f"Signal {sig.get('id')} cannot treat competitor reach as conversion evidence")

    account_stage = data["input_context"].get("account_stage")
    first_party = data["input_context"].get("first_party_evidence", [])
    if account_stage == "SCALING" and not first_party:
        errors.append("account_stage=SCALING requires non-empty first_party_evidence")
    if account_stage == "EXPLORATION" and not isinstance(first_party, list):
        errors.append("input_context.first_party_evidence must be a list")
    if data.get("strategy_confidence_cap") == "LOW" and "template" not in str(data.get("meta", {}).get("strategy_id", "")):
        for direction in data["recommended_directions"]:
            if EVIDENCE_ORDER.get(direction.get("creative_confidence"), -1) > EVIDENCE_ORDER["LOW"]:
                errors.append(f"Direction {direction.get('id')} creative_confidence exceeds strategy_confidence_cap LOW")

    for claim in data["brand_direction"].get("claims_guardrails", []):
        if claim.get("status") == "REQUIRES_VERIFICATION":
            if claim.get("allowed_in_production_copy") is not False:
                errors.append(f"Unverified claim cannot be allowed in production copy: {claim.get('claim')}")
            if claim.get("verification_status") != "UNVERIFIED":
                errors.append(f"Claim {claim.get('claim')} must have verification_status=UNVERIFIED")
        elif claim.get("status") == "GROUNDED" and claim.get("verification_status") != "VERIFIED":
            errors.append(f"Grounded claim must have verification_status=VERIFIED: {claim.get('claim')}")
        if not claim.get("verification_owner") or not claim.get("required_evidence"):
            errors.append(f"Claim {claim.get('claim')} needs verification_owner and required_evidence")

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
                validate_execution_evidence(item, f"Format option {fmt.get('id')}", dim, sig_ids, errors)
            evaluated = [item.get("evidence_strength") for item in execution_evidence.values() if item.get("evidence_strength") != "NOT_EVALUATED"]
            if not evaluated and fmt.get("evidence_for_format") != "EXPLORATORY":
                errors.append(f"Format option {fmt.get('id')} must use EXPLORATORY format evidence when all dimensions are NOT_EVALUATED")
            if evaluated and EVIDENCE_ORDER.get(fmt.get("evidence_for_format"), -1) > max(EVIDENCE_ORDER.get(level, -1) for level in evaluated):
                errors.append(f"Format option {fmt.get('id')} evidence_for_format exceeds evaluated execution evidence")

    for d in data["recommended_directions"]:
        recommendation_status = d.get("recommendation_status")
        if recommendation_status not in VALID_RECOMMENDATION_STATUSES:
            errors.append(f"Direction {d.get('id')} has invalid recommendation_status: {recommendation_status}")
        if d.get("epistemic_type") == "EXPERIMENT":
            if d.get("id") not in experimental_ids or recommendation_status != "SECONDARY_EXPERIMENT":
                errors.append(f"Experimental direction {d.get('id')} must be listed in experimental_directions with SECONDARY_EXPERIMENT status")
        elif d.get("id") in experimental_ids or recommendation_status == "SECONDARY_EXPERIMENT":
            errors.append(f"Non-experimental direction {d.get('id')} cannot be listed as experimental")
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
                validate_execution_evidence(item, f"Direction {d.get('id')}", dim, sig_ids, errors)
        ev = d.get("evidence_strength")
        conf = d.get("creative_confidence")
        if ev not in EVIDENCE_ORDER or conf not in EVIDENCE_ORDER:
            errors.append(f"Direction {d.get('id')} invalid evidence_strength ({ev}) or creative_confidence ({conf})")
        elif EVIDENCE_ORDER[conf] > EVIDENCE_ORDER[ev]:
            errors.append(f"Direction {d.get('id')} creative_confidence ({conf}) exceeds evidence_strength ({ev})")
        territory = next((item for item in data["creative_territories"] if item.get("id") == d.get("territory_id")), None)
        territory_signal_ids = territory.get("supporting_signal_ids", []) if territory else []
        direction_caps = [
            TIER_CONFIDENCE_CAP[sig_by_id[signal_id].get("evidence_tier")]
            for signal_id in territory_signal_ids
            if signal_id in sig_by_id and sig_by_id[signal_id].get("evidence_tier") in TIER_CONFIDENCE_CAP
        ]
        if direction_caps:
            direction_cap = min(direction_caps, key=lambda level: EVIDENCE_ORDER[level])
            if EVIDENCE_ORDER.get(d.get("evidence_strength"), -1) > EVIDENCE_ORDER[direction_cap]:
                errors.append(f"Direction {d.get('id')} evidence_strength exceeds supporting tier cap of {direction_cap}")
            if EVIDENCE_ORDER.get(d.get("creative_confidence"), -1) > EVIDENCE_ORDER[direction_cap]:
                errors.append(f"Direction {d.get('id')} creative_confidence exceeds supporting tier cap of {direction_cap}")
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
        mp = th.get("measurement_plan") if isinstance(th, dict) else None
        if not isinstance(mp, dict):
            errors.append(f"Direction {d.get('id')} test_hypothesis missing measurement_plan")
        else:
            for key in ("target_metric", "baseline", "measurement_window", "minimum_sample", "minimum_sample_status", "data_source", "pass_signal", "guardrail_metric", "measurement_availability"):
                if key not in mp:
                    errors.append(f"Direction {d.get('id')} measurement_plan missing '{key}'")
            if mp.get("minimum_sample") is None and mp.get("minimum_sample_status") != "TO_BE_DEFINED_BEFORE_TEST":
                errors.append(f"Direction {d.get('id')} null minimum_sample requires TO_BE_DEFINED_BEFORE_TEST")
            if mp.get("minimum_sample") is not None and mp.get("minimum_sample_status") != "DEFINED":
                errors.append(f"Direction {d.get('id')} defined minimum_sample requires status DEFINED")

    # Approval lifecycle consistency
    meta = data["meta"]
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
        if not REQUIRED_PRODUCTION_SCOPE.issubset(set(approved_scope)):
            errors.append(f"strategy_status={status} approval scope must cover production fields")
        if approval.get("approval_actor") != "USER":
            errors.append(f"strategy_status={status} approval_actor must be USER")
        if approval.get("approved_strategy_version") != meta.get("strategy_version"):
            errors.append(f"strategy_status={status} approved_strategy_version must match meta.strategy_version")
        if approval.get("approval_source") not in {"USER_SELECTION", "USER_EXPERIMENTAL_OVERRIDE"}:
            errors.append(f"strategy_status={status} requires user approval source")
        if not approval.get("approved_at"):
            errors.append(f"strategy_status={status} requires approval timestamp")
        if status == "APPROVED" and ready_dirs:
            errors.append("strategy_status=APPROVED must keep production_handoff.ready=false")
        if status == "READY_FOR_PRODUCTION" and ready_dirs != [sel]:
            errors.append(f"strategy_status=READY_FOR_PRODUCTION requires production_handoff.ready=true only on selected_direction_id ({sel})")
        approved_direction = next((d for d in data["recommended_directions"] if d.get("id") == approved_id), None)
        expected_fingerprint = direction_fingerprint(
            approved_direction,
            approved_scope,
            data["brand_direction"].get("brand_voice"),
        ) if approved_direction else None
        if approval.get("approved_direction_fingerprint") != expected_fingerprint:
            errors.append(f"strategy_status={status} approved_direction_fingerprint does not match approved direction")
        for d in data["recommended_directions"]:
            if d.get("production_handoff", {}).get("ready") and d.get("production_handoff", {}).get("direction_id") != approved_id:
                errors.append(f"Direction {d.get('id')} handoff does not match approved direction {approved_id}")
    else:
        if approved:
            errors.append(f"strategy_status={status} cannot have user_approval.approved=true")
        if sel is not None and sel not in dir_ids:
            errors.append(f"strategy_status={status} selected_direction_id must reference a direction")
        if approved_id is not None or approved_scope:
            errors.append(f"strategy_status={status} must have no active approved direction or scope")
        for key in ("approval_source", "approved_at", "approved_strategy_version", "approval_actor", "approved_direction_fingerprint"):
            if approval.get(key) is not None:
                errors.append(f"strategy_status={status} must have no active approval audit field: {key}")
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

    if approval.get("approved_direction_id") and approval.get("approved_strategy_version") and approval.get("approved_direction_fingerprint"):
        approved_direction = next((d for d in data["recommended_directions"] if d.get("id") == approval.get("approved_direction_id")), None)
        if approved_direction and approval.get("approved_direction_fingerprint") != direction_fingerprint(
            approved_direction,
            approval.get("approved_scope", []),
            data["brand_direction"].get("brand_voice"),
        ):
            errors.append("Approval fingerprint mismatch indicates material strategy change; approval must be renewed")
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
            "content_type": {"evidence_strength": "MEDIUM", "basis": "Food demonstration appears in the sampled video.", "source_signal_ids": ["sig_1"]},
            "narrative_structure": {"evidence_strength": "NOT_EVALUATED", "basis": "Narrative structure is not directly measured.", "source_signal_ids": []},
            "presentation_mode": {"evidence_strength": "NOT_EVALUATED", "basis": "No relevant source.", "source_signal_ids": []},
            "visual_treatment": {"evidence_strength": "NOT_EVALUATED", "basis": "Anime is user-requested and absent from observed research.", "source_signal_ids": []},
            "tone": {"evidence_strength": "NOT_EVALUATED", "basis": "Tone is not directly measured.", "source_signal_ids": []},
            "audio_treatment": {"evidence_strength": "NOT_EVALUATED", "basis": "No relevant source.", "source_signal_ids": []}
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
        "approved_scope": sorted(REQUIRED_PRODUCTION_SCOPE),
        "approved_strategy_version": approved["meta"]["strategy_version"],
        "approval_actor": "USER",
        "approved_direction_fingerprint": direction_fingerprint(
            approved["recommended_directions"][0],
            sorted(REQUIRED_PRODUCTION_SCOPE),
            approved["brand_direction"]["brand_voice"],
        ),
        "invalidated_reason": None,
        "notes": "Approved for production",
    }
    assert not validate_strategy(approved), "APPROVED strategy may keep production_handoff.ready=false"
    approved["strategy_status"] = "READY_FOR_PRODUCTION"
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

    # Test 11: Semantic provenance rejects a false observation
    false_observation = copy.deepcopy(wowin_out)
    false_observation["research_signals"][0]["evidence"][0]["observation"] = "fabricated"
    assert validate_strategy(false_observation), "Expected semantic provenance mismatch"

    # Test 12: Tier caps reject inflated organic confidence
    tier_cap = copy.deepcopy(wowin_out)
    tier_cap["research_signals"][0]["evidence_strength"] = "HIGH"
    assert validate_strategy(tier_cap), "Expected TIER_4 confidence cap error"

    # Test 13: Claims require explicit verification ownership
    missing_claim_owner = copy.deepcopy(wowin_out)
    missing_claim_owner["brand_direction"]["claims_guardrails"][0]["verification_owner"] = ""
    assert validate_strategy(missing_claim_owner), "Expected missing claim verification owner error"

    # Test 14: Approval fingerprint rejects material direction changes
    changed_after_approval = copy.deepcopy(approved)
    changed_after_approval["recommended_directions"][0]["direction"] = "Changed after approval"
    assert validate_strategy(changed_after_approval), "Expected approval fingerprint mismatch"

    print("ALL 14 SCENARIO TESTS + TEMPLATE + WOWIN FIXTURE PASSED")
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
