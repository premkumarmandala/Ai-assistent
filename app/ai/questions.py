"""Cheap, instant question detection on transcript lines (no API call)."""
import re

# polite fillers and meeting chatter that end in "?" but need no answer
FILLERS = {"right", "okay", "ok", "you know", "isn't it", "is it", "really", "sorry", "pardon", "what", "yes",
           "can you hear me", "can you see my screen", "am i audible", "are you there", "is that clear",
           "does that make sense", "any questions"}

_LEAD = r"^(?:(?:so|and|but|okay|ok|well|now|also|then|alright|yeah)[,\s]+)*"
_ENGLISH = re.compile(
    _LEAD + r"(?:"
    r"(?:can|could|would|will) you\b"
    r"|(?:please\s+)?(?:explain|describe|tell (?:me|us)|walk (?:me|us) through|talk (?:me|us) through"
    r"|give (?:me|us)|help (?:me|us) understand)\b"
    r"|(?:what|how|why|when|where|who|which)(?:'s|\s+(?:is|are|was|were|do|does|did|would|should|can|could|will"
    r"|much|many|long|often|about|if|happens|kind|type|one|exactly))\b"
    r"|(?:do|does|did|have|has|is|are) (?:you|we|they|it|this|that|there)\b.*\b(?:or|ever|any|already)\b"
    r")")
# Telugu: what, what (colloquial), why, how, when, where, who, which, how many, how much
TELUGU = ("ఏమిటి", "ఏంటి", "ఎందుకు", "ఎలా", "ఎప్పుడు", "ఎక్కడ", "ఎవరు", "ఏది", "ఎన్ని", "ఎంత")


# "I'll send it tonight, okay?": the "?" belongs to the tag, not to a real question
_TAG = re.compile(r",\s*(?:huh|right|okay|ok|yeah|no|isn't it|you know)$")


def is_question(text: str) -> bool:
    text = text.strip()
    core = text.lower().strip(" .!?,;:\"'")
    if not core or core in FILLERS:
        return False
    if any(word in text for word in TELUGU):
        return True
    untagged = _TAG.sub("", core)
    if len(untagged.split()) < 3:  # "Really?", "Why not?"
        return False
    return (untagged == core and text.endswith(("?", "？"))) or bool(_ENGLISH.match(untagged))
