"""Whether a saved setting looks like a key, a password or another secret (1.336.0). Game-free.

A mod may save a chat service's key or a password beside its other settings. A page or a report shows such a value only when the
player asks for it, and nothing sends it anywhere. This judges by the setting's name first, then by the value's own shape; it can be
wrong either way, so a hidden value is always said to be hidden, and one that is not hidden is never promised to be harmless.
"""
from __future__ import annotations

import re

HIDDEN = "(hidden: it looks like a key or password)"
_WORDS = {"password", "passwd", "passphrase", "passcode", "pwd", "secret", "secrets", "token", "tokens", "credential", "credentials",
          "apikey", "apikeys", "accesskey", "privatekey", "secretkey", "authkey", "licensekey", "licencekey", "bearer", "oauth",
          "webhook", "jwt"}
_BEFORE_KEY = {"api", "access", "private", "secret", "auth", "license", "licence", "client", "account", "encryption", "service",
               "openai", "claude", "anthropic", "gemini", "deepseek", "elevenlabs", "steam", "player2"}
_PART = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
# Shapes services give their keys, then a name and password inside an address, a key in its query, and a signed token.
_SHAPES = re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}|\bAIza[\w-]{30,}|\bxox[abp]-[\w-]{10,}"
                     r"|\bAKIA[A-Z0-9]{16}\b|\beyJ[\w-]{10,}\.[\w-]{10,}\.|://[^/\s:@]+:[^/\s@]+@|[?&](?:api_?key|key|token|sig|secret)=[^&\s]{8,}"
                     r"|/api/webhooks/\d+/|-----BEGIN [A-Z ]*PRIVATE KEY", re.IGNORECASE)
_LONG = re.compile(r"[A-Za-z0-9]{24,}")
_NAMED_INSIDE = re.compile(r"[<\"']([A-Za-z_][\w.-]{2,60})[>\"']\s*[:=]?\s*[\"']?([^<\"'\s]+)")


def _parts(name):
    return [part.lower() for part in _PART.findall(name)]


def name_looks_secret(name):
    """Whether one setting's name reads as a secret's: apiKey, SteamToken, password2. A hotkey or a key binding does not."""
    parts = _parts(name)
    if any(part in _WORDS for part in parts) or "".join(parts) in _WORDS:
        return True
    return any(second in ("key", "keys") and first in _BEFORE_KEY for first, second in zip(parts, parts[1:]))


def _random_looking(text):
    """A long unbroken run of capitals, small letters and scattered digits, or 40 or more hexadecimal digits: a key's shape. A Def's
    name holds its digits together, and a plain identifier is 32 hexadecimal digits, so neither is taken for one."""
    for found in _LONG.findall(text):
        mixed = any(c.isupper() for c in found) and any(c.islower() for c in found)
        if mixed and len(re.findall(r"\d+", found)) >= 3:
            return True
        if len(found) >= 40 and re.fullmatch(r"[0-9a-f]+|[0-9A-F]+", found) and not found.isdigit():
            return True
    return False


def looks_secret(key, value):
    """Whether a saved value should stay hidden until asked for. Every part of a nested key counts (accounts[0]/token)."""
    text = str(value or "")
    if text.lower() in ("", "(empty)", "true", "false", "0", "null", "none"):
        return False                       # nothing to hide, even under a secret's name
    if any(name_looks_secret(part) for part in re.split(r"[/\[\].]", str(key)) if part):
        return True
    if _SHAPES.search(text) or _random_looking(text):
        return True
    return any(name_looks_secret(name) and held.lower() not in ("true", "false", "0") for name, held in _NAMED_INSIDE.findall(text[:20000]))


def shown(key, value, reveal=False):
    """(what to show, whether it was hidden)."""
    if reveal or value is None or not looks_secret(key, value):
        return value, False
    return HIDDEN, True
