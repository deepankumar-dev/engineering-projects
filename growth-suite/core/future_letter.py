"""#98 Letter-to-future-self app: stores a message with a delivery date and
surfaces it once that date arrives."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class FutureLetter:
    author: str
    text: str
    written_on: date = field(default_factory=date.today)
    deliver_on: date = None
    delivered: bool = False


class FutureLetterBox:
    def __init__(self):
        self.letters: list[FutureLetter] = []

    def write(self, author: str, text: str, deliver_on: date) -> FutureLetter:
        if deliver_on <= date.today():
            raise ValueError("deliver_on must be in the future")
        letter = FutureLetter(author=author, text=text, deliver_on=deliver_on)
        self.letters.append(letter)
        return letter

    def due_letters(self, today: date | None = None) -> list[FutureLetter]:
        today = today or date.today()
        due = [l for l in self.letters if not l.delivered and l.deliver_on <= today]
        for l in due:
            l.delivered = True
        return due
