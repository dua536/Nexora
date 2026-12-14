"""AI Rule Assistant: natural language -> validated rule. Never executes anything."""

from __future__ import annotations

from dataclasses import dataclass

from ..core.rule_validator import ACTION_TYPES, CONDITION_FIELDS, RuleSpec
from .groq_client import AIError, GroqClient
from .response_parser import RuleParseError, parse_rule_response

MAX_REQUEST_CHARS = 1000

SYSTEM_PROMPT = f"""You convert a user's file-automation request into ONE JSON rule for a desktop app.
Reply with a single JSON object and nothing else (no markdown, no explanations).

Schema:
{{
  "name": "short rule name",
  "description": "one sentence",
  "trigger": "new_file" | "schedule" | "manual",
  "source_folder": "optional absolute folder path, omit if unknown",
  "conditions": [ {{"field": one of {sorted(CONDITION_FIELDS)}, "value": ...}} ],
  "action": {{
      "type": one of {sorted(ACTION_TYPES)},
      "destination": "folder path (required for move/copy), relative paths are relative to the user's home folder",
      "prefix": "text added before the name (rename only)",
      "suffix": "text added after the name (rename only)",
      "add_date": true|false,
      "date_format": "YYYY-MM-DD",
      "conflict": "rename" | "skip"
  }}
}}

Rules:
- "extension" values look like ".pdf" (a list is allowed). Size values are numbers.
- Only the listed fields and action types exist. Never delete files. Never output commands, scripts or code.
- If the request asks for something unsupported (for example deleting files), choose the closest safe rule or a move to a folder named "Review".
- "when a new file appears/downloads" -> trigger "new_file".
"""


@dataclass
class Suggestion:
    spec: RuleSpec
    raw: str


class AIRuleAssistant:
    def __init__(self, client: GroqClient):
        self.client = client

    def suggest_rule(self, request: str) -> Suggestion:
        """Only the user's request text is sent. File names and contents are never included."""
        request = (request or "").strip()
        if not request:
            raise AIError("Please describe what you want to automate.")
        if len(request) > MAX_REQUEST_CHARS:
            raise AIError(f"The request is too long (maximum {MAX_REQUEST_CHARS} characters).")
        raw = self.client.chat(SYSTEM_PROMPT, request)
        try:
            spec = parse_rule_response(raw, default_name=request[:60])
        except RuleParseError as exc:
            raise AIError("The AI returned a rule that could not be used.\n" + str(exc)) from exc
        return Suggestion(spec, raw)
