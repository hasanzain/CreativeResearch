#!/usr/bin/env python3
"""Manage creative-research handoff, state, and artifact postconditions."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import secrets
import sys
import tempfile
import importlib.util
from datetime import datetime, timezone
from pathlib import Path


_VALIDATOR_PATH = Path(__file__).with_name("validate_strategy.py")
_VALIDATOR_SPEC = importlib.util.spec_from_file_location("creative_research_validator", _VALIDATOR_PATH)
if _VALIDATOR_SPEC is None or _VALIDATOR_SPEC.loader is None:
    raise RuntimeError(f"Cannot load validator: {_VALIDATOR_PATH}")
_VALIDATOR = importlib.util.module_from_spec(_VALIDATOR_SPEC)
_VALIDATOR_SPEC.loader.exec_module(_VALIDATOR)
direction_fingerprint = _VALIDATOR.direction_fingerprint
validate_strategy = _VALIDATOR.validate_strategy


STATES = (
    "START",
    "HANDOFF_RESOLVED",
    "INPUT_VALIDATED",
    "RESEARCH_SUMMARY_SHOWN",
    "CREATIVE_DIAGNOSIS_SHOWN",
    "DIRECTIONS_SHOWN",
    "WAITING_DIRECTION_SELECTION",
    "DIRECTION_SELECTED",
    "APPROVAL_PREVIEW_SHOWN",
    "WAITING_APPROVAL",
    "STRATEGY_APPROVED",
    "STRATEGY_SAVED",
    "VALIDATED",
    "PROPOSED_UNAPPROVED",
    "ABORTED_BY_USER",
    "END_WITH_PRODUCTION_CLOSED",
)
RESEARCH_SECTIONS = ("raw_comments", "source_manifest", "first_party_metrics")
RESEARCH_LAYERS = {
    "raw_observed": ("factual_metrics", "outlier_dataset", "market_demand", "audience_intelligence", "source_manifest"),
    "upstream_analysis": ("derived_insights",),
    "upstream_hypothesis": ("ai_inferred_hypotheses",),
}
VALID_STRATEGY_STATUSES = {"PROPOSED", "USER_REVIEW", "APPROVED", "READY_FOR_PRODUCTION"}
APPROVED_SCOPE = {
    "creative_angle",
    "core_message",
    "creative_execution",
    "brand_voice",
    "cta_guidance",
    "production_tier",
}
PLAIN_VALUES = {
    "food_demonstration": "demonstrasi penggunaan dalam masakan",
    "product_demo": "demonstrasi produk",
    "comparison": "perbandingan",
    "testimonial": "pengalaman pengguna",
    "street_interview": "wawancara di lapangan",
    "storytelling": "cerita berurutan",
    "mini_drama": "drama singkat",
    "problem_solution": "masalah lalu solusi",
    "before_after": "sebelum dan sesudah",
    "hook_proof_cta": "pembuka menarik, bukti, lalu ajakan",
    "UGC": "gaya pengguna biasa",
    "POV": "sudut pandang orang pertama",
    "talking_head": "orang berbicara langsung ke kamera",
    "voiceover_broll": "narasi suara dengan gambar pendukung",
    "cinematic": "visual sinematik",
    "raw_handheld": "visual natural dengan kamera tangan",
    "found_footage": "gaya rekaman dokumenter",
    "anime": "gaya animasi anime",
    "clean_studio": "visual rapi di studio",
    "warm_relatable": "hangat dan mudah dipahami",
    "warm_with_light_humor": "hangat dengan humor ringan",
    "playful_absurd": "ceria dan sedikit tidak biasa",
    "direct_practical": "langsung dan praktis",
    "natural_sound": "suara alami",
    "ASMR": "suara detail yang menenangkan",
    "trending_commerce_audio": "audio tren untuk jualan",
    "dialogue_led": "percakapan sebagai fokus utama",
    "voiceover_natural": "narasi suara alami",
    "AI_RECOMMENDATION": "rekomendasi sistem (AI_RECOMMENDATION)",
    "USER_DEFINED": "pilihan pengguna (USER_DEFINED)",
    "LOW_FI_TEST": "uji konsep sederhana berbiaya rendah (LOW_FI_TEST)",
    "ITERATION": "produksi percobaan lanjutan (ITERATION)",
    "FULL_PRODUCTION": "produksi penuh (FULL_PRODUCTION)",
    "PARTIAL": "sebagian data tersedia (PARTIAL)",
    "COMPLETE": "data utama tersedia (COMPLETE)",
    "LOW": "rendah (LOW)",
    "MEDIUM": "sedang (MEDIUM)",
    "HIGH": "kuat (HIGH)",
    "EXPLORATORY": "masih berupa eksplorasi (EXPLORATORY)",
    "UNVERIFIED": "belum terverifikasi (UNVERIFIED)",
    "VERIFIED": "sudah terverifikasi (VERIFIED)",
    "reply_led": "berbasis balasan komentar (reply-led)",
    "tiktok_shop_id_data_not_available": "data penjualan TikTok Shop tidak tersedia",
    "ocr_pending_on_high_view_competitor_videos": "tulisan dalam beberapa video belum dibaca",
    "watch_time_and_retention_not_available_private_studio": "data waktu tonton dan daya tahan menonton tidak tersedia",
}
PLAIN_LABELS = {
    "content_type": "Jenis konten (content type)",
    "narrative_structure": "Alur cerita (narrative structure)",
    "presentation_mode": "Cara penyampaian (presentation mode)",
    "visual_treatment": "Gaya visual (visual treatment)",
    "tone": "Suasana bahasa (tone)",
    "audio_treatment": "Perlakuan suara (audio treatment)",
}


def plain_term(value, include_technical=True):
    if value in (None, ""):
        return "Belum tersedia di sumber riset"
    if isinstance(value, list):
        return ", ".join(plain_term(item, include_technical) for item in value) if value else "Belum tersedia di sumber riset"
    if isinstance(value, dict):
        return "; ".join(f"{plain_term(key, include_technical)}: {plain_term(item, include_technical)}" for key, item in value.items())
    if value in PLAIN_VALUES:
        return PLAIN_VALUES[value] if include_technical else PLAIN_VALUES[value].split(" (")[0]
    if isinstance(value, str) and "_" in value:
        plain = value.replace("_", " ").lower()
        return f"{plain} ({value})" if include_technical else plain
    return str(value)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"Artifact not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"Artifact root must be an object: {path}")
    return value


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_manifest(payload_path: Path, manifest_path: Path) -> dict:
    payload = load_json(payload_path)
    manifest = load_json(manifest_path)
    required = ("research_run_id", "upstream_artifact_hash", "created_at", "query_set_hash")
    missing = [key for key in required if not manifest.get(key)]
    if missing:
        raise RuntimeError(f"Manifest missing required fields: {', '.join(missing)}")
    if str(manifest.get("status", "")).upper() == "BLOCKED":
        raise RuntimeError("Upstream research is BLOCKED")
    if manifest.get("upstream_artifact"):
        declared = Path(manifest["upstream_artifact"])
        candidates = (manifest_path.parent / declared, payload_path)
        if payload_path.resolve() not in {candidate.resolve() for candidate in candidates}:
            raise RuntimeError("Manifest upstream_artifact does not match payload path")
    actual_hash = sha256_file(payload_path)
    if manifest["upstream_artifact_hash"] != actual_hash:
        raise RuntimeError("Upstream artifact hash does not match manifest")
    return {
        "payload": payload,
        "manifest": manifest,
        "upstream_artifact": str(payload_path.resolve()),
        "upstream_artifact_hash": actual_hash,
        "manifest_path": str(manifest_path.resolve()),
    }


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


def new_run(output_root: Path, upstream: dict, artifact_root: Path) -> dict:
    run_id = f"creative-research-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"
    run_dir = output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    assessment = assess_research_payload(upstream["payload"])
    state = {
        "creative_run_id": run_id,
        "upstream_run_id": upstream["manifest"]["research_run_id"],
        "state": "HANDOFF_RESOLVED",
        "state_history": [{"state": "HANDOFF_RESOLVED", "at": utc_now()}],
        "last_user_visible_step": None,
        "selected_direction_id": None,
        "strategy_path": "creative-strategy.json",
        "upstream_artifact": upstream["upstream_artifact"],
        "upstream_artifact_hash": upstream["upstream_artifact_hash"],
        "manifest_path": upstream["manifest_path"],
        "artifact_root": str(artifact_root.resolve()),
        "input_quality": assessment["input_quality"],
        "missing_sections": assessment["missing_sections"],
        "strategy_confidence_cap": assessment["strategy_confidence_cap"],
        "updated_at": utc_now(),
    }
    write_json(run_dir / "execution-state.json", state)
    write_json(run_dir / "validation-result.json", {"status": "NOT_RUN", "errors": []})
    transition_state(run_dir, "INPUT_VALIDATED")
    user_outputs = write_user_facing_outputs(run_dir)
    transition_state(run_dir, "RESEARCH_SUMMARY_SHOWN", visible_step="RESEARCH_SUMMARY_SHOWN")
    state = load_state(run_dir)
    (run_dir / "qa-report.md").write_text("# Creative Research QA\n\nStatus: NOT_RUN\n", encoding="utf-8")
    return {"run_dir": str(run_dir), "state": state, "assessment": assessment, "user_outputs": user_outputs}


def load_state(run_dir: Path) -> dict:
    state = load_json(run_dir / "execution-state.json")
    if state.get("state") not in STATES:
        raise RuntimeError(f"Invalid runtime state: {state.get('state')}")
    return state


def transition_state(run_dir: Path, state_name: str, *, direction_id=None, visible_step=None) -> dict:
    state = load_state(run_dir)
    if state_name not in STATES:
        raise RuntimeError(f"Unknown runtime state: {state_name}")
    if direction_id is not None:
        state["selected_direction_id"] = direction_id
    if visible_step is not None:
        state["last_user_visible_step"] = visible_step
    state["state"] = state_name
    state["state_history"] = state.get("state_history", []) + [{"state": state_name, "at": utc_now()}]
    state["updated_at"] = utc_now()
    write_json(run_dir / "execution-state.json", state)
    return state


def artifact_root_from_state(state: dict) -> Path:
    return Path(state["artifact_root"])


def assert_strategy_context(strategy: dict, state: dict) -> None:
    if strategy.get("meta", {}).get("research_run_id") != state.get("upstream_run_id"):
        raise RuntimeError("Strategy research_run_id does not match resolved upstream run")
    assessment = assess_research_payload(load_json(Path(state["upstream_artifact"])))
    for key in ("input_quality", "missing_sections", "strategy_confidence_cap", "input_provenance"):
        if strategy.get(key) != assessment[key]:
            raise RuntimeError(f"Strategy {key} does not match resolved upstream assessment")


def validate_strategy_file(run_dir: Path, strategy_path: Path) -> dict:
    state = load_state(run_dir)
    strategy = load_json(strategy_path)
    status = strategy.get("strategy_status")
    if status not in VALID_STRATEGY_STATUSES:
        raise RuntimeError("Strategy status is not valid for creative-research runtime")
    assert_strategy_context(strategy, state)
    errors = validate_strategy(strategy, artifact_root=artifact_root_from_state(state))
    if errors:
        result = {"status": "FAIL", "errors": errors, "strategy_path": str(strategy_path)}
        write_json(run_dir / "validation-result.json", result)
        raise RuntimeError("Strategy validation failed; see validation-result.json")
    ready = [direction.get("id") for direction in strategy.get("recommended_directions", []) if direction.get("production_handoff", {}).get("ready")]
    if status in {"PROPOSED", "USER_REVIEW", "APPROVED"} and ready:
        raise RuntimeError(f"{status} strategy must keep production handoff closed")
    if status == "READY_FOR_PRODUCTION" and ready != [strategy.get("selected_direction_id")]:
        raise RuntimeError("READY_FOR_PRODUCTION requires ready handoff only on selected direction")
    result = {"status": "PASS", "errors": [], "strategy_path": str(strategy_path)}
    write_json(run_dir / "validation-result.json", result)
    return result


def write_direction_checkpoint(run_dir: Path, strategy: dict) -> dict:
    message = build_direction_list(strategy)
    checkpoint = {
        "stop": True,
        "state": "WAITING_DIRECTION_SELECTION",
        "awaiting": "DIRECTION_SELECTION",
        "user_message": message,
        "allowed_replies": ["nama atau nomor arah", "bandingkan", "revisi"],
        "selected_direction_id": None,
        "created_at": utc_now(),
    }
    write_json(run_dir / "direction-checkpoint.json", checkpoint)
    return checkpoint


def copy_strategy(run_dir: Path, strategy_path: Path) -> Path:
    target = run_dir / "creative-strategy.json"
    target.write_text(strategy_path.read_text(encoding="utf-8"), encoding="utf-8")
    strategy = load_json(target)
    write_user_facing_outputs(run_dir, strategy)
    transition_state(run_dir, "CREATIVE_DIAGNOSIS_SHOWN", visible_step="CREATIVE_DIAGNOSIS_SHOWN")
    transition_state(run_dir, "DIRECTIONS_SHOWN", visible_step="DIRECTIONS_SHOWN")
    transition_state(run_dir, "WAITING_DIRECTION_SELECTION", visible_step="WAITING_DIRECTION_SELECTION")
    write_direction_checkpoint(run_dir, strategy)
    return target


def require_strategy(run_dir: Path) -> dict:
    return load_json(run_dir / "creative-strategy.json")


def direction_for(strategy: dict, direction_id: str) -> dict:
    direction = next((item for item in strategy.get("recommended_directions", []) if item.get("id") == direction_id), None)
    if direction is None:
        raise RuntimeError(f"Unknown direction_id: {direction_id}")
    return direction


def direction_display_name(strategy: dict, direction_id: str) -> str:
    for index, direction in enumerate(strategy.get("recommended_directions", [])[:3], 1):
        if direction.get("id") == direction_id:
            return f"Arah {index}"
    return "Arah yang dipilih"


def text_value(value, fallback="Belum tersedia di sumber riset") -> str:
    if value is None or value == "":
        return fallback
    if isinstance(value, list):
        return ", ".join(plain_term(item) for item in value) if value else fallback
    if isinstance(value, dict):
        return "; ".join(f"{plain_term(key)}: {text_value(item)}" for key, item in value.items())
    return plain_term(value) if isinstance(value, str) else str(value)


def execution_lines(execution: dict) -> list[str]:
    return [f"- {PLAIN_LABELS[key]}: {plain_term(execution.get(key))}" for key in PLAIN_LABELS]


def approval_scope_values(strategy: dict, direction: dict) -> dict:
    handoff = direction.get("production_handoff", {})
    return {
        "Ide kreatif utama (creative angle)": text_value(direction.get("direction")),
        "Pesan inti (core message)": text_value(handoff.get("core_message")),
        "Cara eksekusi (creative execution)": "; ".join(line.removeprefix("- ") for line in execution_lines(direction.get("creative_execution", {}))),
        "Suara merek (brand voice)": (
            f"Sumber: {text_value(strategy.get('brand_direction', {}).get('brand_voice', {}).get('source'))}; "
            f"suasana bahasa: {plain_term(strategy.get('brand_direction', {}).get('brand_voice', {}).get('tone'))}"
        ),
        "Ajakan untuk penonton (CTA guidance)": text_value(handoff.get("cta_guidance")),
        "Tingkat produksi (production tier)": plain_term(handoff.get("selected_production_tier")),
    }


def tier_meaning(tier: str) -> str:
    return {
        "LOW_FI_TEST": "uji konsep sederhana berbiaya rendah, bukan produksi final atau pengembangan besar (scaling)",
        "ITERATION": "produksi percobaan lanjutan untuk belajar dari hasil uji, bukan bukti siap dikembangkan besar",
        "FULL_PRODUCTION": "produksi penuh berdasarkan arah yang sudah disetujui",
    }.get(tier, "arti tingkat produksi belum didefinisikan di sumber riset")


def plain_risk_label(key: str) -> str:
    return {
        "evidence_risk": "risiko kekuatan bukti",
        "creative_risk": "risiko ide kreatif",
        "brand_risk": "risiko kesesuaian merek",
        "claim_risk": "risiko klaim produk",
        "format_risk": "risiko cara penyampaian",
    }.get(key, key.replace("_", " "))


def plain_source(source: str) -> str:
    return {
        "AI_RECOMMENDATION": "rekomendasi sistem (AI_RECOMMENDATION)",
        "USER_DEFINED": "ditentukan pengguna (USER_DEFINED)",
    }.get(source, plain_term(source))


def plain_status(status: str) -> str:
    return {
        "PRIMARY_RECOMMENDATION": "rekomendasi utama",
        "SECONDARY_RECOMMENDATION": "rekomendasi kedua",
        "SECONDARY_EXPERIMENT": "eksperimen",
        "RECOMMENDATION": "rekomendasi",
        "EXPERIMENT": "eksperimen",
    }.get(status, plain_term(status))


def plain_claim_status(status: str) -> str:
    return {
        "UNVERIFIED": "belum terverifikasi (UNVERIFIED)",
        "VERIFIED": "sudah terverifikasi (VERIFIED)",
    }.get(status, plain_term(status))


def duration_text(value) -> str:
    if not isinstance(value, dict):
        return text_value(value)
    minimum = value.get("min")
    maximum = value.get("max")
    if minimum is not None and maximum is not None:
        return f"sekitar {minimum} sampai {maximum} detik"
    return text_value(value)


def build_approval_preview(strategy: dict, direction_id: str) -> tuple[str, dict]:
    direction = direction_for(strategy, direction_id)
    handoff = direction.get("production_handoff", {})
    brand_voice = strategy.get("brand_direction", {}).get("brand_voice", {})
    claims = strategy.get("brand_direction", {}).get("claims_guardrails", [])
    gaps = strategy.get("data_gaps", [])
    risks = strategy.get("risk_and_boundaries", {})
    status = direction.get("recommendation_status") or direction.get("epistemic_type")
    status_labels = {
        "PRIMARY_RECOMMENDATION": "Direkomendasikan utama",
        "SECONDARY_RECOMMENDATION": "Rekomendasi kedua",
        "SECONDARY_EXPERIMENT": "Eksperimen",
        "RECOMMENDATION": "Rekomendasi",
        "EXPERIMENT": "Eksperimen",
    }
    scope_values = approval_scope_values(strategy, direction)
    fingerprint = direction_fingerprint(direction, sorted(APPROVED_SCOPE), brand_voice)
    claim_lines = [
        f"- {text_value(claim.get('claim'))} ({plain_claim_status(claim.get('verification_status'))}; penggunaan dalam materi produksi: {'boleh' if claim.get('allowed_in_production_copy') else 'jangan'})"
        for claim in claims
    ] or ["- Tidak ada batasan klaim tercatat di sumber riset."]
    limitation_lines = []
    if strategy.get("input_quality") == "PARTIAL":
        limitation_lines.append(f"- Kualitas data: sebagian tersedia ({plain_term(strategy.get('input_quality'))}); tingkat keyakinan dibatasi ke {plain_term(strategy.get('strategy_confidence_cap'))}.")
    for gap in gaps:
        limitation_lines.append(f"- {text_value(gap.get('gap'))}: {text_value(gap.get('impact_on_strategy'))}")
    for key in ("evidence_risk", "creative_risk", "brand_risk", "claim_risk", "format_risk"):
        if risks.get(key):
            limitation_lines.append(f"- {plain_risk_label(key)}: {risks[key]}")
    if not limitation_lines:
        limitation_lines.append("- Tidak ada keterbatasan tambahan tercatat di sumber riset.")
    preview = "\n".join([
        "Anda akan menyetujui arah kreatif berikut:",
        "",
        "## Arah yang dipilih",
        f"{direction_display_name(strategy, direction_id)} — {text_value(direction.get('direction'))}",
        f"Status: {status_labels.get(status, plain_status(status))}",
        "",
        "## Ide utama",
        text_value(direction.get("direction")),
        f"Fokus cerita: {text_value(next((item.get('core_promise') for item in strategy.get('creative_territories', []) if item.get('id') == direction.get('territory_id')), None))}.",
        "Isi arah ini tidak boleh ditambah dengan klaim yang belum terverifikasi.",
        "",
        "## Alasan pemilihan",
        text_value(direction.get("why_recommended")),
        "Dasar data: " + text_value("; ".join(_signal_basis(strategy, _territory_for(strategy, direction).get("supporting_signal_ids", [])))),
        "Yang belum terbukti: " + text_value(direction.get("confidence_basis")),
        "",
        "## Peran produk",
        "Produk digunakan dalam konteks ide, bukan sebagai klaim bahwa produk pasti lebih unggul dari merek lain.",
        "",
        "## Alur konseptual",
        f"{text_value(handoff.get('hook_principle'))} → penggunaan produk → hasil atau penjelasan → {text_value(handoff.get('cta_guidance'))}",
        "",
        "## Pesan inti",
        text_value(handoff.get("core_message")),
        "",
        "## Cara eksekusi",
        *execution_lines(direction.get("creative_execution", {})),
        "",
        "## Suara merek (brand voice)",
        f"- Sumber: {text_value(brand_voice.get('source'))}",
        f"- Suasana bahasa: {text_value(brand_voice.get('tone'))}",
        f"- Catatan: {text_value(brand_voice.get('reasoning'))}",
        "",
        "## Ajakan untuk penonton (CTA)",
        text_value(handoff.get("cta_guidance")),
        "",
        "## Tingkat produksi (production tier)",
        plain_term(handoff.get("selected_production_tier")),
        f"Artinya: {tier_meaning(handoff.get('selected_production_tier'))}.",
        "",
        "## Durasi dan rasio",
        f"- Rasio: {text_value(handoff.get('recommended_aspect_ratio'))}",
        f"- Durasi: {duration_text(handoff.get('recommended_duration_range_sec'))}",
        "",
        "## Batas klaim",
        *claim_lines,
        "",
        "## Keterbatasan data",
        "Data yang belum tersedia:",
        *limitation_lines,
        "",
        "## Hal yang masih dapat diperbaiki pengguna",
        "- Audiens, menu, atau konteks penggunaan produk",
        "- Peran produk, suasana bahasa, ajakan, pilihan cara penyampaian, pesan inti, batas klaim, dan tingkat produksi",
        "- Perubahan ide utama atau pesan inti akan mengulang pratinjau persetujuan.",
        "",
        "## Yang disetujui",
        *[f"- {label}: {value}" for label, value in scope_values.items()],
        "",
        "## Yang belum termasuk",
        "- Penulisan naskah (scriptwriting)",
        "- Papan cerita (storyboard)",
        "- Pembuatan aset visual (visual asset generation)",
        "- Pembuatan video (video generation)",
        "- Publikasi (publishing)",
        "",
        "Apakah Anda menyetujui arah kreatif ini? Jawab eksplisit: Setujui atau Ya, setuju.",
    ])
    required_labels = (
        "Ide kreatif utama (creative angle):",
        "Pesan inti (core message):",
        "Cara eksekusi (creative execution):",
        "Suara merek (brand voice):",
        "Ajakan untuk penonton (CTA guidance):",
        "Tingkat produksi (production tier):",
    )
    if any(f"{label}\n" in preview for label in required_labels):
        raise RuntimeError("Approval preview contains a field label without its value")
    return preview, {"direction_id": direction_id, "scope_values": scope_values, "fingerprint": fingerprint}


def _bullet_values(values, fallback="Belum tersedia di sumber riset") -> str:
    values = [text_value(value) for value in values if value not in (None, "", [])]
    return "\n".join(f"- {value}" for value in values) if values else f"- {fallback}"


def build_research_summary(payload: dict, assessment: dict) -> str:
    product = payload.get("product_context", {})
    demand = payload.get("market_demand", {})
    audience = payload.get("audience_intelligence", {})
    gaps = payload.get("data_gaps_flagged", [])
    suggestions = [item.get("text") for item in demand.get("top_search_suggestions", []) if isinstance(item, dict)]
    comments = audience.get("high_purchase_intent_comments", []) or audience.get("top_questions_and_objections", [])
    factual = [
        f"Produk yang diriset: {text_value(product.get('product_name'))}.",
        f"Kategori: {text_value(product.get('product_category'))}.",
        f"Saran pencarian yang terlihat: {text_value(suggestions)}. Ini hanya petunjuk dari saran pencarian, bukan ukuran banyaknya peminat.",
        f"Komentar atau pertanyaan yang tersedia: {text_value(comments)}.",
    ]
    derived = payload.get("derived_insights", [])
    hypotheses = payload.get("ai_inferred_hypotheses", [])
    limitations = [text_value(gap) for gap in gaps]
    if not limitations:
        limitations = ["Belum ada keterbatasan tambahan yang dicatat di sumber riset."]
    return "\n".join([
        "# Tahap A — Ringkasan hasil riset",
        "",
        "## Yang benar-benar ditemukan dari data",
        _bullet_values(factual),
        "",
        "## Kesimpulan sementara dari pola data",
        _bullet_values(derived, "Belum ada kesimpulan sementara di sumber riset."),
        "",
        "## Dugaan yang perlu diuji (dugaan dari sistem)",
        _bullet_values(hypotheses, "Belum ada dugaan dari sistem yang dicatat di sumber riset."),
        "",
        "## Batasan",
        _bullet_values(limitations),
    ])


def _signal_basis(strategy: dict, signal_ids: list[str]) -> list[str]:
    signals = {item.get("id"): item for item in strategy.get("research_signals", [])}
    result = []
    for signal_id in signal_ids:
        signal = signals.get(signal_id)
        if signal:
            result.append(f"{signal.get('creative_implication')}")
    return result


def _direction_status(direction: dict) -> str:
    return {
        "PRIMARY_RECOMMENDATION": "Rekomendasi utama",
        "SECONDARY_RECOMMENDATION": "Rekomendasi kedua",
        "SECONDARY_EXPERIMENT": "Eksperimen",
        "RECOMMENDATION": "Rekomendasi",
        "EXPERIMENT": "Eksperimen",
    }.get(direction.get("recommendation_status") or direction.get("epistemic_type"), "Belum cukup bukti")


def _territory_for(strategy: dict, direction: dict) -> dict:
    return next((item for item in strategy.get("creative_territories", []) if item.get("id") == direction.get("territory_id")), {})


def _tension_for(strategy: dict, territory: dict) -> dict:
    return next((item for item in strategy.get("audience_tension", []) if item.get("id") == territory.get("audience_tension_id")), {})


def build_diagnosis(strategy: dict) -> str:
    diagnosis = strategy.get("creative_diagnosis", {})
    opportunities = [item.get("opportunity") for item in strategy.get("creative_opportunities", [])]
    unproven = [
        diagnosis.get("distribution_or_conversion_friction"),
        strategy.get("risk_and_boundaries", {}).get("evidence_risk"),
        strategy.get("risk_and_boundaries", {}).get("claim_risk"),
    ]
    return "\n".join([
        "# Tahap B — Diagnosis kreatif",
        "",
        "## Yang terlihat dari data",
        _bullet_values([
            diagnosis.get("category_behavior"),
            diagnosis.get("competitor_behavior"),
            diagnosis.get("engagement_benchmark"),
        ]),
        "",
        "## Peluang",
        _bullet_values(opportunities + diagnosis.get("content_gaps", [])),
        "",
        "## Yang belum terbukti",
        _bullet_values(unproven),
        "",
        "## Dampaknya",
        text_value(diagnosis.get("summary")),
        "",
        "Langkah aman adalah memilih arah dengan bukti paling dekat ke data yang tersedia, lalu mengujinya lewat konten sederhana berbiaya rendah (uji awal low-fi) karena belum ada data dari akun sendiri.",
    ])


def build_direction_list(strategy: dict) -> str:
    blocks = ["# Tahap C — Pilihan arah kreatif", ""]
    for index, direction in enumerate(strategy.get("recommended_directions", [])[:3], 1):
        territory = _territory_for(strategy, direction)
        tension = _tension_for(strategy, territory)
        handoff = direction.get("production_handoff", {})
        signals = _signal_basis(strategy, territory.get("supporting_signal_ids", []))
        blocks.extend([
            f"## Arah {index} — {text_value(direction.get('direction'))}",
            f"Status: {_direction_status(direction)}",
            "",
            "### Ide inti",
            text_value(direction.get("direction")),
            "",
            "### Masalah audiens yang dijawab",
            text_value(tension.get("human_tension") or tension.get("functional_problem")),
            "",
            "### Peran produk",
            f"Produk hadir dalam konteks: {text_value(territory.get('core_promise'))}. Bukan klaim bahwa produk pasti lebih unggul.",
            "",
            "### Bentuk konten secara konseptual",
            f"{text_value(handoff.get('hook_principle'))} → {text_value(handoff.get('core_message'))} → {text_value(handoff.get('cta_guidance'))}",
            "",
            "### Alasan:",
            text_value(direction.get("why_recommended")),
            "",
            "### Dasar data:",
            _bullet_values(signals),
            "",
            "### Yang belum dibuktikan:",
            text_value(direction.get("confidence_basis")),
            "",
            "### Risiko:",
            _bullet_values([territory.get("risk"), direction.get("execution_risk")]),
            "",
            "### Kapan layak digunakan",
            f"Cocok untuk {tier_meaning(handoff.get('selected_production_tier'))}.",
            "",
        ])
    blocks.extend([
        "## BERHENTI SEJENAK — Pilih arah kreatif",
        "Alur berhenti di sini agar Anda dapat membaca dan memilih arah secara bebas.",
        "Balas dengan nama atau nomor arah, atau balas `bandingkan` untuk melihat perbedaan dan `revisi` untuk mengubah bagian yang belum sesuai.",
        "Memilih arah belum berarti menyetujui isinya.",
    ])
    return "\n".join(blocks)


def build_concept_brief(strategy: dict, direction_id: str) -> str:
    direction = direction_for(strategy, direction_id)
    territory = _territory_for(strategy, direction)
    tension = _tension_for(strategy, territory)
    handoff = direction.get("production_handoff", {})
    signals = _signal_basis(strategy, territory.get("supporting_signal_ids", []))
    claims = [item.get("claim") for item in strategy.get("brand_direction", {}).get("claims_guardrails", []) if item.get("status") == "REQUIRES_VERIFICATION"]
    constraints = handoff.get("production_constraints", [])
    return "\n".join([
        "# Ringkasan konsep kreatif (creative concept brief)",
        "",
        f"**Nama konsep:** {text_value(direction.get('direction'))}",
        f"**Kebutuhan audiens:** {text_value(tension.get('human_tension') or tension.get('functional_problem'))}",
        f"**Janji kreatif:** {text_value(territory.get('core_promise'))}",
        f"**Peran produk:** {text_value(handoff.get('core_message'))}. Produk digunakan dalam konteks konsep, bukan untuk mengklaim paling unggul.",
        f"**Prinsip pembuka:** {text_value(handoff.get('hook_principle'))}",
        f"**Prinsip alur cerita:** {plain_term(direction.get('creative_execution', {}).get('narrative_structure'))} → penggunaan produk → hasil atau penjelasan → ajakan tingkat tinggi.",
        f"**Suasana bahasa:** {plain_term(direction.get('creative_execution', {}).get('tone'))}",
        f"**Prinsip ajakan:** {text_value(handoff.get('cta_guidance'))}",
        "",
        "**Yang sebaiknya dilakukan:**",
        _bullet_values(constraints, "Ikuti cara eksekusi yang tercantum di arah kreatif."),
        "",
        "**Yang jangan dilakukan:**",
        _bullet_values(claims + [item for item in constraints if str(item).lower().startswith(("jangan", "hindari", "wajib verifikasi"))]),
        "",
        f"**Dugaan yang perlu diuji:** {text_value(direction.get('test_hypothesis', {}).get('hypothesis'))}",
        "**Dasar data:**",
        _bullet_values(signals),
        "",
        "**Hal yang perlu dikonfirmasi:**",
        _bullet_values(claims + [item.get("gap") for item in strategy.get("data_gaps", [])]),
        "",
        "Ringkasan ini belum berisi karakter final, dialog, daftar adegan, papan cerita, perintah pembuatan gambar/video, atau detail kamera. Detail tersebut dibuat penulis naskah dan sutradara video (screenwriter) setelah arah disetujui.",
    ])


def write_user_facing_outputs(run_dir: Path, strategy: dict | None = None) -> dict:
    state = load_state(run_dir)
    payload = load_json(Path(state["upstream_artifact"]))
    assessment = assess_research_payload(payload)
    summary = build_research_summary(payload, assessment)
    (run_dir / "research-summary.md").write_text(summary + "\n", encoding="utf-8")
    result = {"research_summary": summary}
    if strategy is not None:
        diagnosis = build_diagnosis(strategy)
        directions = build_direction_list(strategy)
        (run_dir / "creative-diagnosis.md").write_text(diagnosis + "\n", encoding="utf-8")
        (run_dir / "creative-directions.md").write_text(directions + "\n", encoding="utf-8")
        briefs = {}
        for direction in strategy.get("recommended_directions", [])[:3]:
            direction_id = direction.get("id")
            brief = build_concept_brief(strategy, direction_id)
            briefs[direction_id] = brief
            (run_dir / f"creative-concept-brief-{direction_id}.md").write_text(brief + "\n", encoding="utf-8")
        result.update({"diagnosis": diagnosis, "directions": directions, "concept_briefs": briefs})
    return result


def assert_explicit_approval(response: str) -> None:
    normalized = " ".join(response.lower().strip().replace(",", "").split())
    if normalized not in {"setujui", "ya setuju", "saya setuju", "approve", "approved"}:
        raise RuntimeError("Approval requires explicit response: Setujui, Ya setuju, or equivalent")


def assert_direction(strategy: dict, direction_id: str | None) -> None:
    if not direction_id or direction_id not in {item.get("id") for item in strategy.get("recommended_directions", [])}:
        raise RuntimeError(f"Unknown direction_id: {direction_id}")


def assert_approved_scope(strategy: dict) -> None:
    approval = strategy.get("user_approval", {})
    if not approval.get("approved") or approval.get("approval_actor") != "USER":
        raise RuntimeError("APPROVED strategy requires explicit user approval")
    if not APPROVED_SCOPE.issubset(set(approval.get("approved_scope", []))):
        raise RuntimeError("User approval scope does not cover production fields")


def close_production(run_dir: Path) -> dict:
    strategy = require_strategy(run_dir)
    for direction in strategy.get("recommended_directions", []):
        direction.setdefault("production_handoff", {})["ready"] = False
    strategy["strategy_status"] = "APPROVED" if strategy.get("user_approval", {}).get("approved") else "PROPOSED"
    write_json(run_dir / "creative-strategy.json", strategy)
    validate_strategy_file(run_dir, run_dir / "creative-strategy.json")
    transition_state(run_dir, "END_WITH_PRODUCTION_CLOSED")
    return strategy


def apply_revision(run_dir: Path, revision_path: Path) -> dict:
    state = load_state(run_dir)
    strategy = require_strategy(run_dir)
    if strategy.get("strategy_status") not in {"PROPOSED", "USER_REVIEW"}:
        raise RuntimeError("Revisions are only allowed before approval")
    revision = load_json(revision_path)
    for field in ("input_context", "brand_direction", "recommended_directions"):
        if field in revision:
            strategy[field] = revision[field]
    strategy["selected_direction_id"] = None
    strategy["strategy_status"] = "PROPOSED"
    strategy["user_approval"] = {
        "approved": False,
        "approval_source": None,
        "approved_direction_id": None,
        "approved_at": None,
        "approved_scope": [],
        "approved_strategy_version": None,
        "approval_actor": None,
        "approved_direction_fingerprint": None,
        "invalidated_reason": "User revision before approval",
        "notes": None,
    }
    write_json(run_dir / "creative-strategy.json", strategy)
    validate_strategy_file(run_dir, run_dir / "creative-strategy.json")
    write_user_facing_outputs(run_dir, strategy)
    transition_state(run_dir, "DIRECTIONS_SHOWN", visible_step="DIRECTIONS_SHOWN")
    transition_state(run_dir, "WAITING_DIRECTION_SELECTION", visible_step="WAITING_DIRECTION_SELECTION")
    return load_state(run_dir)


def run_action(run_dir: Path, command: str, direction_id: str | None = None, approval_response: str | None = None) -> dict:
    strategy = require_strategy(run_dir)
    selected_id = direction_id or strategy.get("selected_direction_id")
    if command in {"select", "preview", "approve", "ready"}:
        assert_direction(strategy, selected_id)
    if command == "select":
        if strategy.get("strategy_status") not in {"PROPOSED", "USER_REVIEW"}:
            raise RuntimeError("Direction selection only allowed before approval")
        strategy["selected_direction_id"] = selected_id
        strategy["user_approval"]["approved"] = False
        write_json(run_dir / "creative-strategy.json", strategy)
        validate_strategy_file(run_dir, run_dir / "creative-strategy.json")
        transition_state(run_dir, "DIRECTION_SELECTED", direction_id=selected_id, visible_step="DIRECTION_SELECTED")
        transition_state(run_dir, "WAITING_APPROVAL", direction_id=selected_id, visible_step="WAITING_APPROVAL")
    elif command == "preview":
        preview, metadata = build_approval_preview(strategy, selected_id)
        write_json(run_dir / "approval-preview.json", {
            "direction_id": selected_id,
            "strategy_version": strategy.get("meta", {}).get("strategy_version"),
            "fingerprint": metadata["fingerprint"],
            "scope_values": metadata["scope_values"],
            "user_facing_text": preview,
            "created_at": utc_now(),
        })
        checkpoint = {
            "stop": True,
            "state": "WAITING_APPROVAL",
            "awaiting": "EXPLICIT_APPROVAL",
            "user_message": preview,
            "allowed_replies": ["Setujui", "Ya, setuju", "Saya setuju", "revisi"],
            "direction_id": selected_id,
            "created_at": utc_now(),
        }
        write_json(run_dir / "approval-checkpoint.json", checkpoint)
        transition_state(run_dir, "APPROVAL_PREVIEW_SHOWN", direction_id=selected_id, visible_step="APPROVAL_PREVIEW_SHOWN")
        transition_state(run_dir, "WAITING_APPROVAL", direction_id=selected_id, visible_step="WAITING_APPROVAL")
        return {"state": load_state(run_dir), "stop": True, "awaiting": checkpoint["awaiting"], "user_message": preview}
    elif command == "approve":
        if not approval_response:
            raise RuntimeError("Approval requires explicit user response")
        assert_explicit_approval(approval_response)
        preview_path = run_dir / "approval-preview.json"
        if not preview_path.is_file():
            raise RuntimeError("Approval preview must be shown before approval")
        preview = load_json(preview_path)
        if preview.get("direction_id") != selected_id:
            raise RuntimeError("Approval preview direction does not match selected direction")
        current_direction = direction_for(strategy, selected_id)
        current_fingerprint = direction_fingerprint(current_direction, sorted(APPROVED_SCOPE), strategy.get("brand_direction", {}).get("brand_voice"))
        if preview.get("fingerprint") != current_fingerprint:
            raise RuntimeError("Approval preview is stale; direction changed and preview must be regenerated")
        strategy["strategy_status"] = "APPROVED"
        strategy["selected_direction_id"] = selected_id
        approval = strategy.setdefault("user_approval", {})
        approval.update({
            "approved": True,
            "approval_source": "USER_SELECTION",
            "approved_direction_id": selected_id,
            "approved_at": utc_now(),
            "approved_scope": sorted(APPROVED_SCOPE),
            "approved_strategy_version": strategy.get("meta", {}).get("strategy_version"),
            "approval_actor": "USER",
            "approved_direction_fingerprint": current_fingerprint,
        })
        for direction in strategy.get("recommended_directions", []):
            direction.setdefault("production_handoff", {})["ready"] = False
        write_json(run_dir / "creative-strategy.json", strategy)
        assert_approved_scope(strategy)
        validate_strategy_file(run_dir, run_dir / "creative-strategy.json")
        transition_state(run_dir, "STRATEGY_APPROVED", direction_id=selected_id)
        transition_state(run_dir, "STRATEGY_SAVED", direction_id=selected_id)
    elif command == "ready":
        if strategy.get("strategy_status") != "READY_FOR_PRODUCTION":
            raise RuntimeError("Ready transition requires strategy_status=READY_FOR_PRODUCTION")
        validate_strategy_file(run_dir, run_dir / "creative-strategy.json")
        transition_state(run_dir, "VALIDATED", direction_id=selected_id)
    elif command == "close":
        close_production(run_dir)
    return {"state": load_state(run_dir)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Creative research runtime core")
    sub = parser.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start", help="Resolve upstream payload and create a run")
    start.add_argument("--payload", required=True, type=Path)
    start.add_argument("--manifest", required=True, type=Path)
    start.add_argument("--output-root", required=True, type=Path)
    start.add_argument("--artifact-root", type=Path, default=Path.cwd())

    resume = sub.add_parser("resume", help="Read persisted execution state")
    resume.add_argument("--run-dir", required=True, type=Path)

    step = sub.add_parser("step", help="Persist a user-visible workflow state")
    step.add_argument("--run-dir", required=True, type=Path)
    step.add_argument("state", choices=STATES)
    step.add_argument("--direction-id")
    step.add_argument("--visible-step")

    save = sub.add_parser("save", help="Copy model-produced strategy into run directory")
    save.add_argument("--run-dir", required=True, type=Path)
    save.add_argument("--strategy", required=True, type=Path)

    action = sub.add_parser("action", help="Persist a decision already sent by user text")
    action.add_argument("--run-dir", required=True, type=Path)
    action.add_argument("command", choices=("select", "preview", "approve", "ready", "close"))
    action.add_argument("--direction-id")
    action.add_argument("--user-response")

    validate = sub.add_parser("validate", help="Validate saved strategy lifecycle")
    validate.add_argument("--run-dir", required=True, type=Path)

    revise = sub.add_parser("revise", help="Apply user revision before approval")
    revise.add_argument("--run-dir", required=True, type=Path)
    revise.add_argument("--revision", required=True, type=Path)

    self_test = sub.add_parser("--self-test", help="Run runtime acceptance checks")
    self_test.set_defaults(command="self-test")

    return parser


def run_self_test() -> int:
    root = Path(__file__).resolve().parent.parent
    payload = root / "examples" / "wowin-research-input.json"
    manifest = root / "examples" / "wowin-research-run-manifest.json"
    strategy = root / "examples" / "wowin-explore-output.json"
    with tempfile.TemporaryDirectory() as tmp:
        output_root = Path(tmp) / "runs"
        upstream = resolve_manifest(payload, manifest)
        started = new_run(output_root, upstream, root)
        run_dir = Path(started["run_dir"])
        assert started["state"]["state"] == "RESEARCH_SUMMARY_SHOWN"
        assert [item["state"] for item in started["state"]["state_history"]] == ["HANDOFF_RESOLVED", "INPUT_VALIDATED", "RESEARCH_SUMMARY_SHOWN"]
        assert "Yang benar-benar ditemukan dari data" in started["user_outputs"]["research_summary"]
        assert "Dugaan yang perlu diuji" in started["user_outputs"]["research_summary"]
        target = copy_strategy(run_dir, strategy)
        assert load_state(run_dir)["last_user_visible_step"] == "WAITING_DIRECTION_SELECTION"
        assert (run_dir / "creative-diagnosis.md").is_file()
        assert (run_dir / "creative-directions.md").is_file()
        assert (run_dir / "creative-concept-brief-dir_1.md").is_file()
        checkpoint = load_json(run_dir / "direction-checkpoint.json")
        assert checkpoint["stop"] is True
        assert checkpoint["awaiting"] == "DIRECTION_SELECTION"
        assert "AskUserQuestion" not in checkpoint["user_message"]
        assert "BERHENTI SEJENAK" in checkpoint["user_message"]
        assert "Dasar data:" in (run_dir / "creative-directions.md").read_text(encoding="utf-8")
        assert "Dasar data:" in (run_dir / "creative-concept-brief-dir_1.md").read_text(encoding="utf-8")
        assert "Yang belum dibuktikan:" in (run_dir / "creative-directions.md").read_text(encoding="utf-8")
        assert "Risiko" in (run_dir / "creative-directions.md").read_text(encoding="utf-8")
        revision_path = Path(tmp) / "revision.json"
        revision = {"input_context": {**load_json(target)["input_context"], "user_execution_preferences": {"tone": "lebih praktis"}}}
        write_json(revision_path, revision)
        apply_revision(run_dir, revision_path)
        revised = load_json(target)
        assert revised["strategy_status"] == "PROPOSED"
        assert revised["selected_direction_id"] is None
        assert revised["user_approval"]["approved"] is False
        assert load_state(run_dir)["state"] == "WAITING_DIRECTION_SELECTION"
        copy_strategy(run_dir, strategy)
        validate_strategy_file(run_dir, target)
        transition_state(run_dir, "DIRECTIONS_SHOWN", visible_step="DIRECTIONS_SHOWN")
        transition_state(run_dir, "WAITING_DIRECTION_SELECTION", visible_step="WAITING_DIRECTION_SELECTION")
        run_action(run_dir, "select", "dir_1")
        selected = load_json(target)
        assert selected["strategy_status"] == "PROPOSED"
        assert selected["selected_direction_id"] == "dir_1"
        assert selected["user_approval"]["approved"] is False
        assert not any(item["production_handoff"]["ready"] for item in selected["recommended_directions"])
        preview_result = run_action(run_dir, "preview", "dir_1")
        preview = preview_result["user_message"]
        approval_checkpoint = load_json(run_dir / "approval-checkpoint.json")
        assert approval_checkpoint["stop"] is True
        assert approval_checkpoint["awaiting"] == "EXPLICIT_APPROVAL"
        assert approval_checkpoint["user_message"] == preview
        assert "AskUserQuestion" not in approval_checkpoint["user_message"]
        assert preview_result["stop"] is True
        assert preview_result["awaiting"] == "EXPLICIT_APPROVAL"
        for required_text in (
            "## Arah yang dipilih",
            "## Ide utama",
            "## Pesan inti",
            "## Cara eksekusi",
            "Jenis konten (content type):",
            "Alur cerita (narrative structure):",
            "Cara penyampaian (presentation mode):",
            "Gaya visual (visual treatment):",
            "Suasana bahasa (tone):",
            "Perlakuan suara (audio treatment):",
            "## Suara merek (brand voice)",
            "## Ajakan untuk penonton (CTA)",
            "## Tingkat produksi (production tier)",
            "## Durasi dan rasio",
            "## Batas klaim",
            "## Keterbatasan data",
            "## Yang disetujui",
            "Ide kreatif utama (creative angle):",
            "Pesan inti (core message):",
            "Cara eksekusi (creative execution):",
            "Suara merek (brand voice):",
            "Ajakan untuk penonton (CTA guidance):",
            "Tingkat produksi (production tier):",
            "## Yang belum termasuk",
            "Penulisan naskah (scriptwriting)",
            "Papan cerita (storyboard)",
        ):
            assert required_text in preview, f"Approval preview missing: {required_text}"
        assert "Ide kreatif utama (creative angle):\n" not in preview
        run_action(run_dir, "approve", "dir_1", "Ya, setuju")
        assert load_state(run_dir)["state"] == "STRATEGY_SAVED"
        approved = load_json(target)
        assert approved["strategy_status"] == "APPROVED"
        assert approved["user_approval"]["approved_direction_id"] == "dir_1"
        assert approved["user_approval"]["approval_actor"] == "USER"
        assert not any(item["production_handoff"]["ready"] for item in approved["recommended_directions"])
        try:
            run_action(run_dir, "approve", "dir_1", "komentar positif saja")
        except RuntimeError:
            pass
        else:
            raise AssertionError("Non-explicit approval response must be rejected")

        changed = copy.deepcopy(approved)
        changed["recommended_directions"][0]["direction"] = "Changed after preview"
        write_json(target, changed)
        try:
            run_action(run_dir, "approve", "dir_1", "Setujui")
        except RuntimeError:
            pass
        else:
            raise AssertionError("Changed direction must invalidate preview approval")
        write_json(target, approved)
        validate_strategy_file(run_dir, target)

        ready = copy.deepcopy(approved)
        ready["strategy_status"] = "READY_FOR_PRODUCTION"
        ready["recommended_directions"][0]["production_handoff"]["ready"] = True
        write_json(target, ready)
        validate_strategy_file(run_dir, target)
        run_action(run_dir, "ready", "dir_1")
        assert load_state(run_dir)["state"] == "VALIDATED"

        partial_payload = copy.deepcopy(upstream["payload"])
        partial_payload.pop("ai_inferred_hypotheses")
        partial_path = Path(tmp) / "partial.json"
        write_json(partial_path, partial_payload)
        partial_manifest = copy.deepcopy(upstream["manifest"])
        partial_manifest["upstream_artifact"] = str(partial_path)
        partial_manifest["upstream_artifact_hash"] = sha256_file(partial_path)
        partial_manifest_path = Path(tmp) / "partial-manifest.json"
        write_json(partial_manifest_path, partial_manifest)
        partial_run = new_run(Path(tmp) / "partial-runs", resolve_manifest(partial_path, partial_manifest_path), root)
        assert partial_run["state"]["input_quality"] == "PARTIAL"

        blocked_manifest = copy.deepcopy(upstream["manifest"])
        blocked_manifest["status"] = "BLOCKED"
        blocked_manifest_path = Path(tmp) / "blocked-manifest.json"
        write_json(blocked_manifest_path, blocked_manifest)
        try:
            resolve_manifest(payload, blocked_manifest_path)
        except RuntimeError:
            pass
        else:
            raise AssertionError("BLOCKED upstream must stop runtime")
    print("RUNTIME ACCEPTANCE PASSED: handoff, partial, blocked, state, selection, approval, validation")
    return 0


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test":
        return run_self_test()
    args = build_parser().parse_args()
    try:
        if args.command == "self-test":
            return run_self_test()
        if args.command == "start":
            upstream = resolve_manifest(args.payload.resolve(), args.manifest.resolve())
            result = new_run(args.output_root.resolve(), upstream, args.artifact_root.resolve())
        elif args.command == "resume":
            result = {"run_dir": str(args.run_dir.resolve()), "state": load_state(args.run_dir.resolve())}
        elif args.command == "step":
            result = {"run_dir": str(args.run_dir.resolve()), "state": transition_state(args.run_dir.resolve(), args.state, direction_id=args.direction_id, visible_step=args.visible_step)}
        elif args.command == "save":
            run_dir = args.run_dir.resolve()
            target = copy_strategy(run_dir, args.strategy.resolve())
            validation = validate_strategy_file(run_dir, target)
            checkpoint = load_json(run_dir / "direction-checkpoint.json")
            result = {"run_dir": str(run_dir), "state": load_state(run_dir), "validation": validation, "stop": checkpoint["stop"], "user_message": checkpoint["user_message"], "awaiting": checkpoint["awaiting"]}
        elif args.command == "validate":
            run_dir = args.run_dir.resolve()
            result = {"run_dir": str(run_dir), "state": load_state(run_dir), "validation": validate_strategy_file(run_dir, run_dir / "creative-strategy.json")}
        elif args.command == "revise":
            run_dir = args.run_dir.resolve()
            result = {"run_dir": str(run_dir), "state": apply_revision(run_dir, args.revision.resolve())}
        else:
            run_dir = args.run_dir.resolve()
            result = {"run_dir": str(run_dir), **run_action(run_dir, args.command, args.direction_id, args.user_response)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
