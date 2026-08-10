from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Iterable

import pandas as pd


@dataclass(frozen=True)
class ScoreItem:
    question_id: int
    status: str
    marks: float
    user_answer: str
    correct_answer: str


def normalize_answer(value: Any) -> str:
    text = str(value or "").strip().upper().replace(" ", "")
    if "," in text:
        return ",".join(sorted(part for part in text.split(",") if part))
    return text


def is_correct(user: Any, correct: Any, question_type: str, tolerance: float = 0.0) -> bool:
    u = normalize_answer(user)
    c = normalize_answer(correct)
    if not u:
        return False
    if question_type in {"Numerical Type", "Integer Type"}:
        try:
            return math.isclose(float(u), float(c), abs_tol=float(tolerance), rel_tol=0.0)
        except ValueError:
            return False
    return u == c


def score_attempt(questions: Iterable[dict[str, Any]], answers: dict[int, str]) -> dict[str, Any]:
    """Pure scoring function. It has no Streamlit or database dependency."""
    items: list[ScoreItem] = []
    score = 0.0
    maximum = 0.0
    for q in questions:
        qid = int(q["id"])
        user = normalize_answer(answers.get(qid, ""))
        correct = normalize_answer(q.get("correct_answer", ""))
        positive = float(q.get("positive_marks", 4.0))
        negative = float(q.get("negative_marks", -1.0))
        zero = float(q.get("zero_marks", 0.0))
        maximum += positive
        if not user:
            status, marks = "Not Answered", zero
        elif is_correct(user, correct, str(q.get("question_type", "")), float(q.get("tolerance", 0.0))):
            status, marks = "Correct", positive
        else:
            status, marks = "Incorrect", negative
        score += marks
        items.append(ScoreItem(qid, status, marks, user, correct))
    return {
        "score": round(score, 4),
        "maximum": round(maximum, 4),
        "items": items,
        "correct": sum(i.status == "Correct" for i in items),
        "incorrect": sum(i.status == "Incorrect" for i in items),
        "unanswered": sum(i.status == "Not Answered" for i in items),
    }


def generate_test(bank: pd.DataFrame, blueprint: pd.DataFrame, seed: int) -> tuple[pd.DataFrame, list[str]]:
    rng = random.Random(int(seed))
    selected: list[pd.DataFrame] = []
    shortages: list[str] = []
    used: set[int] = set()
    for _, row in blueprint.iterrows():
        requested = max(int(row.get("Questions", 0)), 0)
        if requested == 0:
            continue
        pool = bank[
            (bank["subject"] == str(row["Subject"]))
            & (bank["question_type"] == str(row["Question Type"]))
            & (~bank["id"].isin(used))
        ]
        difficulty = str(row.get("Difficulty", "Any"))
        if difficulty != "Any":
            pool = pool[pool["difficulty"] == difficulty]
        take = min(requested, len(pool))
        if take < requested:
            shortages.append(
                f"{row['Subject']} / {row['Section']} / {row['Question Type']}: requested {requested}, available {take}."
            )
        if take:
            indices = rng.sample(list(pool.index), take)
            chosen = pool.loc[indices].copy()
            used.update(int(x) for x in chosen["id"].tolist())
            chosen["section"] = str(row["Section"])
            chosen["positive_marks"] = float(row["Positive Marks"])
            chosen["negative_marks"] = float(row["Negative Marks"])
            chosen["zero_marks"] = float(row["Zero Marks"])
            selected.append(chosen)
    if not selected:
        return pd.DataFrame(), shortages
    test = pd.concat(selected, ignore_index=True)
    test.insert(0, "question_number", range(1, len(test) + 1))
    return test, shortages


def update_elo(current: float, difficulty: str, correct: bool, k: float = 24.0) -> float:
    difficulty_rating = {"Easy": 900.0, "Medium": 1200.0, "Hard": 1500.0}.get(difficulty, 1200.0)
    expected = 1.0 / (1.0 + 10 ** ((difficulty_rating - current) / 400.0))
    actual = 1.0 if correct else 0.0
    return round(current + k * (actual - expected), 2)