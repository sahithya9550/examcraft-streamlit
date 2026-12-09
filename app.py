from __future__ import annotations

from pathlib import Path
import io
import json
import os
import time
from datetime import datetime, timedelta
from html import escape

import pandas as pd
import plotly.express as px
import streamlit as st
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from examcraft import db
from examcraft.imports import COLUMNS, parse_paper
from examcraft.engine import generate_test, score_attempt, update_elo

st.set_page_config(page_title="Rayudu ExamCraft", page_icon="🎯", layout="wide")

EXAMS = {
    "IIT-JEE": {"JEE Main": ["Mathematics", "Physics", "Chemistry"], "JEE Advanced": ["Mathematics", "Physics", "Chemistry"]},
    "NEET": {"NEET": ["Physics", "Chemistry", "Botany", "Zoology"]},
    "Olympiad": {"IMO": ["Mathematics"], "InMO": ["Mathematics"], "RMO": ["Mathematics"], "IOQM": ["Mathematics"], "Physics Olympiad": ["Physics"], "Chemistry Olympiad": ["Chemistry"]},
}
QUESTION_TYPES = ["Single Correct", "Multiple Correct", "Integer Type", "Numerical Type", "Comprehension Type", "Matching Type", "Matrix Matching Type"]
ROLES = ["Student", "Content Author", "Reviewer", "Institute Admin"]


def css() -> None:
    st.markdown("""
    <style>
      .stApp{background:#f6f8fc}.block-container{max-width:1500px;padding-top:1rem}
      [data-testid='stSidebar']{background:white;border-right:1px solid #e5e7eb}
      .hero{padding:1.4rem 1.6rem;border-radius:16px;background:linear-gradient(120deg,#13213c,#2549a8);color:white;margin-bottom:1rem}
      .hero h1{margin:0;color:white}.hero p{color:#dbe7ff;margin:.5rem 0 0}
      .card{background:white;border:1px solid #e5e7eb;border-radius:12px;padding:1rem}
      .qbox{background:white;border:1px solid #e5e7eb;border-radius:12px;padding:1rem;margin-bottom:.8rem}
      .pill{display:inline-block;background:#edf3ff;color:#244a9b;padding:.2rem .55rem;border-radius:999px;font-size:.78rem;font-weight:700;margin-right:.35rem}
      .palette button{min-height:2.3rem}.small{font-size:.82rem;color:#667085}
    </style>
    """, unsafe_allow_html=True)


def init() -> None:
    db.init_db()
    if os.getenv("EXAMCRAFT_DEMO") == "1" and not db.list_tests():
        bank = db.questions_df()
        bank = bank[bank.exam == "JEE Main"]
        blueprint = default_blueprint(["Mathematics", "Physics", "Chemistry"])
        blueprint["Questions"] = 1
        blueprint.loc[blueprint.Subject == "Physics", "Question Type"] = "Numerical Type"
        questions, shortages = generate_test(bank, blueprint, 42)
        if not shortages:
            db.save_test("JEE Main starter practice", "IIT-JEE", "JEE Main", 15, 42,
                         blueprint.to_dict("records"), questions)

    defaults = {"student": "Demo Student", "role": "Student", "active_test_id": None, "attempt_id": None, "current_q": 0, "blueprint": pd.DataFrame(), "generated_preview": pd.DataFrame(), "shortages": []}
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def question_options(q: dict) -> dict[str, str]:
    return {k: str(q.get(f"option_{k.lower()}", "")) for k in "ABCD" if str(q.get(f"option_{k.lower()}", "")).strip()}


def pdf_bytes(questions: list[dict], title: str, answers: bool) -> bytes:
    out = io.BytesIO(); styles = getSampleStyleSheet(); story = [Paragraph(escape(title), styles["Title"]), Spacer(1, 14)]
    for q in questions:
        story.append(Paragraph(f"<b>Q{q['question_number']}. {escape(str(q['question']))}</b>", styles["BodyText"]))
        for label, value in question_options(q).items(): story.append(Paragraph(f"{label}. {escape(value)}", styles["BodyText"]))
        if answers:
            story.append(Paragraph(f"<b>Answer:</b> {escape(str(q['correct_answer']))}", styles["BodyText"]))
            story.append(Paragraph(f"<b>Explanation:</b> {escape(str(q.get('explanation','')))}", styles["BodyText"]))
        story.append(Spacer(1, 10))
    SimpleDocTemplate(out, pagesize=A4).build(story); return out.getvalue()


def docx_bytes(questions: list[dict], title: str, answers: bool) -> bytes:
    out = io.BytesIO(); doc = Document(); doc.add_heading(title, 0); doc.add_paragraph(datetime.now().strftime("%B %d, %Y"))
    for q in questions:
        doc.add_heading(f"Q{q['question_number']}. {q['question']}", level=2)
        for label, value in question_options(q).items(): doc.add_paragraph(f"{label}. {value}")
        if answers:
            doc.add_paragraph(f"Answer: {q['correct_answer']}"); doc.add_paragraph(f"Explanation: {q.get('explanation','')}")
    doc.save(out); return out.getvalue()


def home() -> None:
    bank = db.questions_df(); attempts = db.attempts_df(st.session_state.student)
    st.markdown('<section class="pf-hero"><div><strong>Rayudu ExamCraft</strong><h1>Build your next practice exam</h1><p>Set a paper blueprint, take the exam, and review the topics you need to revisit.</p></div><span class="pf-art blueprint" aria-hidden="true"></span></section>', unsafe_allow_html=True)
    a,b,c,d = st.columns(4); a.metric("Questions", len(bank)); b.metric("Verified", int((bank.verification_status=="Verified").sum())); c.metric("Generated tests", len(db.list_tests())); d.metric("Completed attempts", int((attempts.status=="SUBMITTED").sum()) if not attempts.empty else 0)
    st.subheader("What this build includes")
    st.write("Persistent SQLite storage, custom blueprints, bank-availability checks, reproducible generation, autosaved attempts, reusable scoring, adaptive topic ratings, analytics, wrong-answer tutoring, exports, and role-based author/reviewer workflows.")


def question_bank() -> None:
    st.title("Question Bank")
    bank = db.questions_df()
    f1,f2,f3,f4 = st.columns(4)
    group = f1.selectbox("Exam group", ["All"]+list(EXAMS))
    subject = f2.selectbox("Subject", ["All"]+sorted(bank.subject.unique().tolist()))
    qtype = f3.selectbox("Question type", ["All"]+QUESTION_TYPES)
    status = f4.selectbox("Verification", ["All","Draft","Pending","Verified","Rejected"])
    view=bank.copy()
    if group!="All": view=view[view.exam_group==group]
    if subject!="All": view=view[view.subject==subject]
    if qtype!="All": view=view[view.question_type==qtype]
    if status!="All": view=view[view.verification_status==status]
    st.dataframe(view[["id","exam","subject","unit","chapter","topic","question_type","difficulty","verification_status","ai_generated","question"]], use_container_width=True, hide_index=True)
    st.download_button("Download bank CSV", bank.to_csv(index=False).encode(), "question_bank.csv", "text/csv")


def default_blueprint(subjects: list[str]) -> pd.DataFrame:
    return pd.DataFrame([{"Subject":s,"Section":"Section A","Question Type":"Single Correct","Difficulty":"Any","Questions":2,"Positive Marks":4.0,"Negative Marks":-1.0,"Zero Marks":0.0} for s in subjects])


def create_test() -> None:
    st.title("Custom Paper Generator")
    c1,c2,c3,c4 = st.columns(4)
    group=c1.selectbox("Exam group", list(EXAMS)); exam=c2.selectbox("Exam", list(EXAMS[group])); subjects=c3.multiselect("Subjects", EXAMS[group][exam], default=EXAMS[group][exam]); duration=c4.number_input("Duration (minutes)",30,360,180,5)
    title=st.text_input("Test title", f"{exam} Custom Test"); seed=st.number_input("Random seed",1,999999,42)
    if st.session_state.blueprint.empty or set(st.session_state.blueprint.get("Subject",[])) != set(subjects): st.session_state.blueprint=default_blueprint(subjects)
    st.caption("Add rows for multiple sections or question types. The same pure scoring rules are stored with every generated question.")
    st.session_state.blueprint=st.data_editor(st.session_state.blueprint,num_rows="dynamic",use_container_width=True,hide_index=True,column_config={
        "Subject":st.column_config.SelectboxColumn(options=subjects,required=True),"Section":st.column_config.TextColumn(required=True),"Question Type":st.column_config.SelectboxColumn(options=QUESTION_TYPES,required=True),"Difficulty":st.column_config.SelectboxColumn(options=["Any","Easy","Medium","Hard"]),"Questions":st.column_config.NumberColumn(min_value=1,step=1),"Positive Marks":st.column_config.NumberColumn(step=.5),"Negative Marks":st.column_config.NumberColumn(step=.25),"Zero Marks":st.column_config.NumberColumn(step=.5)})
    bank=db.questions_df(); bank=bank[(bank.exam_group==group)&(bank.exam==exam)&(bank.verification_status=="Verified")]
    if st.button("Check availability and preview",type="primary"):
        preview,shortages=generate_test(bank,st.session_state.blueprint,int(seed)); st.session_state.generated_preview=preview; st.session_state.shortages=shortages
    if st.session_state.shortages:
        st.warning("\n".join(st.session_state.shortages))
    preview=st.session_state.generated_preview
    if not preview.empty:
        st.subheader("Generated preview")
        st.dataframe(preview[["question_number","subject","section","question_type","difficulty","question"]],use_container_width=True,hide_index=True)
        if st.button("Confirm and save test",type="primary"):
            test_id=db.save_test(title,group,exam,int(duration),int(seed),st.session_state.blueprint.to_dict("records"),preview); st.session_state.active_test_id=test_id; st.session_state.attempt_id=None; st.success(f"Saved test #{test_id}. Open Exam Mode to begin.")


def render_answer_widget(q: dict, existing: str) -> str:
    opts=question_options(q); key=f"ans_{st.session_state.attempt_id}_{q['id']}"
    if q["question_type"]=="Multiple Correct" and opts:
        defaults=[f"{x}. {opts[x]}" for x in existing.split(",") if x in opts]
        picked=st.multiselect("Select all correct options",[f"{k}. {v}" for k,v in opts.items()],default=defaults,key=key)
        return ",".join(sorted(x.split(".",1)[0] for x in picked))
    if opts:
        labels=["Not answered"]+[f"{k}. {v}" for k,v in opts.items()]; idx=0
        for i,x in enumerate(labels):
            if existing and x.startswith(existing+"."): idx=i
        picked=st.radio("Choose one",labels,index=idx,key=key); return "" if picked=="Not answered" else picked.split(".",1)[0]
    return st.text_input("Enter answer",value=existing,key=key).strip()


@st.fragment(run_every="1s")
def exam_clock(deadline: datetime) -> None:
    remaining = max(0, int((deadline - datetime.now().astimezone()).total_seconds()))
    if datetime.now().astimezone() >= deadline:
        st.rerun()
    hours, remainder = divmod(remaining, 3600)
    minutes, seconds = divmod(remainder, 60)
    st.metric("Time remaining", f"{hours:02d}:{minutes:02d}:{seconds:02d}")


def import_paper() -> None:
    st.markdown(
        '<section class="pf-hero"><div><strong>Import JEE Papers</strong>'
        '<h1>Build a practice test from your paper</h1>'
        '<p>Load a reviewed answer key, organize questions into sections, and launch a timed attempt.</p>'
        '</div><span class="pf-art blueprint" aria-hidden="true"></span></section>',
        unsafe_allow_html=True,
    )
    one, two = st.columns(2)
    one.link_button("JEE Main official resources", "https://jeemain.nta.nic.in/")
    two.link_button("JEE Advanced past papers", "https://jeeadv.ac.in/archive.html")
    st.write("Download a paper and its answer key from an official source, then put the questions in the template. Teachers and students can also use their own materials.")
    template = pd.DataFrame([["Physics", "Motion", "At 4 m/s for 3 s, how far does an object travel in meters?", "", "", "", "", "12", "Distance = speed × time.", "Easy", "Physics"]], columns=COLUMNS)
    st.download_button("Download CSV template", template.to_csv(index=False), "jee-paper-template.csv", "text/csv")
    with st.expander("Use a PDF as a source"):
        pdf = st.file_uploader("Optional source PDF", type=["pdf"], key="paper_source_pdf")
        if pdf and pdf.size <= 4 * 1024 * 1024:
            if st.button("Read source PDF"):
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(io.BytesIO(pdf.getvalue()))
                    excerpts = []
                    for page in reader.pages[:8]:
                        excerpts.append((page.extract_text() or "")[:4000])
                    st.text_area("Source text for transcription", "\n\n".join(excerpts), height=240)
                    if not any(excerpts):
                        st.info("This PDF may be scanned. Enter questions and keys in the CSV template.")
                except Exception:
                    st.error("The PDF could not be read. Try an unlocked, text-based copy.")
        elif pdf:
            st.error("The source PDF must be 4 MB or smaller.")

    upload = st.file_uploader("Upload a question paper with answer keys", type=["csv", "xlsx"])
    title = st.text_input("Practice test name", "Imported JEE practice")
    exam = st.selectbox("Exam", ["JEE Main", "JEE Advanced"], key="import_exam")
    duration = st.number_input("Time limit in minutes", min_value=5, max_value=360, value=30)
    marking = st.selectbox("Practice scoring", ["+4 correct, −1 incorrect", "+4 correct, 0 incorrect"])
    source = st.text_input("Source or attribution", max_chars=300)
    if upload:
        try:
            records = parse_paper(upload.getvalue(), upload.name, exam, source or upload.name)
        except Exception as error:
            st.error(f"Could not preview the paper. {error}")
            return
        st.dataframe([{k: q[k] for k in ("section", "subject", "topic", "question_type", "difficulty")} for q in records], hide_index=True)
        checked = st.checkbox("I checked the answer keys and explanations before using this paper.")
        if st.button("Save as timed practice test", type="primary", disabled=not checked):
            if not title.strip():
                st.error("Enter a test name.")
                return
            test_id = db.import_practice_test(title.strip(), int(duration), records, -1 if "−1" in marking else 0)
            st.session_state.active_test_id = test_id
            st.session_state.attempt_id = None
            question_label = "question" if len(records) == 1 else "questions"
            st.success(f"Saved {len(records)} {question_label}. Open Exam Mode and select the imported test.")


def exam_mode() -> None:
    st.title("Exam Mode")
    tests=db.list_tests()
    if not tests: st.info("Create a test first."); return
    labels={f"#{t['id']} — {t['title']}":t['id'] for t in tests}; selected=st.selectbox("Select test",list(labels)); test_id=labels[selected]
    if st.session_state.attempt_id is None or st.session_state.active_test_id!=test_id:
        if st.button("Start new attempt",type="primary"):
            st.session_state.active_test_id=test_id; st.session_state.attempt_id=db.create_attempt(test_id,st.session_state.student); st.session_state.current_q=0; st.rerun()
        return
    test,questions=db.load_test(test_id); attempt=db.load_attempt(st.session_state.attempt_id)
    if attempt["status"]=="SUBMITTED": st.success("This attempt is submitted. Open Analytics for results."); return
    answers={int(k):v for k,v in attempt["answers"].items()}; flags=set(int(x) for x in attempt["review_flags"])
    deadline = datetime.fromisoformat(attempt["started_at"]) + timedelta(minutes=int(test["duration"]))
    remaining = deadline > datetime.now().astimezone()
    if remaining:
        exam_clock(deadline)
    section = st.columns(3)
    section[0].metric("Answered", sum(bool(value) for value in answers.values()))
    section[1].metric("Marked for review", len(flags))
    section[2].metric("Unanswered", len(questions) - sum(bool(value) for value in answers.values()))
    with st.expander("Review by section"):
        for section_name in dict.fromkeys(question["section"] for question in questions):
            subset = [question for question in questions if question["section"] == section_name]
            answered = sum(bool(answers.get(int(question["id"]))) for question in subset)
            flagged = sum(int(question["id"]) in flags for question in subset)
            st.write(f"{section_name} · {answered}/{len(subset)} answered · {flagged} flagged")
    qidx=max(0,min(st.session_state.current_q,len(questions)-1)); q=questions[qidx]
    left, right = st.columns([4, 1])
    with left:
        st.markdown(f"<div class='qbox'><h3>Question {qidx+1} of {len(questions)}</h3><p>{escape(str(q['question']))}</p></div>", unsafe_allow_html=True)
        qid = int(q["id"])
        previous = answers.get(qid, "")
        if remaining:
            new_answer = render_answer_widget(q, previous)
            if new_answer != previous:
                answers[qid] = new_answer
                db.save_attempt_state(attempt["id"], answers, sorted(flags))
        else:
            st.info("The time limit has ended. Scoring the saved answers.")
    with right:
        st.caption("Question palette")
        cols=st.columns(5)
        for i,item in enumerate(questions):
            marker="✓" if int(item['id']) in answers and answers[int(item['id'])] else ("★" if int(item['id']) in flags else str(i+1))
            if cols[i%5].button(marker,key=f"pal_{i}"): st.session_state.current_q=i; st.rerun()
    with left:
        a,b,c,d=st.columns(4)
        if a.button("Previous",disabled=qidx==0): db.save_attempt_state(attempt['id'],answers,list(flags)); st.session_state.current_q-=1; st.rerun()
        if b.button("Mark / unmark review"):
            qid=int(q['id']); flags.remove(qid) if qid in flags else flags.add(qid); db.save_attempt_state(attempt['id'],answers,list(flags)); st.rerun()
        if c.button("Save & next",type="primary",disabled=qidx==len(questions)-1): db.save_attempt_state(attempt['id'],answers,list(flags)); st.session_state.current_q+=1; st.rerun()
        if d.button("Submit test") or remaining==0:
            db.save_attempt_state(attempt['id'],answers,list(flags)); result=score_attempt(questions,answers); db.submit_attempt(attempt['id'],result)
            for item,qrow in zip(result['items'],questions):
                topic=qrow.get('topic') or qrow.get('chapter') or qrow.get('subject'); current=db.get_rating(st.session_state.student,topic); db.set_rating(st.session_state.student,topic,update_elo(current,qrow.get('difficulty','Medium'),item.status=='Correct'))
            st.success(f"Submitted. Score: {result['score']} / {result['maximum']}"); st.rerun()


def analytics() -> None:
    st.title("Analytics & Adaptive Practice")
    attempts=db.attempts_df(st.session_state.student); submitted=attempts[attempts.status=="SUBMITTED"] if not attempts.empty else attempts
    if submitted.empty: st.info("Complete a test to see analytics."); return
    st.dataframe(submitted[["id","title","exam","score","maximum","submitted_at"]],use_container_width=True,hide_index=True)
    selected=st.selectbox("Review attempt",submitted.id.tolist()); row=submitted[submitted.id==selected].iloc[0]; result=json.loads(row.result_json); test,questions=db.load_test(int(row.test_id)); item_map={int(i['question_id']):i for i in result['items']}
    records=[]
    for q in questions:
        item=item_map[int(q['id'])]; records.append({"Subject":q['subject'],"Topic":q.get('topic') or q.get('chapter'),"Question Type":q['question_type'],"Difficulty":q['difficulty'],"Status":item['status'],"Marks":item['marks']})
    rdf=pd.DataFrame(records); a,b,c,d=st.columns(4); a.metric("Score",f"{result['score']} / {result['maximum']}"); b.metric("Correct",result['correct']); c.metric("Incorrect",result['incorrect']); d.metric("Unanswered",result['unanswered'])
    summary=rdf.assign(Correct=(rdf.Status=="Correct").astype(int)).groupby(["Subject","Topic"],as_index=False).agg(Accuracy=("Correct","mean"),Questions=("Correct","size"))
    st.plotly_chart(px.bar(summary,x="Topic",y="Accuracy",color="Subject",range_y=[0,1],title="Topic accuracy"),use_container_width=True)
    ratings=db.ratings_df(st.session_state.student)
    if not ratings.empty:
        st.subheader("Adaptive topic rating"); st.dataframe(ratings,use_container_width=True,hide_index=True)
        weak=ratings.head(3).topic.tolist(); st.info("Suggested study plan: revise " + ", ".join(weak) + ", then take a 10-question adaptive practice set around your current rating.")
    subject_summary = rdf.assign(Correct=rdf.Status.eq("Correct"), Missed=rdf.Status.ne("Correct")).groupby("Subject", as_index=False).agg(
        Questions=("Correct", "size"), Correct=("Correct", "sum"), To_review=("Missed", "sum")
    )
    st.subheader("Subject performance")
    st.dataframe(subject_summary, hide_index=True)
    st.subheader("Mistakes and revision notes")
    notes = [f"{test['title']} — revision notes"]
    for q in questions:
        item = item_map[int(q["id"])]
        if item["status"] == "Correct":
            continue
        status = "Unanswered" if not item["user_answer"] else "Incorrect answer"
        if q["question_type"] == "Multiple Correct" and item["user_answer"]:
            given = set(item["user_answer"].split(","))
            key = set(item["correct_answer"].split(","))
            missing, extra = sorted(key - given), sorted(given - key)
            status = f"Missing choices: {', '.join(missing) or 'none'} · Extra choices: {', '.join(extra) or 'none'}"
        explanation = q.get("explanation") or "No checked explanation is attached. Review the source before retrying."
        topic = q.get("topic") or q.get("chapter") or q["subject"]
        with st.expander(f"{topic} · {status}"):
            st.write(q["question"])
            st.write(f"Your answer: {item['user_answer'] or '—'} | Key: {item['correct_answer']}")
            st.write(explanation)
        notes.append(f"\n{q['subject']} / {topic} — {status}\n{q['question']}\nAnswer: {item['user_answer'] or '—'} | Key: {item['correct_answer']}\n{explanation}")
    if len(notes) > 1:
        st.download_button("Download revision notes", "\n".join(notes), "examcraft-revision.txt", "text/plain")
    else:
        st.success("All answers matched the key for this attempt.")


def authoring() -> None:
    st.title("Content Authoring & Verification")
    if st.session_state.role in {"Content Author","Institute Admin"}:
        with st.form("addq"):
            c1,c2,c3=st.columns(3); group=c1.selectbox("Exam group",list(EXAMS)); exam=c2.selectbox("Exam",list(EXAMS[group])); subject=c3.selectbox("Subject",EXAMS[group][exam])
            unit=st.text_input("Unit"); chapter=st.text_input("Chapter"); topic=st.text_input("Topic"); qtype=st.selectbox("Question type",QUESTION_TYPES); difficulty=st.selectbox("Difficulty",["Easy","Medium","Hard"])
            question=st.text_area("Question"); opts=[st.text_input(f"Option {x}") for x in "ABCD"]; answer=st.text_input("Correct answer"); explanation=st.text_area("Verified solution / explanation"); source=st.text_input("Source", "Author upload")
            if st.form_submit_button("Save as pending review",type="primary"):
                if not question.strip() or not answer.strip(): st.error("Question and correct answer are required.")
                else:
                    qid=db.add_question({"exam_group":group,"exam":exam,"subject":subject,"unit":unit,"chapter":chapter,"topic":topic,"question_type":qtype,"question":question,"option_a":opts[0],"option_b":opts[1],"option_c":opts[2],"option_d":opts[3],"correct_answer":answer,"explanation":explanation,"difficulty":difficulty,"avg_solve_time":90,"historical_accuracy":0.5,"source":source,"verification_status":"Pending","ai_generated":0}); st.success(f"Question #{qid} submitted for review.")
    if st.session_state.role in {"Reviewer","Institute Admin"}:
        pending=db.questions_df(); pending=pending[pending.verification_status=="Pending"]
        st.subheader("Review queue")
        if pending.empty: st.info("No pending questions.")
        else:
            qid=st.selectbox("Question",pending.id.tolist(),format_func=lambda x:f"#{x} — {pending[pending.id==x].iloc[0].question[:80]}"); q=pending[pending.id==qid].iloc[0]; st.write(q.question); st.write("Answer:",q.correct_answer); st.write("Explanation:",q.explanation)
            a,b=st.columns(2)
            if a.button("Approve",type="primary"): db.update_verification(int(qid),"Verified",st.session_state.student); st.rerun()
            if b.button("Reject"): db.update_verification(int(qid),"Rejected",st.session_state.student); st.rerun()


def downloads() -> None:
    st.title("Downloads")
    tests=db.list_tests()
    if not tests: st.info("Create a test first."); return
    labels={f"#{t['id']} — {t['title']}":t['id'] for t in tests}; selected=st.selectbox("Test",list(labels)); test,questions=db.load_test(labels[selected])
    a,b,c,d=st.columns(4)
    a.download_button("Question PDF",pdf_bytes(questions,test['title'],False),"question_paper.pdf","application/pdf")
    b.download_button("Answer PDF",pdf_bytes(questions,test['title']+" Answer Key",True),"answer_key.pdf","application/pdf")
    c.download_button("Question DOCX",docx_bytes(questions,test['title'],False),"question_paper.docx","application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    d.download_button("JSON",json.dumps({"test":test,"questions":questions},indent=2,default=str),"test.json","application/json")


def main() -> None:
    css()
    stylesheet = Path(__file__).with_name("portfolio.css").read_text()
    st.markdown(f"<style>{stylesheet}</style>", unsafe_allow_html=True)
    init()
    st.sidebar.markdown("## Rayudu ExamCraft")
    if os.getenv("EXAMCRAFT_DEMO") == "1":
        st.sidebar.caption("Public demo · sample questions and session-only progress")
    else:
        st.session_state.student = st.sidebar.text_input("Student / user name", st.session_state.student)
    st.session_state.role=st.sidebar.selectbox("Role",ROLES,index=ROLES.index(st.session_state.role))
    pages=["Home","Import JEE papers","Question Bank","Create Test","Exam Mode","Analytics","Downloads"]
    if st.session_state.role!="Student": pages.append("Authoring")
    page=st.sidebar.radio("Navigation",pages)
    {"Home":home,"Import JEE papers":import_paper,"Question Bank":question_bank,"Create Test":create_test,"Exam Mode":exam_mode,"Analytics":analytics,"Downloads":downloads,"Authoring":authoring}[page]()

if __name__ == "__main__": main()