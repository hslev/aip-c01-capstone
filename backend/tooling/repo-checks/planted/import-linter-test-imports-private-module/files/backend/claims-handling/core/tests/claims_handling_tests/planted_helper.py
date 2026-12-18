"""Planted: test code reaching past the domain interface.

Not named test_*.py so pytest never collects it from planted/.
"""

from claims_handling.domain._rounding import CENTS_PER_DOLLAR

__all__ = ["CENTS_PER_DOLLAR"]
