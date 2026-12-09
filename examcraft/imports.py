"""Validate structured practice papers before they enter the bank."""
from io import BytesIO
import math
from zipfile import ZipFile

import pandas as pd

COLUMNS = [
    "subject", "topic", "question", "option_a", "option_b", "option_c", "option_d",
    "correct_answer", "explanation", "difficulty", "section",
]


def parse_paper(data: bytes, name: str, exam: str, source: str) -> list[dict]:
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("The question file must be 4 MB or smaller.")
    if name.lower().endswith(".xlsx"):
        with ZipFile(BytesIO(data)) as workbook:
            entries = workbook.infolist()
            if len(entries) > 200 or sum(entry.file_size for entry in entries) > 24 * 1024 * 1024:
                raise ValueError("The Excel workbook expands beyond the allowed size.")
        df = pd.read_excel(BytesIO(data), dtype=str, keep_default_na=False, nrows=201)
    else:
        df = pd.read_csv(BytesIO(data), dtype=str, keep_default_na=False, nrows=201)
    if len(df) not in range(1, 201):
        raise ValueError("Include between 1 and 200 questions.")
    df.columns = df.columns.str.strip().str.lower()
    required = {"subject", "topic", "question", "correct_answer"}
    if not required <= set(df.columns):
        raise ValueError("Missing fields: " + ", ".join(sorted(required - set(df.columns))))
    records = []
    for i, raw in enumerate(df.to_dict("records"), start=2):
        row = {key: str(raw.get(key, "")).strip() for key in COLUMNS}
        if any(not row[key] for key in required):
            raise ValueError(f"Row {i}: complete subject, topic, question, and correct_answer.")
        subject = row["subject"].title()
        if subject not in {"Physics", "Chemistry", "Mathematics"}:
            raise ValueError(f"Row {i}: use Physics, Chemistry, or Mathematics.")
        options = {key[-1].upper() for key in COLUMNS if key.startswith("option_") and row[key]}
        answer = row["correct_answer"]
        if options:
            choices = [x.strip().upper() for x in answer.split(",")]
            if len(options) < 2 or set(choices) - options or len(set(choices)) != len(choices):
                raise ValueError(f"Row {i}: include at least two choices and a valid answer key such as B or A,C.")
            answer = ",".join(sorted(choices))
            question_type = "Multiple Correct" if len(choices) > 1 else "Single Correct"
        else:
            try:
                is_number = math.isfinite(float(answer))
            except ValueError:
                is_number = False
            if not is_number:
                raise ValueError(f"Row {i}: a question without choices needs a finite numerical answer.")
            question_type = "Numerical Type"
        difficulty = row["difficulty"].title() or "Medium"
        if difficulty not in {"Easy", "Medium", "Hard"}:
            raise ValueError(f"Row {i}: difficulty must be Easy, Medium, or Hard.")
        records.append({
            **row, "exam_group": "IIT-JEE", "exam": exam, "subject": subject,
            "unit": "", "chapter": row["topic"], "question_type": question_type,
            "difficulty": difficulty, "correct_answer": answer, "avg_solve_time": 90,
            "historical_accuracy": 0.5, "source": source, "verification_status": "Verified",
            "ai_generated": 0, "section": row["section"] or subject,
        })
    return records
