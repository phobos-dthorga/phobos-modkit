"""Whether a saved setting looks like a key, a password or another secret (1.336.0). Game-free.

A mod may save a chat service's key or a password beside its other settings. A page or a report shows such a value only when the
player asks for it, and nothing sends it anywhere. This judges by the setting's name first, then by the value's own shape; it can be
wrong either way, so a hidden value is always said to be hidden, and one that is not hidden is never promised to be harmless.

**For an AI program the rule is turned round** (`FOR_AI`, 1.341.0; phobos-rimworld's CG41): a value once sent cannot be taken back, so only
what is plainly harmless is shown, and everything else is hidden whatever its name.
"""
from __future__ import annotations

import re

HIDDEN = "(hidden: it looks like a key or password)"
HIDDEN_FROM_AI = "(hidden from AI programs)"
FOR_AI = "for an AI"         # given as `reveal`: the strict rule, which nothing the caller says can lift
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


# For an AI program: names that point at a person, a place or an account hide even a plain word, and so does any name with "key" in it.
_PRIVATE = {"key", "keys", "login", "user", "username", "email", "mail", "nick", "nickname", "account", "accounts", "pin", "host", "server",
            "address", "ip", "url", "uri", "path", "folder", "directory", "file", "person", "player", "players", "steam", "discord"}
_FLAG = re.compile(r"(?i)true|false")
_NUMBER = re.compile(r"-?\d{1,9}(?:\.\d{1,20})?(?:[eE][+-]?\d{1,3})?")          # an account's number is longer than nine digits
_WORD = re.compile(r"[A-Za-z]+(?:_[A-Za-z]+)*(?:_?\d{1,4})?")
_WORD_LENGTH = 40
_NAME = re.compile(r"[\w.\-]{1,80}")


def _plain_word(text):
    """One short word such as a Def's name or a choice from a list: never one whose capitals fall as a key's do."""
    if len(text) > _WORD_LENGTH or not _WORD.fullmatch(text):
        return False
    parts = _PART.findall(text)
    return len(text) < 10 or len(text) / len(parts) >= 3


def _key_parts(key):
    return [part for part in re.split(r"[/\[\]]", str(key)) if part]


def plain_for_ai(key, value):
    """Whether a saved value may be shown to an AI program: true or false, a number, or one short plain word, under a name that does
    not read as a secret's or a person's. Anything not sure is hidden."""
    text = str(value)
    names = _key_parts(key)
    if text.lower() in ("(empty)", ""):
        return True
    if any(name_looks_secret(name) or _PRIVATE & set(_parts(name)) for name in names):
        return False
    return bool(_FLAG.fullmatch(text) or _NUMBER.fullmatch(text) or (_plain_word(text) and not looks_secret(key, text)))


def shown_key(key, reveal=False):
    """A value's own name as it may be shown: a mod can use a player's words as names, so an odd one is hidden from an AI program."""
    if reveal != FOR_AI or all(_NAME.fullmatch(part) and not _random_looking(part) for part in _key_parts(key)):
        return key
    return HIDDEN_FROM_AI


def shown(key, value, reveal=False):
    """(what to show, whether it was hidden)."""
    if reveal == FOR_AI:
        return (value, False) if value is None or plain_for_ai(key, value) else (HIDDEN_FROM_AI, True)
    if reveal or value is None or not looks_secret(key, value):
        return value, False
    return HIDDEN, True
