"""Reusable text validators: reject control characters (PostgreSQL also rejects NUL bytes).

Usage: ``Annotated[str, Field(max_length=160), CleanLine]``. Text is stored verbatim (no
HTML escaping in the database); the React frontend escapes on output, which prevents stored
XSS without corrupting data.
"""

from __future__ import annotations

import re

from pydantic import AfterValidator

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SINGLE_LINE_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def check_text(value: str) -> str:
    """Multi-line free text: tabs/newlines allowed, other control characters rejected."""
    if _CONTROL.search(value):
        raise ValueError("Text must not contain control characters.")
    return value.strip()


def check_line(value: str) -> str:
    """Single-line text: no control characters or line breaks."""
    if _SINGLE_LINE_CONTROL.search(value):
        raise ValueError("Text must not contain control characters or line breaks.")
    return value.strip()


CleanText = AfterValidator(check_text)
CleanLine = AfterValidator(check_line)
