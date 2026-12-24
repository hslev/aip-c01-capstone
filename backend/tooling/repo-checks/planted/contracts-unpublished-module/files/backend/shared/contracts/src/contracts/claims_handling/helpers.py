"""Planted: something two contexts would share without publishing it."""


def format_claim_number(year: int, sequence: int) -> str:
    """Do a context's own work in the shared package."""
    return f"CLM-{year}-{sequence:06d}"
