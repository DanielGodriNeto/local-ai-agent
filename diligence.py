"""Local Creation & Transparency Diligence guard for outbound prompts and OCR text.

Applies Anthropic AI Fluency (Lessons 06 & 12): detects sensitive secrets/PII
before content leaves the machine for cloud models, masks them cleanly, and
records a structured transparency audit entry without logging secret values.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Pattern


@dataclass(frozen=True)
class Finding:
    """Represents a detected sensitive pattern match without storing raw secrets."""

    kind: str
    preview: str
    start: int
    end: int


_RULES: tuple[tuple[str, Pattern[str]], ...] = (
    ("OPENAI_OR_ANTHROPIC_KEY", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{20,}\b")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("BEARER_TOKEN", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b")),
    ("PRIVATE_KEY_HEADER", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("PASSWORD_ASSIGNMENT", re.compile(r"(?i)\b(?:password|passwd|secret|api_key)\s*[:=]\s*['\"]?[^\s'\"]{6,}")),
    ("CPF", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
)


def _mask_preview(raw: str) -> str:
    if len(raw) <= 8:
        return "***"
    return f"{raw[:4]}...{raw[-2:]}"


def scan_sensitive(text: str) -> list[Finding]:
    """Return all sensitive pattern findings ordered by start position."""
    if not text:
        return []
    findings: list[Finding] = []
    for kind, pattern in _RULES:
        for match in pattern.finditer(text):
            findings.append(
                Finding(
                    kind=kind,
                    preview=_mask_preview(match.group(0)),
                    start=match.start(),
                    end=match.end(),
                )
            )
    findings.sort(key=lambda item: (item.start, item.end))
    return findings


def redact_sensitive(text: str) -> tuple[str, list[Finding]]:
    """Replace detected sensitive spans with [REDACTED:<KIND>] placeholders."""
    findings = scan_sensitive(text)
    if not findings:
        return text, []

    merged: list[Finding] = []
    for item in findings:
        if merged and item.start < merged[-1].end:
            continue
        merged.append(item)

    parts: list[str] = []
    cursor = 0
    for item in merged:
        parts.append(text[cursor:item.start])
        parts.append(f"[REDACTED:{item.kind}]")
        cursor = item.end
    parts.append(text[cursor:])
    return "".join(parts), merged


def build_diligence_entry(
    mode: str,
    destination: str,
    findings: list[Finding],
    redacted: bool,
) -> dict[str, object]:
    """Build a Transparency Diligence audit record safe for JSONL logging."""
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "delegation_mode": mode,
        "destination": destination,
        "is_local": destination in {"local", "ollama", "preset"},
        "findings_count": len(findings),
        "finding_kinds": sorted({f.kind for f in findings}),
        "redacted": redacted,
    }
