"""Turn free-text answers into concrete values for the report. Pure Python, no LLM, no Discord.

- number questions: first number in the answer (digits, "10-15" ranges, common Ukrainian words),
  time units normalised to minutes ("120000 секунд" -> 2000 хв);
- scale questions: integer score, checked against the scale from the question text ("від 1 до 5");
- yes/no questions: так / ні / частково / інше.
Obvious anomalies (outside the scale, negative, a wait longer than a day) are reported separately
and excluded from min/max/mean/median.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

# Ukrainian number words that people actually type or say in short answers.
_WORDS = {
    "нуль": 0, "один": 1, "одна": 1, "одну": 1, "два": 2, "дві": 2, "три": 3, "чотири": 4, "п'ять": 5,
    "шість": 6, "сім": 7, "вісім": 8, "дев'ять": 9, "десять": 10, "п'ятнадцять": 15, "двадцять": 20,
    "тридцять": 30, "сорок": 40, "п'ятдесят": 50, "шістдесят": 60, "сто": 100,
    "пів": 0.5, "півтори": 1.5,
}
# Whole words only: "секретар" or "годиться" must not switch units on.
_UNITS = re.compile(r"(?<!\w)(сек(?:унд\w*)?|хв(?:илин\w*)?|год(?:ин\w*)?)(?!\w)")
_UNIT_TO_MIN = {"сек": 1 / 60, "хв": 1.0, "год": 60.0}
MAX_PLAUSIBLE_MINUTES = 24 * 60  # a single wait / duration longer than a day is clearly not real
_RANGE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:-|–|—|до)\s*(\d+(?:[.,]\d+)?)")
_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")
_SCALE = re.compile(r"від\s*(\d+)\s*до\s*(\d+)")
_YES = {"так", "да", "yes", "ага", "звісно", "звичайно", "встигаю", "вдається"}
_NO = {"ні", "нет", "no", "ніколи", "не"}
_PARTLY = re.compile(r"(?<!\w)(іноді|інколи|частково|буває|не завжди|по-різному|через раз)(?!\w)")


def _norm(text: str) -> str:
    return text.lower().replace("’", "'").replace("ʼ", "'")


def _first_number(text: str) -> float | None:
    if m := _RANGE.search(text):  # "10-15 хв" -> 12.5
        return (float(m[1].replace(",", ".")) + float(m[2].replace(",", "."))) / 2
    if m := _NUM.search(text):
        return float(m[0].replace(",", "."))
    for word in re.findall(r"[\w']+", text):
        if word in _WORDS:
            return float(_WORDS[word])
    return None


def parse_number(text: str) -> tuple[float, bool] | None:
    """(value, is_minutes). Time units are converted to minutes; 'півгодини' = 30."""
    t = _norm(text)
    if "півгодини" in t or "пів години" in t:
        return 30.0, True
    value = _first_number(t)
    if value is None:
        return None
    if m := _UNITS.search(t):
        return value * _UNIT_TO_MIN[m[1][:3] if m[1].startswith(("сек", "год")) else "хв"], True
    return value, False


def scale_bounds(question_text: str) -> tuple[int, int] | None:
    m = _SCALE.search(_norm(question_text))
    return (int(m[1]), int(m[2])) if m else None


_LEAD_FILLERS = re.compile(r"^(?:(?:ну|ееее?|еее|ммм|коротше|типу|якщо чесно)\s+)+")


def parse_yes_no(text: str) -> str:
    """The first meaningful word decides; «не» later in the sentence only counts if nothing else does."""
    t = _LEAD_FILLERS.sub("", re.sub(r"[^\w' -]+", " ", _norm(text)).strip())
    words = t.split()
    if not words:
        return "other"
    if _PARTLY.search(t):
        return "partly"
    if words[0] in _NO:
        return "no"
    if words[0] in _YES:
        return "yes"
    return "no" if "не" in words else "other"


@dataclass
class Anomaly:
    text: str      # the answer as written
    reason: str    # code for texts.ANOMALY_REASONS
    value: float


@dataclass
class NumericValues:
    values: list[float] = field(default_factory=list)       # valid values used in statistics
    anomalies: list[Anomaly] = field(default_factory=list)  # excluded from statistics
    unparsed: int = 0
    minutes: bool = False                                    # values are in minutes

    def stats(self) -> dict | None:
        if not self.values:
            return None
        return {"min": min(self.values), "max": max(self.values),
                "mean": statistics.fmean(self.values), "median": statistics.median(self.values),
                "n": len(self.values)}


def numeric_values(q_type: str, question_text: str, answers: list[str]) -> NumericValues:
    """Values of number/scale answers with anomalies separated."""
    out = NumericValues()
    bounds = scale_bounds(question_text) if q_type == "scale" else None
    if q_type == "scale" and bounds is None:
        bounds = (1, 5) if "шкал" in _norm(question_text) else None
    asks_minutes = q_type == "number" and bool(re.search(r"(?<!\w)хв(?:илин\w*)?(?!\w)", _norm(question_text)))  # "Скільки хвилин…" -> bare "15" is minutes
    for text in answers:
        parsed = parse_number(text)
        if parsed is None:
            out.unparsed += 1
            continue
        value, is_minutes = parsed
        is_minutes = is_minutes or asks_minutes
        out.minutes = out.minutes or is_minutes
        if bounds and not bounds[0] <= value <= bounds[1]:
            out.anomalies.append(Anomaly(text, "out_of_scale", value))
        elif value < 0:
            out.anomalies.append(Anomaly(text, "negative", value))
        elif is_minutes and value > MAX_PLAUSIBLE_MINUTES:
            out.anomalies.append(Anomaly(text, "too_long", value))
        else:
            out.values.append(value)
    return out


def yes_no_counts(answers: list[str]) -> dict[str, int]:
    counts = {"yes": 0, "no": 0, "partly": 0, "other": 0}
    for text in answers:
        counts[parse_yes_no(text)] += 1
    return counts
