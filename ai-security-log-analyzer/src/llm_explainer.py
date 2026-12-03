"""Generate a two-sentence, evidence-cited explanation for each alert.

The LLM only writes prose — it never changes severity or which alerts exist,
those are decided deterministically by rules.py / ml_detector.py. Results are
cached on disk keyed by a hash of the alert + evidence, and every call falls
back to a template if the API errors or no key is configured, so the pipeline
never breaks with the network off.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

CACHE_DIR = Path("llm_cache")
ANTHROPIC_MODEL = "claude-sonnet-5"
GROQ_MODEL = "openai/gpt-oss-120b"  # free tier at console.groq.com; check `client.models.list()` if this is retired


def _build_prompt(alert, evidence_lines: list[str]) -> str:
    return (
        f"You are a SOC analyst assistant. A detection rule '{alert.rule_name}' fired for source IP "
        f"{alert.source_ip}. Evidence log lines:\n" + "\n".join(evidence_lines[:5]) + "\n\n"
        "Respond with exactly two sentences summarizing what happened and why it's suspicious, "
        "then a third line starting with 'ACTION:' giving one recommended action. Cite the evidence."
    )


def _split_response(text: str) -> tuple[str, str]:
    text = text.strip()
    if "ACTION:" in text:
        summary, action = text.split("ACTION:", 1)
        return summary.strip(), action.strip()
    return text, "Review manually."


def _call_groq(alert, evidence_lines: list[str], api_key: str) -> dict | None:
    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            # gpt-oss models spend part of the budget on hidden reasoning tokens
            # before the visible answer, so this needs more headroom than a
            # plain chat model would.
            max_tokens=600,
            messages=[{"role": "user", "content": _build_prompt(alert, evidence_lines)}],
        )
        summary, action = _split_response(response.choices[0].message.content)
        return {"summary": summary, "recommended_action": action, "source": "llm:groq"}
    except Exception:
        return None


def _call_anthropic(alert, evidence_lines: list[str], api_key: str) -> dict | None:
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=300,
            messages=[{"role": "user", "content": _build_prompt(alert, evidence_lines)}],
        )
        summary, action = _split_response(response.content[0].text)
        return {"summary": summary, "recommended_action": action, "source": "llm:anthropic"}
    except Exception:
        return None


def _cache_key(alert, evidence_lines: list[str]) -> str:
    payload = f"{alert.rule_name}|{alert.source_ip}|{alert.window_start}|{'|'.join(evidence_lines)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _template_fallback(alert, evidence_lines: list[str]) -> dict:
    n = len(evidence_lines)
    templates = {
        "brute_force": (
            f"Detected {n} rapid failed login attempts from {alert.source_ip} against a single account, "
            "consistent with an automated brute-force attack. The account's failure rate spiked far above "
            "normal baseline within a few minutes.",
            "Block the source IP at the firewall and force a password reset for the targeted account.",
        ),
        "credential_stuffing": (
            f"Detected {n} failed logins from {alert.source_ip} spread across many distinct usernames, "
            "consistent with credential stuffing using a leaked password list. Each username was tried only "
            "once or twice, unlike a focused brute-force attack.",
            "Block the source IP, enable rate limiting per source IP, and check for successful logins among the tried usernames.",
        ),
        "odd_hour_login": (
            f"A successful login from {alert.source_ip} occurred well outside normal business hours, "
            "which may indicate account compromise or an unauthorized off-hours access. Evidence includes "
            f"{n} matching event(s).",
            "Verify the login with the account owner and review recent activity from this session.",
        ),
        "ml_anomaly": (
            f"The isolation forest model flagged traffic from {alert.source_ip} as statistically anomalous "
            "relative to normal login behavior across attempt volume, failure rate, and timing. "
            f"{n} events fell in the flagged window.",
            "Manually review the evidence events; this is a statistical outlier, not a signature match.",
        ),
    }
    summary, action = templates.get(
        alert.rule_name,
        (f"Anomalous activity detected from {alert.source_ip} ({n} evidence events).", "Review manually."),
    )
    return {"summary": summary, "recommended_action": action, "source": "template"}


def explain_alert(alert, evidence_lines: list[str], use_llm: bool = True) -> dict:
    """Return {"summary": str, "recommended_action": str, "source": "llm"|"template"}."""
    CACHE_DIR.mkdir(exist_ok=True)
    key = _cache_key(alert, evidence_lines)
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    result = None
    if use_llm:
        groq_key = os.environ.get("GROQ_API_KEY")
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        if groq_key:
            result = _call_groq(alert, evidence_lines, groq_key)
        if result is None and anthropic_key:
            result = _call_anthropic(alert, evidence_lines, anthropic_key)

    if result is None:
        result = _template_fallback(alert, evidence_lines)

    cache_file.write_text(json.dumps(result), encoding="utf-8")
    return result
