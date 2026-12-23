"""Single source of text limits and character rules for Flask and the forms."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TextField:
    label: str
    limit: int
    required: bool = False
    punctuation: str | None = None

    @property
    def pattern(self):
        """HTML pattern matches the entire input. Escape punctuation for Unicode sets."""
        if self.punctuation is not None:
            symbols = "".join(fr"\x{ord(char):02x}" for char in self.punctuation)
            return r"[\p{L}\p{N} " + symbols + "]*"
        # Mirror str.isprintable() by excluding Unicode categories C and Z except space.
        prefix = r"(?=.*\S)" if self.required else ""
        return prefix + r"(?:[^\p{C}\p{Z}<>]| )*"

    @property
    def hint(self):
        if self.punctuation is not None:
            symbols = " ".join(self.punctuation)
            return f"Use letters, numbers, spaces or any of these symbols {symbols}"
        return "Use one line of text without HTML tags, angle brackets or control characters."

    def error(self, value: str) -> str | None:
        # Check the submitted text before stripping spaces or supplying a default memo.
        if not value.isprintable() or "<" in value or ">" in value:
            return (
                f"{self.label} contains unsupported characters. "
                "HTML tags, angle brackets and control characters are not allowed."
            )
        if self.punctuation is not None and any(
            not (ch.isalnum() or ch == " " or ch in self.punctuation) for ch in value
        ):
            return f"{self.label} contains unsupported characters. {self.hint}"
        # HTML maxlength counts UTF-16 code units, including two for each non-BMP character.
        if len(value.encode("utf-16-le")) > 2 * self.limit:
            return f"{self.label} must be at most {self.limit} characters."
        if self.required and not value.strip():
            return f"{self.label} is required."
        return None


TEXT_FIELDS = {
    "memo": TextField("Memo", 140, punctuation=".,-_'/()&#!?:"),
    "body": TextField("Support note", 500, required=True),
    "name": TextField("Full name", 80, required=True),
    "q": TextField("Search query", 100),
}
