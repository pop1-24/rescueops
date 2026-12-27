"""Operator-editable pilot defaults, not brand commitments."""
from dataclasses import dataclass
from .policy import LANGS


@dataclass(frozen=True)
class Brand:
    display: str
    tone: str = "neutral"
    languages: tuple = LANGS
    actions: tuple = ("reattempt", "payment-mode", "rto", "address")
    escalate_after: int | None = None


BRANDS = {name: Brand(name) for name in (
    "The Souled Store", "Bombay Shaving Co", "boAt", "Lenskart Lite", "Sugar Cosmetics",
    "Snitch", "Wakefit", "Bewakoof", "Plum", "Mamaearth")}


def profile(name):
    return BRANDS.get(name, Brand(""))


def opener(brand, lang, text):
    greetings = {
        "friendly": ("Hi!", "Namaste!", "नमस्ते!", "வணக்கம்!"),
        "formal": ("Hello.", "Namaskar.", "नमस्कार।", "வணக்கம்."),
    }
    prefix = [brand.display, greetings.get(brand.tone, ("",)*4)[LANGS.index(lang)]]
    return " ".join(filter(None, [*prefix, text]))
