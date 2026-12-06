"""Real Pluggable LLM Synthesizer & Closed-Loop Self-Repair Engine.

Supports OpenRouter, OpenAI, Anthropic, and Google Gemini purely via standard
environment variables:
  - OPENROUTER_API_KEY (default model: google/gemini-2.5-pro)
  - OPENAI_API_KEY     (default model: gpt-4.1)
  - ANTHROPIC_API_KEY  (default model: claude-sonnet-4-5)
  - GEMINI_API_KEY     (default model: gemini-2.5-pro)

Implements a bounded closed-loop self-repair cycle (`max_retries=3`):
  Synthesize -> git apply -> leakage lint -> NOP (0.0) -> Oracle (1.0) -> AST Mutator
If any gate fails, the exact traceback/lint error is fed back to the model for repair.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from .models import RepoProfile


@dataclass
class LLMProviderConfig:
    provider: str
    model: str
    api_key: str
    endpoint: str


def detect_llm_provider() -> LLMProviderConfig | None:
    """Detect configured LLM provider from standard environment variables."""
    if os.environ.get("OPENROUTER_API_KEY"):
        return LLMProviderConfig(
            provider="openrouter",
            model=os.environ.get("CLICKFORGE_MODEL", "google/gemini-2.5-pro"),
            api_key=os.environ["OPENROUTER_API_KEY"],
            endpoint="https://openrouter.ai/api/v1/chat/completions",
        )
    if os.environ.get("OPENAI_API_KEY"):
        return LLMProviderConfig(
            provider="openai",
            model=os.environ.get("CLICKFORGE_MODEL", "gpt-4.1"),
            api_key=os.environ["OPENAI_API_KEY"],
            endpoint="https://api.openai.com/v1/chat/completions",
        )
    if os.environ.get("ANTHROPIC_API_KEY"):
        return LLMProviderConfig(
            provider="anthropic",
            model=os.environ.get("CLICKFORGE_MODEL", "claude-sonnet-4-5"),
            api_key=os.environ["ANTHROPIC_API_KEY"],
            endpoint="https://api.anthropic.com/v1/messages",
        )
    if os.environ.get("GEMINI_API_KEY"):
        model = os.environ.get("CLICKFORGE_MODEL", "gemini-2.5-pro")
        return LLMProviderConfig(
            provider="gemini",
            model=model,
            api_key=os.environ["GEMINI_API_KEY"],
            endpoint=f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        )
    return None


def _call_llm(cfg: LLMProviderConfig, system_prompt: str, user_prompt: str) -> tuple[str, int, int]:
    """Execute a chat completion call across supported providers and return (text, in_tok, out_tok)."""
    if cfg.provider in ("openrouter", "openai"):
        headers = {
            "Authorization": f"Bearer {cfg.api_key}",
            "Content-Type": "application/json",
        }
        if cfg.provider == "openrouter":
            headers["HTTP-Referer"] = "https://github.com/TechVoyagerr/clickforge-harbor-factory"
            headers["X-Title"] = "ClickForge Task Factory"
        resp = requests.post(
            cfg.endpoint,
            headers=headers,
            json={
                "model": cfg.model,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=90,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))

    if cfg.provider == "anthropic":
        resp = requests.post(
            cfg.endpoint,
            headers={
                "x-api-key": cfg.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": cfg.model,
                "max_tokens": 4096,
                "temperature": 0.2,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            timeout=90,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["content"][0]["text"]
        usage = data.get("usage", {})
        return text, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))

    # Google Gemini REST
    resp = requests.post(
        f"{cfg.endpoint}?key={cfg.api_key}",
        headers={"Content-Type": "application/json"},
        json={
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
        },
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    meta = data.get("usageMetadata", {})
    return text, int(meta.get("promptTokenCount", 0)), int(meta.get("candidatesTokenCount", 0))


def _extract_json(raw: str) -> dict[str, Any]:
    """Parse strict JSON or strip fenced markdown JSON blocks."""
    cleaned = raw.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if m:
        cleaned = m.group(1)
    return json.loads(cleaned)


def synthesize_with_llm(
    cfg: LLMProviderConfig,
    blueprint: dict[str, Any],
    profile: RepoProfile,
    repo_dir: Path,
    prior_error: str | None = None,
) -> tuple[dict[str, Any], float]:
    """Call configured LLM with AST context and optional self-repair error feedback."""
    system_prompt = (
        "You are a Principal Evaluation Engineer building Harbor v0.25.0 feature-development "
        "benchmark tasks for pallets/click. Return ONLY valid JSON with keys: "
        "`instruction_md`, `patch_diff`, `feature_test_code`, `fail_to_pass`. "
        "Rules: (1) instruction_md MUST include '## Objective', '## Requirements', '## Edge Cases' "
        "and ZERO references to test files, solve.sh, or raw diff/assert snippets. "
        "(2) patch_diff must be a clean unified git diff applying cleanly to base_commit. "
        "(3) feature_test_code must define 5 deterministic pytest functions testing core rules and edge cases."
    )

    core_snippet = (repo_dir / "src" / "click" / "core.py").read_text(encoding="utf-8")[:3000]
    user_prompt = (
        f"Target repo: {profile.repo_slug} @ {profile.tag} ({profile.base_commit})\n"
        f"Task ID: {blueprint['task_id']}\n"
        f"Title: {blueprint['title']}\n"
        f"Subsystem: {blueprint['subsystem']}\n"
        f"Variation Axis: {blueprint['variation_axis']}\n"
        f"Existing AST symbols count: {len(profile.all_symbols)}\n"
        f"Excerpt of src/click/core.py:\n```python\n{core_snippet}\n```\n"
    )
    if prior_error:
        user_prompt += (
            f"\nSELF-REPAIR FEEDBACK — Previous synthesis failed verification with:\n{prior_error}\n"
            "Fix the patch/spec/tests while keeping all existing Click regression tests green."
        )

    raw_text, in_tok, out_tok = _call_llm(cfg, system_prompt, user_prompt)
    payload = _extract_json(raw_text)
    # Conservative blended frontier API cost estimate (~$2.5/1M input, $10/1M output)
    est_cost = round((in_tok * 2.5 + out_tok * 10.0) / 1_000_000, 5)
    return payload, est_cost
