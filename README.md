# Rayudu ExamCraft

A local Streamlit workspace for building practice exams, reviewing question banks, and trying timed tests.

## Features

- Import question banks from CSV, Excel, JSON, TXT, DOCX, or PDF.
- Build a paper by difficulty, section, question count, and marking scheme.
- Attempt a test, review scoring and answers, and export papers or answer keys.
- Track local questions, exams, and attempts in SQLite.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Open the URL printed by Streamlit. Start with the sample question bank or import a file you have permission to use.
