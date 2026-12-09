from __future__ import annotations

import json
import os
from tempfile import TemporaryDirectory
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "examcraft.db"


def database_path() -> Path:
    if os.getenv("EXAMCRAFT_DEMO") != "1":
        return DB_PATH

    import streamlit as st

    if "examcraft_data" not in st.session_state:
        st.session_state.examcraft_data = TemporaryDirectory(prefix="examcraft-")
    return Path(st.session_state.examcraft_data.name) / "examcraft.db"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(database_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with connect() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS questions (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              exam_group TEXT NOT NULL, exam TEXT NOT NULL, subject TEXT NOT NULL,
              unit TEXT DEFAULT '', chapter TEXT DEFAULT '', topic TEXT DEFAULT '',
              question_type TEXT NOT NULL, question TEXT NOT NULL,
              option_a TEXT DEFAULT '', option_b TEXT DEFAULT '', option_c TEXT DEFAULT '', option_d TEXT DEFAULT '',
              correct_answer TEXT NOT NULL, explanation TEXT DEFAULT '', difficulty TEXT NOT NULL DEFAULT 'Medium',
              avg_solve_time INTEGER DEFAULT 90, historical_accuracy REAL DEFAULT 0.5,
              source TEXT DEFAULT 'Seed', verification_status TEXT DEFAULT 'Verified',
              ai_generated INTEGER DEFAULT 0, edit_history TEXT DEFAULT '[]', created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tests (
              id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, exam_group TEXT NOT NULL, exam TEXT NOT NULL,
              duration INTEGER NOT NULL, seed INTEGER NOT NULL, blueprint TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS test_questions (
              test_id INTEGER NOT NULL, question_id INTEGER NOT NULL, question_number INTEGER NOT NULL,
              section TEXT NOT NULL, positive_marks REAL NOT NULL, negative_marks REAL NOT NULL, zero_marks REAL NOT NULL,
              snapshot TEXT NOT NULL, PRIMARY KEY(test_id, question_number), FOREIGN KEY(test_id) REFERENCES tests(id)
            );
            CREATE TABLE IF NOT EXISTS attempts (
              id INTEGER PRIMARY KEY AUTOINCREMENT, test_id INTEGER NOT NULL, student TEXT NOT NULL,
              started_at TEXT NOT NULL, submitted_at TEXT, status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
              answers TEXT NOT NULL DEFAULT '{}', review_flags TEXT NOT NULL DEFAULT '[]', score REAL,
              maximum REAL, result_json TEXT, FOREIGN KEY(test_id) REFERENCES tests(id)
            );
            CREATE TABLE IF NOT EXISTS topic_ratings (
              student TEXT NOT NULL, topic TEXT NOT NULL, rating REAL NOT NULL DEFAULT 1200,
              observations INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
              PRIMARY KEY(student, topic)
            );
            """
        )
        count = c.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        if count == 0:
            seed_questions(c)


def seed_questions(c: sqlite3.Connection) -> None:
    rows = [
        ("IIT-JEE","JEE Main","Mathematics","Algebra","Quadratic Equations","Roots","Single Correct","If x² - 5x + 6 = 0, the roots are:","1 and 6","2 and 3","-2 and -3","3 and 6","B","Factor as (x-2)(x-3)=0.","Easy",60,0.78),
        ("IIT-JEE","JEE Main","Physics","Mechanics","Kinematics","Motion","Numerical Type","A body starts from rest with acceleration 2 m/s². Its speed after 5 s is:","","","","","10","Use v=u+at=10 m/s.","Easy",60,0.82),
        ("IIT-JEE","JEE Main","Chemistry","Physical Chemistry","Atomic Structure","Orbitals","Single Correct","The maximum number of electrons in one orbital is:","1","2","4","8","B","Pauli exclusion principle permits two electrons.","Easy",45,0.88),
        ("IIT-JEE","JEE Advanced","Mathematics","Calculus","Differentiation","Derivative","Multiple Correct","For f(x)=x², select the true statements.","f'(x)=2x","f''(x)=2","f'(0)=1","f is decreasing for x>0","A,B","Differentiate once and twice.","Medium",100,0.62),
        ("IIT-JEE","JEE Advanced","Physics","Electricity","Electrostatics","Coulomb Law","Integer Type","Two equal charges repel with force F. If distance doubles, F becomes F/n. Find n.","","","","","4","Coulomb force varies inversely as r².","Medium",90,0.66),
        ("NEET","NEET","Botany","Plant Physiology","Photosynthesis","Pigments","Single Correct","The primary photosynthetic pigment is:","Chlorophyll a","Chlorophyll b","Carotene","Xanthophyll","A","Chlorophyll a is the primary reaction-centre pigment.","Easy",40,0.91),
        ("NEET","NEET","Zoology","Human Physiology","Circulation","Heart","Single Correct","Which chamber pumps oxygenated blood into systemic circulation?","Right atrium","Right ventricle","Left atrium","Left ventricle","D","The left ventricle pumps blood into the aorta.","Medium",55,0.79),
        ("NEET","NEET","Physics","Mechanics","Units","SI Units","Single Correct","The SI unit of force is:","Joule","Pascal","Newton","Watt","C","Force is measured in newtons.","Easy",30,0.94),
        ("NEET","NEET","Chemistry","Organic Chemistry","Hydrocarbons","Alkanes","Numerical Type","Number of carbon atoms in propane is:","","","","","3","Propane has formula C3H8.","Easy",30,0.95),
        ("Olympiad","IOQM","Mathematics","Number Theory","Divisibility","Divisors","Integer Type","How many positive divisors does 36 have?","","","","","9","36=2²×3², so divisor count is (2+1)(2+1)=9.","Hard",120,0.52),
        ("Olympiad","RMO","Mathematics","Geometry","Triangles","Angles","Single Correct","The sum of interior angles of a Euclidean triangle is:","90°","180°","270°","360°","B","Triangle angle sum theorem.","Easy",35,0.96),
        ("Olympiad","Physics Olympiad","Physics","Mechanics","Energy","Conservation","Multiple Correct","For an isolated mechanical system, which can remain conserved?","Total energy","Linear momentum","Mechanical energy always","Charge","A,B,D","Conservation depends on the system and interactions.","Hard",150,0.45),
    ]
    c.executemany(
        """INSERT INTO questions(exam_group,exam,subject,unit,chapter,topic,question_type,question,
        option_a,option_b,option_c,option_d,correct_answer,explanation,difficulty,avg_solve_time,historical_accuracy,
        source,verification_status,ai_generated,edit_history,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'Seed','Verified',0,'[]',?)""",
        [r + (now(),) for r in rows],
    )


def questions_df() -> pd.DataFrame:
    with connect() as c:
        return pd.read_sql_query("SELECT * FROM questions ORDER BY id", c)


def insert_question(c: sqlite3.Connection, data: dict[str, Any]) -> int:
    fields = ["exam_group","exam","subject","unit","chapter","topic","question_type","question","option_a","option_b","option_c","option_d","correct_answer","explanation","difficulty","avg_solve_time","historical_accuracy","source","verification_status","ai_generated"]
    values = [data.get(f, "") for f in fields]
    cur = c.execute(
        f"INSERT INTO questions({','.join(fields)},edit_history,created_at) VALUES({','.join('?' for _ in fields)},'[]',?)",
        values + [now()],
    )
    return int(cur.lastrowid)


def add_question(data: dict[str, Any]) -> int:
    with connect() as c:
        return insert_question(c, data)


def import_practice_test(title: str, duration: int, records: list[dict], negative_marks: float) -> int:
    with connect() as c:
        exam = records[0]["exam"]
        cursor = c.execute(
            "INSERT INTO tests(title,exam_group,exam,duration,seed,blueprint,created_at) VALUES(?,?,?,?,?,?,?)",
            (title, "IIT-JEE", exam, duration, 0, "[]", now()),
        )
        for index, question in enumerate(records, 1):
            qid = insert_question(c, question)
            c.execute(
                "INSERT INTO test_questions(test_id,question_id,question_number,section,positive_marks,negative_marks,zero_marks,snapshot) VALUES(?,?,?,?,?,?,?,?)",
                (cursor.lastrowid, qid, index, question["section"], 4, negative_marks, 0, json.dumps({**question, "id": qid})),
            )
        return int(cursor.lastrowid)


def update_verification(question_id: int, status: str, reviewer: str) -> None:
    with connect() as c:
        row = c.execute("SELECT edit_history FROM questions WHERE id=?", (question_id,)).fetchone()
        history = json.loads(row[0] or "[]")
        history.append({"at": now(), "action": f"verification={status}", "by": reviewer})
        c.execute("UPDATE questions SET verification_status=?, edit_history=? WHERE id=?", (status, json.dumps(history), question_id))


def save_test(title: str, exam_group: str, exam: str, duration: int, seed: int, blueprint: list[dict[str, Any]], test_df: pd.DataFrame) -> int:
    with connect() as c:
        cur = c.execute("INSERT INTO tests(title,exam_group,exam,duration,seed,blueprint,created_at) VALUES(?,?,?,?,?,?,?)", (title,exam_group,exam,duration,seed,json.dumps(blueprint),now()))
        test_id = int(cur.lastrowid)
        for _, q in test_df.iterrows():
            snapshot = q.to_dict()
            c.execute("INSERT INTO test_questions(test_id,question_id,question_number,section,positive_marks,negative_marks,zero_marks,snapshot) VALUES(?,?,?,?,?,?,?,?)", (test_id,int(q['id']),int(q['question_number']),str(q['section']),float(q['positive_marks']),float(q['negative_marks']),float(q['zero_marks']),json.dumps(snapshot)))
        return test_id


def load_test(test_id: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with connect() as c:
        test = dict(c.execute("SELECT * FROM tests WHERE id=?", (test_id,)).fetchone())
        rows = c.execute("SELECT * FROM test_questions WHERE test_id=? ORDER BY question_number", (test_id,)).fetchall()
        questions=[]
        for r in rows:
            q=json.loads(r['snapshot']); q.update({"positive_marks":r['positive_marks'],"negative_marks":r['negative_marks'],"zero_marks":r['zero_marks'],"section":r['section'],"question_number":r['question_number']}); questions.append(q)
        return test, questions


def list_tests() -> list[dict[str, Any]]:
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM tests ORDER BY id DESC").fetchall()]


def create_attempt(test_id: int, student: str) -> int:
    with connect() as c:
        cur=c.execute("INSERT INTO attempts(test_id,student,started_at) VALUES(?,?,?)", (test_id,student,now()))
        return int(cur.lastrowid)


def load_attempt(attempt_id: int) -> dict[str, Any]:
    with connect() as c:
        row=dict(c.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone())
        row['answers']=json.loads(row['answers']); row['review_flags']=json.loads(row['review_flags']); return row


def save_attempt_state(attempt_id: int, answers: dict[int,str], flags: list[int]) -> None:
    with connect() as c:
        c.execute("UPDATE attempts SET answers=?,review_flags=? WHERE id=?", (json.dumps(answers),json.dumps(flags),attempt_id))


def submit_attempt(attempt_id: int, result: dict[str, Any]) -> None:
    serial={**result,"items":[i.__dict__ for i in result['items']]}
    with connect() as c:
        c.execute("UPDATE attempts SET status='SUBMITTED',submitted_at=?,score=?,maximum=?,result_json=? WHERE id=?", (now(),result['score'],result['maximum'],json.dumps(serial),attempt_id))


def attempts_df(student: str | None = None) -> pd.DataFrame:
    query="SELECT a.*,t.title,t.exam FROM attempts a JOIN tests t ON t.id=a.test_id"
    params=()
    if student:
        query += " WHERE a.student=?"; params=(student,)
    query += " ORDER BY a.id DESC"
    with connect() as c:
        return pd.read_sql_query(query,c,params=params)


def get_rating(student: str, topic: str) -> float:
    with connect() as c:
        row=c.execute("SELECT rating FROM topic_ratings WHERE student=? AND topic=?",(student,topic)).fetchone()
        return float(row[0]) if row else 1200.0


def set_rating(student: str, topic: str, rating: float) -> None:
    with connect() as c:
        c.execute("INSERT INTO topic_ratings(student,topic,rating,observations,updated_at) VALUES(?,?,?,1,?) ON CONFLICT(student,topic) DO UPDATE SET rating=excluded.rating,observations=topic_ratings.observations+1,updated_at=excluded.updated_at",(student,topic,rating,now()))


def ratings_df(student: str) -> pd.DataFrame:
    with connect() as c:
        return pd.read_sql_query("SELECT * FROM topic_ratings WHERE student=? ORDER BY rating",c,params=(student,))