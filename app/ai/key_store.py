"""Secure storage of the Groq API key (OS credential store via ``keyring``, env var fallback)."""

from __future__ import annotations

import logging
import os

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from ..config import KEYRING_SERVICE, KEYRING_USER

log = logging.getLogger(__name__)


class SecretStorageError(Exception):
    pass


def get_api_key() -> str | None:
    """Key from the credential store first, then the ``GROQ_API_KEY`` environment variable."""
    try:
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
        if key:
            return key.strip()
    except Exception as exc:  # no backend, locked keychain, ...
        log.warning("Credential store unavailable: %s", exc)
    env = os.environ.get("GROQ_API_KEY", "").strip()
    return env or None


def key_source() -> str:
    """Where the key currently comes from: 'keyring', 'environment' or 'none'."""
    try:
        if keyring.get_password(KEYRING_SERVICE, KEYRING_USER):
            return "keyring"
    except Exception:
        pass
    return "environment" if os.environ.get("GROQ_API_KEY", "").strip() else "none"


def save_api_key(key: str) -> None:
    key = key.strip()
    if not key:
        raise SecretStorageError("The API key is empty.")
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)
    except (KeyringError, Exception) as exc:
        raise SecretStorageError(
            "The secure credential store is not available on this computer "
            f"({exc.__class__.__name__}). Set the GROQ_API_KEY environment variable or .env file instead."
        ) from exc


def delete_api_key() -> None:
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
    except PasswordDeleteError:
        pass
    except Exception as exc:
        raise SecretStorageError(f"Could not remove the stored key: {exc}") from exc
