"""Versioned, stateless product API used by the PWA and Flutter clients."""
from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

import db
from llm import chat as llm_chat
from runtime import RuntimeConfig
from training import (
    LEAK_CATALOG,
    build_profile,
    generate_plan,
    hand_hash,
    quota_for,
    template_review,
)


router = APIRouter(prefix="/v1", tags=["training-cloud"])
INSTALLATION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")


class DirectorPlanRequest(BaseModel):
    player_profile: dict[str, Any] | None = None
    recent_decision_aggregates: dict[str, Any] = Field(default_factory=dict)
    advanced: bool = False
    locale: Literal["en", "zh-CN"] = "en"


class ReviewRequest(BaseModel):
    hand_hash: str | None = None
    hand: dict[str, Any]
    engine_facts: dict[str, Any] = Field(default_factory=dict)
    target_leak: str | None = None
    deep: bool = True
    locale: Literal["en", "zh-CN"] = "en"


class EntitlementRequest(BaseModel):
    platform: Literal["ios", "android", "web"]
    product_id: str | None = None
    receipt: str | None = None


class ProductEvent(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    properties: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    occurred_at: str | None = None


class EventBatch(BaseModel):
    events: list[ProductEvent] = Field(min_length=1, max_length=50)


class TemplateFeedbackRequest(BaseModel):
    scenario_id: str
    target_leak: str
    action: str
    recommended_action: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)


def resolve_installation(raw: str | None, *, required: bool = False) -> str | None:
    """Validate/touch a named installation or preserve the legacy NULL domain."""
    value = (raw or "").strip()
    if not value and not required:
        return None
    if not INSTALLATION_RE.fullmatch(value):
        raise HTTPException(400, "A valid X-Installation-Id header is required")
    db.touch_installation(value)
    return value


def _installation(raw: str | None) -> str:
    installation_id = resolve_installation(raw, required=True)
    assert installation_id is not None
    return installation_id


def _month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _active_tier(installation_id: str) -> str:
    installation = db.get_installation(installation_id) or {}
    tier = installation.get("tier", "free")
    expires = installation.get("entitlement_expires_at")
    if tier in ("pro", "internal") and expires:
        try:
            if datetime.fromisoformat(expires) <= datetime.now(timezone.utc):
                db.set_entitlement(installation_id, "free", None)
                return "free"
        except ValueError:
            return "free"
    return tier if tier in ("free", "pro", "internal") else "free"


def _entitlement_payload(installation_id: str) -> dict[str, Any]:
    installation = db.get_installation(installation_id) or {}
    tier = _active_tier(installation_id)
    limits = quota_for(tier)
    month = _month_key()
    deep_used = db.quota_used(installation_id, "deep_reviews", month)
    plans_used = db.quota_used(installation_id, "director_plans", month)
    return {
        "tier": tier,
        "expires_at": installation.get("entitlement_expires_at"),
        "offline_valid_until": (
            (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat(timespec="seconds")
            if tier in ("pro", "internal") else None
        ),
        "deep_reviews_remaining": max(0, limits["deep_reviews_monthly"] - deep_used),
        "director_plans_remaining": max(0, limits["director_plans_monthly"] - plans_used),
        "daily_drills": limits["daily_drills"],
    }


@router.get("/config")
def config() -> dict[str, Any]:
    runtime = RuntimeConfig.from_env()
    return {
        "api_version": "v1",
        "content_version": "2026.07.1",
        "rules_version": "nlhe-1",
        "prompt_version": "review-v1",
        "baseline_hands": 30,
        "free": quota_for("free"),
        "pro": quota_for("pro"),
        "products": {
            "monthly": {"id": "poker_trainer_pro_monthly", "price_usd": 9.99},
            "annual": {"id": "poker_trainer_pro_annual", "price_usd": 69.99},
        },
        "features": {
            "deep_review": True,
            "director_plans": True,
            "custom_lineups": True,
            "cross_device_sync": False,
            "real_time_assistance": False,
        },
        "runtime": {**runtime.payload(), "single_worker": True},
        "leaks": list(LEAK_CATALOG),
    }


@router.get("/dashboard")
def dashboard(
    session_id: int | None = Query(default=None, ge=1),
    x_installation_id: str | None = Header(default=None),
) -> dict[str, Any]:
    installation_id = _installation(x_installation_id)
    if session_id is None:
        records = db.all_hands_with_actions_for_owner(installation_id)
    else:
        if db.get_session_for_owner(session_id, installation_id) is None:
            raise HTTPException(404, "session not found")
        records = db.all_hands_with_actions_for_session_owner(
            session_id, installation_id,
        )
        if records is None:
            raise HTTPException(404, "session not found")
    profile = build_profile(installation_id, records)
    plan = db.latest_training_plan(installation_id)
    return {
        "profile": profile,
        "plan": plan,
        "entitlement": _entitlement_payload(installation_id),
        "today": {
            "completed": 0,
            "available": _entitlement_payload(installation_id)["daily_drills"],
        },
    }


@router.post("/director/plans")
def create_director_plan(
    request: DirectorPlanRequest,
    x_installation_id: str | None = Header(default=None),
) -> dict[str, Any]:
    installation_id = _installation(x_installation_id)
    entitlement = _entitlement_payload(installation_id)
    if entitlement["director_plans_remaining"] <= 0:
        raise HTTPException(429, "Director plan quota reached for this month")
    profile = request.player_profile
    if not profile:
        profile = build_profile(
            installation_id,
            db.all_hands_with_actions_for_owner(installation_id),
        )
    profile = {**profile, "installation_id": installation_id}
    plan = generate_plan(profile, advanced=request.advanced and entitlement["tier"] == "pro")
    db.save_training_plan(installation_id, plan)
    db.consume_quota(installation_id, "director_plans", _month_key())
    return {**plan, "entitlement": _entitlement_payload(installation_id)}


def _model_review(request: ReviewRequest) -> dict[str, Any]:
    language = "Simplified Chinese" if request.locale == "zh-CN" else "English"
    system = (
        "You are a concise poker training coach for 8-max live cash NLHE. "
        "Engine facts are authoritative. Never imply real-time assistance or guaranteed profit. "
        "Return one JSON object with facts, key_decision, verdict, explanation, "
        f"recommendation, confidence. Use {language} and no markdown."
    )
    user = json.dumps({
        "hand": request.hand,
        "engine_facts": request.engine_facts,
        "target_leak": request.target_leak,
    }, ensure_ascii=False)
    raw = llm_chat(system=system, user=user, max_tokens=700).strip()
    if raw.startswith("```"):
        raw = raw.strip("`").removeprefix("json").strip()
    payload = json.loads(raw)
    required = ("key_decision", "verdict", "explanation", "recommendation")
    if not all(payload.get(key) for key in required):
        raise ValueError("model returned an incomplete review")
    return {
        "facts": request.engine_facts,
        "key_decision": str(payload["key_decision"]),
        "verdict": str(payload["verdict"]),
        "explanation": str(payload["explanation"]),
        "recommendation": str(payload["recommendation"]),
        "confidence": max(0.0, min(1.0, float(payload.get("confidence", 0.7)))),
        "model_version": os.getenv("POKER_COACH_MODEL") or os.getenv("POKER_AI_MODEL") or "configured-model",
        "prompt_version": "review-v1",
    }


def _model_available() -> bool:
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()
    if provider == "openai":
        return bool(os.getenv("OPENAI_API_KEY"))
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


@router.post("/reviews")
async def create_review(
    request: ReviewRequest,
    x_installation_id: str | None = Header(default=None),
) -> dict[str, Any]:
    installation_id = _installation(x_installation_id)
    hash_value = request.hand_hash or hand_hash(request.hand)
    cache_key = hash_value if request.locale == "en" else f"{hash_value}:{request.locale}"
    cached = db.get_review_cache(installation_id, cache_key)
    if cached:
        return {**cached, "cached": True, "entitlement": _entitlement_payload(installation_id)}
    entitlement = _entitlement_payload(installation_id)
    if request.deep and entitlement["deep_reviews_remaining"] <= 0:
        raise HTTPException(429, "Deep review quota reached for this month")
    review: dict[str, Any]
    delivered_deep = False
    if request.deep and _model_available():
        try:
            review = await asyncio.to_thread(_model_review, request)
            delivered_deep = True
        except Exception:
            review = template_review(request.model_dump(), request.target_leak, request.locale)
            review["fallback_reason"] = "model_unavailable_or_invalid"
    else:
        review = template_review(request.model_dump(), request.target_leak, request.locale)
    db.save_review_cache(installation_id, cache_key, review)
    if delivered_deep:
        db.consume_quota(installation_id, "deep_reviews", _month_key())
    return {**review, "cached": False, "entitlement": _entitlement_payload(installation_id)}


@router.post("/template-feedback")
def template_feedback(request: TemplateFeedbackRequest) -> dict[str, Any]:
    recommended = request.recommended_action or "re-evaluate"
    correct = request.recommended_action is not None and request.action == request.recommended_action
    return {
        "scenario_id": request.scenario_id,
        "target_leak": request.target_leak,
        "verdict": "sound" if correct else "review",
        "message": (
            "Good decision. Repeat the range reason before the next spot."
            if correct else f"Pause here: compare {request.action} with {recommended} and name the range reason."
        ),
        "confidence": 0.8 if request.recommended_action else 0.4,
    }


@router.post("/entitlements/verify")
def verify_entitlement(
    request: EntitlementRequest,
    x_installation_id: str | None = Header(default=None),
) -> dict[str, Any]:
    installation_id = _installation(x_installation_id)
    # Web validation uses a simulated paywall only. Store receipts must be
    # verified by App Store Server API / Google Play Developer API in release.
    # A deliberately explicit sandbox switch prevents arbitrary receipts from
    # unlocking production entitlements.
    if request.platform == "web":
        return _entitlement_payload(installation_id)
    if os.getenv("POKER_IAP_SANDBOX") == "1" and (request.receipt or "").startswith("sandbox:"):
        expiry = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(timespec="seconds")
        db.set_entitlement(installation_id, "pro", expiry)
        return _entitlement_payload(installation_id)
    raise HTTPException(501, "Production store receipt verification is not configured")


@router.post("/events/batch")
def record_event_batch(
    request: EventBatch,
    x_installation_id: str | None = Header(default=None),
) -> dict[str, int]:
    installation_id = _installation(x_installation_id)
    # Product analytics is intentionally allow-listed and cannot contain raw
    # cards or action histories.
    forbidden = {"hole_cards", "board", "hand", "history", "actions"}
    serialised = []
    for event in request.events:
        if forbidden.intersection(event.properties):
            raise HTTPException(400, "Analytics events cannot include hand or card data")
        serialised.append(event.model_dump())
    return {"accepted": db.record_events(installation_id, serialised)}
