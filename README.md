<div align="center">

# Rayudu ExamCraft

**Build practice exams, attempt them, and review scoring and topic performance.**

<img alt="Python" src="https://img.shields.io/badge/Python-1d4ed8">
<img alt="Streamlit" src="https://img.shields.io/badge/Streamlit-0f766e">
<img alt="SQLite" src="https://img.shields.io/badge/SQLite-334155">
<img alt="Pandas" src="https://img.shields.io/badge/Pandas-5b21b6">

[Open live demo](https://sahithya-examcraft.onrender.com/) · [Try the workflow](#try-the-workflow) · [Architecture](#architecture) · [Quick start](#quick-start)

</div>

![ExamCraft JEE paper import workspace with source links and practice setup](docs/demo.webp)

## Import and take a JEE practice test

1. Open **Import JEE papers** and download the CSV template, or use the official JEE Main and JEE Advanced source links.
2. Upload a CSV or Excel test with your reviewed answers, topics, and explanations. Teachers and students can create tests. A source PDF can be previewed for transcription.
3. Take the timed test in **Exam Mode**. Use the question palette and section review to navigate, flag items, and revisit unanswered questions.
4. Open **Analytics** for subject and topic accuracy, answer-by-answer feedback, and downloadable revision notes.

The public demo stores progress and imports for the current browser session. Scoring is a configurable practice rule. Use the marking instructions for the source paper when comparing scores.


## Try the workflow

Answers save as you work, including when you jump with the question palette. The countdown refreshes during the attempt and the app scores saved answers when time expires.

1. Open **Exam Mode** and select **JEE Main starter practice**.
2. Start the attempt, answer a question, and submit.
3. Open **Analytics** for results, or use **Create Test** to build your own paper.

The hosted app starts with sample questions and uses a separate temporary SQLite database for each browser session. The local app uses a persistent SQLite file.

## Architecture

```mermaid
flowchart TD
    A["Question bank"] --> B["Select questions using the paper blueprint"]
    B --> C["Save and attempt test"]
    C --> D["Score answers and update topic ratings"]
    D --> E["Review results and export papers"]
```

## Quick start

From a checkout of this repository, run:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Set `EXAMCRAFT_DEMO=1` to run the hosted configuration locally. Export options include PDF, DOCX, and JSON.

## Project structure

| Path | Purpose |
| --- | --- |
| [app.py](app.py) | Practice, authoring, review, and paper exports |
| [examcraft/engine.py](examcraft/engine.py) | Deterministic question selection, scoring, and topic ratings |
| [examcraft/db.py](examcraft/db.py) | SQLite persistence and demo session isolation |
