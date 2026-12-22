"""Make untrusted text inert in terminals, CI logs and Markdown.

Validated identifiers already exclude every dangerous character. Escaping again on output
means a future parsing mistake stays a cosmetic bug instead of an injection.
"""

from __future__ import annotations

import re
import unicodedata

MAX_TEXT = 400
_MARKDOWN = re.compile(r"([\\`*_{}\[\]()#+!|<>&~^$@-])")


def plain(text: str) -> str:
    """Escape controls, bidi overrides, invisible characters and all non-ASCII text.

    A leading or doubled colon is broken up because CI systems read '::' and '##[' as
    commands wherever a log line contains them.
    """
    shortened = text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "..."
    safe = "".join(
        ch if " " <= ch <= "~" else ch.encode("unicode_escape").decode("ascii")
        for ch in unicodedata.normalize("NFC", shortened)
    )
    return safe.replace("::", ":\\x3a").replace("##[", "#\\x23[")


def markdown(text: str) -> str:
    """Escape text for use anywhere in a Markdown document, including table cells."""
    return _MARKDOWN.sub(r"\\\1", plain(text))


def code(text: str) -> str:
    """Render a value as a code span. Characters that could end the span are replaced."""
    inert = plain(text).replace("`", "\\x60").replace("|", "\\x7c")
    return f"`{inert.replace('<', '\\x3c').replace('>', '\\x3e')}`"
