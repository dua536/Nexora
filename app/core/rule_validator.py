"""Pydantic schema for automation rules and the validation helpers used everywhere.

Rules are *data only*: a fixed vocabulary of triggers, conditions and actions.
There is intentionally no way to express shell commands or Python code.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

TRIGGERS = ("new_file", "schedule", "manual")
CONDITION_FIELDS = {
    "extension": "File extension is",
    "name_contains": "Name contains",
    "name_starts_with": "Name starts with",
    "name_ends_with": "Name ends with",
    "size_greater_mb": "Size is larger than (MB)",
    "size_less_mb": "Size is smaller than (MB)",
    "older_than_days": "File is older than (days)",
}
ACTION_TYPES = {"move": "Move file", "copy": "Copy file", "rename": "Rename file"}
TRIGGER_LABELS = {"new_file": "New file detected", "schedule": "On a schedule", "manual": "Run manually"}

_ILLEGAL_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DATE_FORMAT = re.compile(r"^[YMDHms\-_. ]+$")
_NUMERIC_FIELDS = {"size_greater_mb", "size_less_mb", "older_than_days"}


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal[
        "extension", "name_contains", "name_starts_with", "name_ends_with",
        "size_greater_mb", "size_less_mb", "older_than_days",
    ]
    value: str | int | float | list[str]

    @model_validator(mode="after")
    def _check_value(self) -> Condition:
        if self.field in _NUMERIC_FIELDS:
            try:
                number = float(self.value) if not isinstance(self.value, list) else float("nan")
            except (TypeError, ValueError):
                raise ValueError(f"'{self.field}' needs a number") from None
            if number != number or number < 0:
                raise ValueError(f"'{self.field}' needs a number that is zero or greater")
            self.value = number
        elif self.field == "extension":
            raw = self.value if isinstance(self.value, list) else str(self.value).replace(";", ",").split(",")
            exts = []
            for item in raw:
                item = str(item).strip().lower().lstrip("*")
                if not item:
                    continue
                if not item.startswith("."):
                    item = "." + item
                if not re.fullmatch(r"\.[a-z0-9_+\-]{1,15}", item):
                    raise ValueError(f"'{item}' is not a valid file extension")
                exts.append(item)
            if not exts:
                raise ValueError("Please give at least one file extension, for example .pdf")
            self.value = exts
        else:
            text = str(self.value).strip()
            if not text:
                raise ValueError("The condition text must not be empty")
            if len(text) > 100:
                raise ValueError("The condition text is too long (maximum 100 characters)")
            self.value = text
        return self

    def describe(self) -> str:
        if self.field == "extension":
            return "extension is " + " / ".join(self.value)  # type: ignore[arg-type]
        labels = {
            "name_contains": "name contains",
            "name_starts_with": "name starts with",
            "name_ends_with": "name ends with",
            "size_greater_mb": "size > {} MB",
            "size_less_mb": "size < {} MB",
            "older_than_days": "older than {} days",
        }
        label = labels[self.field]
        return label.format(f"{float(self.value):g}") if "{}" in label else f"{label} “{self.value}”"


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["move", "copy", "rename"]
    destination: str | None = None
    prefix: str = ""
    suffix: str = ""
    add_date: bool = False
    date_format: str = "YYYY-MM-DD"
    conflict: Literal["rename", "skip"] = "rename"

    @field_validator("destination")
    @classmethod
    def _check_destination(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().strip('"')
        if not value:
            return None
        if "\x00" in value:
            raise ValueError("The destination contains invalid characters")
        parts = re.split(r"[\\/]+", value)
        if any(p == ".." for p in parts):
            raise ValueError("The destination must not contain '..' (path traversal is blocked)")
        return value

    @field_validator("prefix", "suffix")
    @classmethod
    def _check_affix(cls, value: str) -> str:
        if _ILLEGAL_NAME_CHARS.search(value):
            raise ValueError('Prefix/suffix must not contain any of < > : " / \\ | ? *')
        if len(value) > 60:
            raise ValueError("Prefix/suffix is too long (maximum 60 characters)")
        return value

    @field_validator("date_format")
    @classmethod
    def _check_date_format(cls, value: str) -> str:
        if not _DATE_FORMAT.fullmatch(value or ""):
            raise ValueError("Date format may only use Y, M, D, H, m, s and - _ . (example: YYYY-MM-DD)")
        return value

    @model_validator(mode="after")
    def _check_combo(self) -> Action:
        if self.type in ("move", "copy") and not self.destination:
            raise ValueError(f"A destination folder is required for '{self.type}'")
        if self.type == "rename" and not (self.prefix or self.suffix or self.add_date):
            raise ValueError("Rename needs a prefix, a suffix or 'add date'")
        return self

    def describe(self) -> str:
        if self.type in ("move", "copy"):
            return f"{self.type.capitalize()} to {self.destination}"
        bits = []
        if self.prefix:
            bits.append(f"prefix “{self.prefix}”")
        if self.suffix:
            bits.append(f"suffix “{self.suffix}”")
        if self.add_date:
            bits.append(f"date {self.date_format}")
        return "Rename: " + ", ".join(bits)


class RuleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=300)
    trigger: Literal["new_file", "schedule", "manual"] = "new_file"
    source_folder: str | None = None
    conditions: list[Condition] = Field(default_factory=list, max_length=10)
    action: Action

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The rule needs a name")
        return value

    @field_validator("source_folder")
    @classmethod
    def _blank_folder(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        if "\x00" in value:
            raise ValueError("The folder path contains invalid characters")
        return value.strip().strip('"')

    def summary(self) -> str:
        cond = " AND ".join(c.describe() for c in self.conditions) or "any file"
        return f"When: {TRIGGER_LABELS[self.trigger]} · If: {cond} · Then: {self.action.describe()}"

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def format_validation_error(exc: ValidationError) -> list[str]:
    messages = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"] if p != "__root__")
        msg = err["msg"].removeprefix("Value error, ")
        messages.append(f"{loc}: {msg}" if loc else msg)
    return messages


def validate_rule(data: dict[str, Any] | RuleSpec) -> tuple[RuleSpec | None, list[str]]:
    """Validate raw rule data. Returns (spec, []) on success or (None, errors)."""
    if isinstance(data, RuleSpec):
        data = data.to_dict()
    try:
        return RuleSpec.model_validate(data), []
    except ValidationError as exc:
        return None, format_validation_error(exc)
    except Exception as exc:  # defensive: malformed input of any kind
        return None, [f"Invalid rule: {exc}"]
