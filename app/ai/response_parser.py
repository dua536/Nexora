"""Turns raw model text into a validated :class:`RuleSpec` (or a clear error)."""

from __future__ import annotations

import json
import re
from typing import Any

from ..core.rule_validator import RuleSpec, validate_rule

_DANGEROUS_KEYS = {"command", "commands", "shell", "script", "code", "exec", "execute", "python", "cmd", "powershell", "bash", "eval", "run"}
_TOP_LEVEL = {"name", "description", "trigger", "source_folder", "conditions", "action"}


class RuleParseError(Exception):
    def __init__(self, message: str, details: list[str] | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or []

    def __str__(self) -> str:
        return self.message + ("\n" + "\n".join(f"• {d}" for d in self.details) if self.details else "")


def extract_json_text(text: str) -> str:
    """Pull the first JSON object out of ``text`` (handles ```json fences and chatter)."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced.group(1)
    start = text.find("{")
    if start < 0:
        raise RuleParseError("The AI answer did not contain a JSON rule.")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise RuleParseError("The AI answer contained incomplete JSON.")


def _find_dangerous(node: Any, path: str = "") -> str | None:
    if isinstance(node, dict):
        for k, v in node.items():
            if str(k).lower() in _DANGEROUS_KEYS:
                return f"{path}{k}"
            found = _find_dangerous(v, f"{path}{k}.")
            if found:
                return found
    elif isinstance(node, list):
        for i, v in enumerate(node):
            found = _find_dangerous(v, f"{path}{i}.")
            if found:
                return found
    return None


def _normalise(data: dict[str, Any], default_name: str) -> dict[str, Any]:
    """Tolerate small, harmless format differences, e.g. ``condition`` vs ``conditions``."""
    data = dict(data)
    if "condition" in data and "conditions" not in data:
        cond = data.pop("condition")
        if isinstance(cond, dict) and cond and "field" not in cond:
            cond = [{"field": ("extension" if k == "extension" else k), "value": v} for k, v in cond.items()]
        data["conditions"] = cond if isinstance(cond, list) else ([cond] if cond else [])
    action = data.get("action")
    if isinstance(action, str):
        action = {"type": action}
        for key in ("destination", "prefix", "suffix"):
            if key in data:
                action[key] = data[key]
        data["action"] = action
    if isinstance(action, dict) and "type" not in action and "action" in action:
        action["type"] = action.pop("action")
    trigger = str(data.get("trigger", "new_file")).strip().lower().replace(" ", "_").replace("-", "_")
    data["trigger"] = {"new_file_detected": "new_file", "file_created": "new_file", "on_schedule": "schedule"}.get(trigger, trigger)
    data.setdefault("name", default_name)
    data.setdefault("description", "")
    return {k: v for k, v in data.items() if k in _TOP_LEVEL}


def parse_rule_response(text: str, default_name: str = "AI suggested rule") -> RuleSpec:
    """Parse and validate. Raises :class:`RuleParseError` for anything unusable."""
    if not text or not text.strip():
        raise RuleParseError("The AI answer was empty.")
    raw = extract_json_text(text)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuleParseError(f"The AI answer was not valid JSON ({exc.msg}).") from exc
    if not isinstance(data, dict):
        raise RuleParseError("The AI answer must be a single JSON object.")
    bad = _find_dangerous(data)
    if bad:
        raise RuleParseError(f"The suggestion contains '{bad}', which looks like executable content. NEXORA only accepts plain rules.")
    spec, errors = validate_rule(_normalise(data, default_name))
    if spec is None:
        raise RuleParseError("The suggested rule is not valid:", errors)
    return spec
