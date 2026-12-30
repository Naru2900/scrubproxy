import re

RULES = [
    ("OPENAI_KEY", re.compile(r"sk-[a-zA-Z0-9_-]{20,}")),
    ("AWS_KEY", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("JWT", re.compile(r"eyJ[a-zA-Z0-9_-]+\.eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+")),
    ("EMAIL", re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")),
    ("PHONE", re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b")),
]


class SessionRedactor:
    """In-memory map per request. Nothing touches disk."""

    def __init__(self):
        self.to_token: dict[str, str] = {}
        self.to_real: dict[str, str] = {}
        self.counts: dict[str, int] = {}

    def _replace(self, label: str, match: re.Match) -> str:
        val = match.group(0)
        if val in self.to_token:
            return self.to_token[val]

        idx = self.counts.get(label, 0) + 1
        self.counts[label] = idx
        token = f"<{label}_{idx}>"

        self.to_token[val] = token
        self.to_real[token] = val
        return token

    def mask(self, text: str) -> str:
        for label, pattern in RULES:
            text = pattern.sub(lambda m, l=label: self._replace(l, m), text)
        return text

    def unmask(self, text: str) -> str:
        for token, original in self.to_real.items():
            text = text.replace(token, original)
        return text

    def summary(self) -> dict[str, int]:
        return dict(self.counts)
