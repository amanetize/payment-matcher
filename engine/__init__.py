"""Payment Matcher engine. Pure standard library, no third-party dependencies.

    from engine import match, summarize
    results = match(invoice_rows, bank_rows, mode="final")   # or mode="b0"
"""

from .pipeline import alias_key, match, summarize
from .normalize import paise_to_str

__all__ = ["match", "summarize", "paise_to_str", "alias_key"]
