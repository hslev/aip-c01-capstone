"""Planted: a function with too many return statements."""


def grade(score: int) -> str:
    """Grade a score."""
    if score > 90:
        return "A"
    if score > 80:
        return "B"
    if score > 70:
        return "C"
    if score > 60:
        return "D"
    if score > 50:
        return "E"
    if score > 40:
        return "F"
    return "G"


__all__ = ["grade"]
