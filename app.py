import os
import random
import sqlite3
import hashlib
import time
from datetime import date, datetime
from typing import Optional

import streamlit as st
import plotly.express as px
from groq import Groq
from dotenv import load_dotenv

# ------------------------------------------------------------
# SpeakBloom AI - English learning platform
# All application logic is intentionally kept in this one file.
# ------------------------------------------------------------

load_dotenv()

st.set_page_config(
    page_title="SpeakBloom AI",
    page_icon="🌸",
    layout="wide",
    initial_sidebar_state="expanded",
)

PINK = "#D96F98"
DARK_PINK = "#B84E79"
PALE_PINK = "#FFF1F6"

st.markdown(
    f"""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap');
      html, body, [class*="css"] {{ font-family: 'DM Sans', sans-serif; }}
      .stApp {{ background: linear-gradient(145deg, #fff9fb 0%, #fff1f6 48%, #fffafd 100%); }}
      [data-testid="stSidebar"] {{ background: #fff0f5; border-right: 1px solid #f4d5e1; }}
      h1, h2, h3 {{ color: #71364f; }}
      .hero {{
        padding: 2rem 2.2rem; border-radius: 25px;
        background: linear-gradient(120deg, #f9dce8, #fff0f5 58%, #f4e8fb);
        border: 1px solid #f1d2df; margin-bottom: 1rem;
      }}
      .hero h1 {{ font-family: 'Playfair Display', serif; font-size: 2.65rem; margin: 0; color: #873d5d; }}
      .hero p {{ color: #80566a; font-size: 1.05rem; margin: .45rem 0 0; }}
      .soft-card {{
        background: rgba(255,255,255,.88); border: 1px solid #f2d7e2;
        border-radius: 18px; padding: 1.1rem; margin-bottom: .7rem;
        box-shadow: 0 5px 18px rgba(160, 83, 116, .055);
      }}
      .eyebrow {{ color: #b45b7e; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; font-size: .75rem; }}
      .muted {{ color: #806777; }}
      div.stButton > button {{
        border-radius: 12px; border: 1px solid #e9b8cb;
        background: #d96f98; color: white; font-weight: 650;
        padding: .55rem 1rem;
      }}
      div.stButton > button:hover {{ background: #b84e79; border-color: #b84e79; color: white; }}
      .stTextInput input, .stTextArea textarea, .stSelectbox div[data-baseweb="select"] {{
        border-radius: 12px !important;
      }}
      [data-testid="stMetric"] {{
        background: white; border: 1px solid #f2d7e2; padding: 13px 15px;
        border-radius: 16px;
      }}
      .pill {{ display:inline-block; background:#fce2ec; color:#994765; padding:5px 10px; border-radius:30px; font-size:.8rem; margin:2px; }}
      footer {{ visibility: hidden; }}
    </style>
    """,
    unsafe_allow_html=True,
)



# ---------------------- SpeakBloom AI upgrade ----------------------

DEFAULT_GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3")
GROQ_FAST_WHISPER_MODEL = os.getenv("GROQ_FAST_WHISPER_MODEL", "whisper-large-v3-turbo")
DB_PATH = os.getenv("SPEAKBLOOM_DB_PATH", "speakbloom.db")

LANGUAGES = ["English", "Urdu", "Roman Urdu", "Hinglish", "Arabic"]
EXPLANATION_LANGUAGES = ["English", "Urdu", "Roman Urdu", "Hinglish"]
LEVELS = ["Beginner (A1–A2)", "Intermediate (B1–B2)", "Advanced (C1–C2)"]
LEARNING_GOALS = [
    "Speaking confidence", "Grammar improvement", "Vocabulary improvement",
    "Sentence formation", "Everyday conversations", "Interview preparation",
    "Professional communication"
]
TRANSLATION_DIRECTIONS = [
    "English → Urdu", "Urdu → English", "English → Roman Urdu",
    "Roman Urdu → English", "Urdu → Roman Urdu", "Roman Urdu → Urdu",
    "Hinglish → English", "English → Hinglish", "Arabic → English",
    "English → Arabic", "Arabic → Urdu", "Urdu → Arabic"
]
VOICE_EXERCISES = [
    "Read and Speak", "Answer a Question", "Describe a Situation",
    "Self Introduction", "Interview Practice", "Free Speaking Practice"
]

def db_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS saved_vocabulary (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        word TEXT NOT NULL,
        meaning TEXT,
        example TEXT,
        explanation_language TEXT,
        created_at TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS practice_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_type TEXT NOT NULL,
        target_language TEXT,
        user_text TEXT,
        feedback TEXT,
        created_at TEXT NOT NULL
    )""")
    conn.commit()
    return conn

def save_practice(session_type, target_language, user_text, feedback):
    try:
        with db_connection() as conn:
            conn.execute(
                "INSERT INTO practice_sessions(session_type,target_language,user_text,feedback,created_at) VALUES(?,?,?,?,?)",
                (session_type, target_language, user_text, feedback, datetime.now().isoformat(timespec="seconds"))
            )
    except Exception as exc:
        st.warning(f"Your result is visible, but could not be saved to local history: {exc}")

def save_word(word, meaning, example, explanation_language):
    with db_connection() as conn:
        exists = conn.execute(
            "SELECT 1 FROM saved_vocabulary WHERE lower(word)=lower(?)", (word.strip(),)
        ).fetchone()
        if exists:
            return False
        conn.execute(
            "INSERT INTO saved_vocabulary(word,meaning,example,explanation_language,created_at) VALUES(?,?,?,?,?)",
            (word.strip(), meaning, example, explanation_language, datetime.now().isoformat(timespec="seconds"))
        )
    return True

def get_saved_words():
    with db_connection() as conn:
        return conn.execute(
            "SELECT word,meaning,example,created_at FROM saved_vocabulary ORDER BY id DESC"
        ).fetchall()

def get_saved_sessions(limit=100):
    with db_connection() as conn:
        return conn.execute(
            "SELECT session_type,target_language,user_text,feedback,created_at FROM practice_sessions ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()

def selected_explanation_language():
    return st.session_state.get("explanation_language", "Roman Urdu")

def learner_system_prompt():
    target = st.session_state.get("target_language", "English")
    level = st.session_state.get("learner_level", LEVELS[0])
    explanation = selected_explanation_language()
    return f"""You are SpeakBloom AI, a patient multilingual language tutor.
The learner's target language is {target}; level is {level}; preferred explanation language is {explanation}.
Support English, Urdu script, Roman Urdu, Hinglish and Arabic. Do not confuse Roman Urdu/Hinglish with standard English.
Use age-appropriate, respectful educational content. Be encouraging and concise.
Correct important errors without shaming the learner. Ask only one question at a time.
Never claim to measure accent accuracy, pronunciation scores, official CEFR certification or exact fluency."""

def call_groq_chat(messages, temperature=0.4, max_tokens=1400):
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("Groq API key nahi mili. .env ya Streamlit Cloud Secrets mein GROQ_API_KEY set karein.")
    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=model, messages=messages, temperature=temperature, max_tokens=max_tokens
    )
    return response.choices[0].message.content or "I couldn't prepare a response. Please try again."

def friendly_groq_error(exc):
    message = str(exc)
    lower = message.lower()
    if "401" in lower or "authentication" in lower or "invalid api key" in lower:
        return "Groq authentication failed. Check that your GROQ_API_KEY is correct and active."
    if "429" in lower or "rate_limit" in lower or "rate limit" in lower:
        return "Groq rate limit reached. Please wait a little and try again."
    if "model" in lower and ("decommission" in lower or "not found" in lower or "unsupported" in lower):
        return "The selected Groq model is unavailable. Check GROQ_MODEL in your environment settings."
    if "connection" in lower or "timeout" in lower or "network" in lower:
        return "Network connection problem. Check your internet connection and retry."
    return f"Groq request failed: {message[:450]}"

def explain_language_name(language):
    return {
        "English": "English",
        "Urdu": "Urdu written in Urdu script",
        "Roman Urdu": "Roman Urdu written with Latin characters",
        "Hinglish": "natural Hindi/Urdu-English mix written in Latin characters",
        "Arabic": "Arabic"
    }.get(language, language)

def transcribe_audio(audio_bytes, filename="speech.wav", fast=False):
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("Groq API key nahi mili. Configure GROQ_API_KEY first.")
    if not audio_bytes:
        raise ValueError("Recording empty hai. Please record your response again.")
    if len(audio_bytes) > 20 * 1024 * 1024:
        raise ValueError("Recording is too large (over 20 MB). Please make a shorter recording.")
    model = os.getenv(
        "GROQ_FAST_WHISPER_MODEL" if fast else "GROQ_WHISPER_MODEL",
        GROQ_FAST_WHISPER_MODEL if fast else GROQ_WHISPER_MODEL
    )
    client = Groq(api_key=api_key)
    result = client.audio.transcriptions.create(
        file=(filename, audio_bytes),
        model=model,
        response_format="text"
    )
    if isinstance(result, str):
        return result.strip()
    return (getattr(result, "text", "") or "").strip()

def render_feedback_prompt(text, task="Review this learner response"):
    return f"""{task}
Learner target language: {st.session_state.get('target_language', 'English')}
Learner level: {st.session_state.get('learner_level', LEVELS[0])}
Explanation language: {selected_explanation_language()}
Learner's response:
{text}

Give the feedback in this order:
1. Corrected sentence or response.
2. Important grammar mistakes and why they are mistakes.
3. Better, natural expression.
4. Two useful vocabulary items with meanings in Urdu and Roman Urdu.
5. One short speaking or writing recommendation.
Be supportive, accurate and beginner-friendly. If the response is already correct, say so and suggest a natural alternative.
Do not invent a pronunciation score."""

def render_new_page_header(title, subtitle):
    st.markdown(f"## {title}")
    st.caption(subtitle)


# --------------------------- Data ---------------------------

TENSES = {
    "Present Simple": {
        "use": "Habits, routines, facts, and repeated actions.",
        "positive": "Subject + base verb (add s/es with he/she/it)",
        "negative": "Subject + do/does + not + base verb",
        "question": "Do/Does + subject + base verb?",
        "examples": [
            ("I study English every day.", "Main roz English parhti/parhta hoon."),
            ("She works at a university.", "Woh university mein kaam karti hai."),
        ],
        "clue": "usually, always, every day, often",
    },
    "Present Continuous": {
        "use": "An action happening now or around the present time.",
        "positive": "Subject + am/is/are + verb-ing",
        "negative": "Subject + am/is/are + not + verb-ing",
        "question": "Am/Is/Are + subject + verb-ing?",
        "examples": [
            ("I am learning English.", "Main English seekh rahi/raha hoon."),
            ("They are preparing for an exam.", "Woh exam ki tayari kar rahe hain."),
        ],
        "clue": "now, right now, at the moment",
    },
    "Present Perfect": {
        "use": "A past action connected to the present, or an experience.",
        "positive": "Subject + has/have + past participle (V3)",
        "negative": "Subject + has/have + not + V3",
        "question": "Has/Have + subject + V3?",
        "examples": [
            ("I have finished my assignment.", "Main apna assignment complete kar chuki/chuka hoon."),
            ("She has visited Lahore.", "Woh Lahore ja chuki hai."),
        ],
        "clue": "already, just, yet, ever, never",
    },
    "Present Perfect Continuous": {
        "use": "An action that started in the past and is still continuing.",
        "positive": "Subject + has/have + been + verb-ing + since/for",
        "negative": "Subject + has/have + not + been + verb-ing",
        "question": "Has/Have + subject + been + verb-ing?",
        "examples": [
            ("I have been studying for two hours.", "Main do ghanton se parh rahi/raha hoon."),
            ("He has been working since morning.", "Woh subah se kaam kar raha hai."),
        ],
        "clue": "since, for, all day",
    },
    "Past Simple": {
        "use": "A completed action in the past.",
        "positive": "Subject + past form of verb (V2)",
        "negative": "Subject + did not + base verb",
        "question": "Did + subject + base verb?",
        "examples": [
            ("I visited my aunt yesterday.", "Main kal apni aunt ke ghar gayi/gaya thi/tha."),
            ("We watched a movie.", "Humne movie dekhi."),
        ],
        "clue": "yesterday, last week, ago",
    },
    "Past Continuous": {
        "use": "An action that was in progress at a particular time in the past.",
        "positive": "Subject + was/were + verb-ing",
        "negative": "Subject + was/were + not + verb-ing",
        "question": "Was/Were + subject + verb-ing?",
        "examples": [
            ("I was reading at 8 pm.", "Main raat 8 baje parh rahi/raha thi/tha."),
            ("They were playing outside.", "Woh bahar khel rahe thay."),
        ],
        "clue": "while, when, at that time",
    },
    "Past Perfect": {
        "use": "An action completed before another past action.",
        "positive": "Subject + had + V3",
        "negative": "Subject + had not + V3",
        "question": "Had + subject + V3?",
        "examples": [
            ("I had eaten before the class started.", "Class shuru hone se pehle main kha chuki/chuka thi/tha."),
            ("She had left when I arrived.", "Mere pohanchne tak woh ja chuki thi."),
        ],
        "clue": "before, after, by the time",
    },
    "Past Perfect Continuous": {
        "use": "An action that continued for a period before another past event.",
        "positive": "Subject + had been + verb-ing + since/for",
        "negative": "Subject + had not been + verb-ing",
        "question": "Had + subject + been + verb-ing?",
        "examples": [
            ("I had been waiting for an hour.", "Main ek ghante se intezar kar rahi/raha thi/tha."),
            ("He had been studying since morning.", "Woh subah se parh raha tha."),
        ],
        "clue": "for, since, before",
    },
    "Future Simple": {
        "use": "Predictions, promises, and future decisions.",
        "positive": "Subject + will + base verb",
        "negative": "Subject + will not + base verb",
        "question": "Will + subject + base verb?",
        "examples": [
            ("I will practice tomorrow.", "Main kal practice karungi/karunga."),
            ("They will join the meeting.", "Woh meeting join karenge."),
        ],
        "clue": "tomorrow, next week, soon",
    },
    "Future Continuous": {
        "use": "An action that will be in progress at a future time.",
        "positive": "Subject + will be + verb-ing",
        "negative": "Subject + will not be + verb-ing",
        "question": "Will + subject + be + verb-ing?",
        "examples": [
            ("I will be studying at 9 pm.", "Main raat 9 baje parh rahi/raha hoongi/hoonga."),
            ("She will be travelling tomorrow.", "Woh kal safar kar rahi hogi."),
        ],
        "clue": "this time tomorrow, at 9 pm",
    },
    "Future Perfect": {
        "use": "An action that will be completed before a future time.",
        "positive": "Subject + will have + V3",
        "negative": "Subject + will not have + V3",
        "question": "Will + subject + have + V3?",
        "examples": [
            ("I will have completed the task by Friday.", "Main Friday tak task complete kar chuki/chuka hoongi/hoonga."),
            ("They will have arrived by noon.", "Woh dopahar tak pohanch chuke honge."),
        ],
        "clue": "by, by then, by tomorrow",
    },
    "Future Perfect Continuous": {
        "use": "An action continuing up to a specific future point.",
        "positive": "Subject + will have been + verb-ing + since/for",
        "negative": "Subject + will not have been + verb-ing",
        "question": "Will + subject + have been + verb-ing?",
        "examples": [
            ("By June, I will have been studying here for a year.", "June tak mujhe yahan parhte hue ek saal ho jayega."),
            ("She will have been working for five hours.", "Usay kaam karte hue paanch ghante ho chuke honge."),
        ],
        "clue": "for, since, by",
    },
}

GRAMMAR_TOPICS = {
    "Parts of Speech": ("Words are grouped by the job they do in a sentence.", "Words ko unke kaam ke hisaab se categories mein divide kiya jata hai: noun, verb, adjective, adverb, etc."),
    "Articles (a, an, the)": ("Articles come before nouns. Use 'a' before a consonant sound, 'an' before a vowel sound, and 'the' for something specific.", "A/an kisi non-specific singular countable noun ke liye; the kisi specific cheez ke liye use hota hai."),
    "Prepositions": ("Prepositions show relationships of place, time, or direction.", "In, on, at, under, between jaise words jagah, waqt ya direction ka relation batate hain."),
    "Subject-Verb Agreement": ("The verb form must agree with its subject.", "Subject singular ho to aksar singular verb, aur plural ho to plural verb use hota hai. Example: She works; They work."),
    "Helping Verbs": ("Helping verbs support the main verb, such as am, is, are, was, were, have, has, had, and do.", "Helping verbs main verb ki madad karte hain aur tense, question ya negative sentence banane mein kaam aate hain."),
    "Modal Verbs": ("Modal verbs express ability, advice, permission, possibility, or obligation.", "Can, could, should, must, may aur might ability, advice, permission ya possibility batate hain."),
    "Active and Passive Voice": ("In active voice, the subject performs the action. In passive voice, the subject receives the action.", "Active mein subject kaam karta hai. Passive mein focus us cheez par hota hai jis par action hua."),
    "Direct and Indirect Speech": ("Direct speech quotes exact words. Indirect speech reports what someone said.", "Direct speech mein exact words quote hote hain; indirect speech mein kisi ki baat apne alfaaz mein batate hain."),
    "Conditionals": ("Conditional sentences describe a condition and its result.", "Conditional sentences mein aksar 'if' hota hai: agar aisa ho, to yeh result hoga."),
    "Sentence Structure": ("A basic English sentence often follows Subject + Verb + Object.", "English ka simple sentence aksar Subject + Verb + Object order follow karta hai."),
}

VOCAB = [
    ("Wake up", "Neend se uthna", "I wake up early on weekdays.", "Main weekdays par jaldi uthti/uthta hoon."),
    ("Get ready", "Tayyar hona", "I get ready for university.", "Main university ke liye tayyar hoti/hota hoon."),
    ("Household chores", "Ghar ke kaam", "I help with household chores.", "Main ghar ke kaamon mein madad karti/karta hoon."),
    ("Prepare", "Tayyar karna", "I prepare my notes before class.", "Main class se pehle apne notes tayyar karti/karta hoon."),
    ("Attend", "Shamil hona / attend karna", "I attend my classes regularly.", "Main regularly classes attend karti/karta hoon."),
    ("Hesitant", "Hichkichane wala", "I feel hesitant when I speak English.", "English bolte waqt mujhe hichkichahat hoti hai."),
    ("Improve", "Behtar banana", "I want to improve my communication skills.", "Main apni communication skills behtar banana chahti/chahta hoon."),
    ("Manage", "Sambhalna / manage karna", "I manage my study time carefully.", "Main apna study time achi tarah manage karti/karta hoon."),
    ("Accomplish", "Mukammal karna / hasil karna", "I accomplished my daily goal.", "Maine apna daily goal poora kiya."),
    ("Confident", "Pur-aitemad", "I feel more confident after practice.", "Practice ke baad mujhe zyada confidence mehsoos hota hai."),
    ("Available", "Dastiyab / farigh", "Are you available this evening?", "Kya tum aaj shaam available ho?"),
    ("Postpone", "Multawi karna / aage karna", "We postponed the meeting.", "Humne meeting aage kar di."),
    ("Realize", "Ehsaas hona / samajhna", "I realized my mistake.", "Mujhe apni ghalti ka ehsaas hua."),
    ("Suggest", "Mashwara dena", "Can you suggest a good book?", "Kya tum koi achi book suggest kar sakte ho?"),
    ("Avoid", "Bachna / parhez karna", "Try to avoid common mistakes.", "Common mistakes se bachne ki koshish karo."),
]

SPOKEN = [
    ("How have you been?", "Tum kaisay/kaysi rahe ho?", "A friendly way to ask how someone has been recently."),
    ("That makes sense.", "Yeh baat samajh aati hai.", "Use it when you understand someone's point."),
    ("I'll keep that in mind.", "Main is baat ka khayal rakhungi/rakhunga.", "Use it when someone gives you useful advice."),
    ("Could you explain that again?", "Kya aap dobara samjha sakte hain?", "A polite way to ask for clarification."),
    ("I'm looking forward to it.", "Main iska intezar kar rahi/raha hoon.", "Use it when you are excited about a future event."),
    ("It depends on the situation.", "Yeh situation par depend karta hai.", "Use it when the answer can change depending on circumstances."),
    ("I didn't catch that.", "Mujhe woh baat samajh/sunai nahi aayi.", "A natural way to say you did not hear or understand something."),
    ("Let me think about it.", "Mujhe is par sochne dein.", "Use it when you need time before answering."),
    ("As far as I know...", "Jahan tak mujhe pata hai...", "Use it when sharing information you believe is correct."),
    ("I appreciate your help.", "Main aapki madad ki qadar karti/karta hoon.", "A polite way to thank someone."),
]

GAME_QUESTIONS = [
    {"q": "She ___ to university every day.", "options": ["go", "goes", "going", "gone"], "answer": "goes", "why": "She is third-person singular, so Present Simple uses goes. Hinglish: He/she/it ke saath verb mein aksar s/es lagta hai."},
    {"q": "I ___ studying right now.", "options": ["am", "is", "are", "be"], "answer": "am", "why": "Use am with I in Present Continuous: I am + verb-ing."},
    {"q": "They ___ the assignment yesterday.", "options": ["complete", "completed", "completes", "completing"], "answer": "completed", "why": "Yesterday shows a completed past action, so use Past Simple."},
    {"q": "Have you ever ___ to Karachi?", "options": ["go", "went", "been", "going"], "answer": "been", "why": "Present Perfect uses have/has + past participle (V3)."},
    {"q": "If I have time, I ___ you.", "options": ["called", "call", "will call", "calling"], "answer": "will call", "why": "This is a first conditional: If + Present Simple, will + base verb."},
    {"q": "He doesn't ___ coffee.", "options": ["likes", "liked", "like", "liking"], "answer": "like", "why": "After doesn't, use the base form of the verb."},
    {"q": "We ___ watching a film when she called.", "options": ["was", "were", "are", "be"], "answer": "were", "why": "Use were with we in Past Continuous."},
    {"q": "By next week, I will have ___ the course.", "options": ["finish", "finished", "finishing", "finishes"], "answer": "finished", "why": "Future Perfect uses will have + V3."},
]

CONVERSATION_STARTERS = {
    "Daily routine": "What is the first thing you usually do after waking up?",
    "University life": "Which subject are you studying these days, and what do you find interesting about it?",
    "Hobbies": "What do you enjoy doing in your free time?",
    "Friends": "What qualities do you value in a good friend?",
    "Future plans": "What is one skill you would like to improve this year?",
    "Everyday situations": "How would you politely ask someone to repeat an instruction?",
}

# --------------------------- Session state ---------------------------

DEFAULTS = {
    "words_learned": [],
    "completed_lessons": [],
    "quiz_attempts": 0,
    "quiz_correct": 0,
    "conversation_count": 0,
    "points": 0,
    "chat_history": [],
    "conversation_history": [],
    "intro_result": "",
    "translation_result": "",
    "last_word_index": -1,
    "quiz_question_index": 0,
    "quiz_score_current": 0,
    "quiz_answers": {},
    "target_language": "English",
    "learner_level": "Beginner (A1–A2)",
    "explanation_language": "Roman Urdu",
    "learning_goals": ["Speaking confidence", "Grammar improvement"],
    "voice_transcript": "",
    "voice_audio_hash": "",
    "voice_feedback": "",
    "translation_output": "",
    "generated_vocab": "",
}
for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value

# --------------------------- AI helpers ---------------------------

def get_api_key() -> Optional[str]:
    """Read the Groq key from Streamlit Secrets or local environment."""
    try:
        secret_key = st.secrets.get("GROQ_API_KEY", "")
    except Exception:
        secret_key = ""
    return secret_key or os.getenv("GROQ_API_KEY", "")


def ask_groq(system_prompt: str, user_prompt: str, temperature: float = 0.5) -> str:
    """Send a request to Groq and return the assistant text."""
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "Groq API key nahi mili. Local use ke liye .env mein GROQ_API_KEY add karein, "
            "ya Streamlit Cloud Secrets mein add karein."
        )
    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=1400,
    )
    return response.choices[0].message.content or "Sorry, I couldn't create a response. Please try again."


TEACHER_SYSTEM = """
You are SpeakBloom AI, a patient, respectful English teacher for teenagers and adults.
The learner may write in English, Roman Urdu, or Hinglish. Understand all three.
Explain concepts in simple Hinglish (Roman Urdu + English) when useful, and always include
correct natural English examples. Focus on learning, not just translating.
Correct mistakes kindly using this format when appropriate:
1. Your sentence
2. Correct English
3. Why it changes (simple Hinglish)
4. One more example
5. A short practice question
Use age-appropriate, respectful educational content. Do not invent personal details.
Do not overwhelm beginners with long explanations unless they ask for detail.
"""

def ai_call(label: str, system: str, prompt: str, temperature: float = 0.4):
    with st.spinner(f"{label}..."):
        try:
            return ask_groq(system, prompt, temperature)
        except Exception as exc:
            st.error(f"AI request complete nahi ho saki: {exc}")
            return None

# --------------------------- UI helpers ---------------------------

def page_title(title: str, subtitle: str):
    st.markdown(f"## {title}")
    st.markdown(f"<p class='muted'>{subtitle}</p>", unsafe_allow_html=True)


def card(title: str, body: str, icon: str = "🌸"):
    st.markdown(
        f"<div class='soft-card'><div class='eyebrow'>{icon} SpeakBloom</div>"
        f"<h3 style='margin:.35rem 0;color:#783d56'>{title}</h3>"
        f"<div class='muted'>{body}</div></div>",
        unsafe_allow_html=True,
    )


def mark_lesson(name: str):
    if name not in st.session_state.completed_lessons:
        st.session_state.completed_lessons.append(name)
        st.session_state.points += 5


def render_ai_result(result: Optional[str]):
    if result:
        st.markdown("---")
        st.markdown("### Your learning feedback")
        st.markdown(result)


# --------------------------- Sidebar ---------------------------

with st.sidebar:
    st.markdown("# 🌸 SpeakBloom AI")
    st.caption("Think in English. Speak with Confidence.")
    st.markdown("---")
    page = st.radio(
        "YOUR LEARNING SPACE",
        [
            "Home Dashboard",
            "Self Introduction",
            "Grammar Masterclass",
            "All 12 Tenses",
            "Daily Routine Vocabulary",
            "Spoken English",
            "Long Sentence Builder",
            "Hinglish to English",
            "Grammar & Vocabulary Games",
            "Daily Conversations",
            "AI English Teacher",
            "Interview Practice",
            "My Progress",
            "AI Conversation",
            "Voice Speaking Practice",
            "Translation",
            "Grammar Coach",
            "Vocabulary Builder",
            "My Learning Dashboard",
            "Settings",
        ],
    )
    st.markdown("---")
    st.markdown("**Your learning snapshot**")
    st.metric("Points earned", st.session_state.points)
    st.metric("Words learned", len(st.session_state.words_learned))
    st.caption("Your progress is stored for this active session. It may reset when the session expires.")

# --------------------------- Home ---------------------------

if page == "Home Dashboard":
    st.markdown(
        """
        <div class="hero">
          <div class="eyebrow">YOUR PERSONAL ENGLISH LEARNING SPACE</div>
          <h1>SpeakBloom AI 🌸</h1>
          <p>Learn grammar, build sentences, practice conversations, and grow your confidence — one step at a time.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("### Welcome! What would you like to practice today?")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Words learned", len(st.session_state.words_learned))
    c2.metric("Lessons completed", len(st.session_state.completed_lessons))
    c3.metric("Quiz questions correct", st.session_state.quiz_correct)
    c4.metric("Points", st.session_state.points)

    st.markdown("### Your learning modules")
    modules = [
        ("✍️", "Self Introduction", "Build a clear personal or professional introduction."),
        ("📚", "Grammar Masterclass", "Understand grammar rules with Hinglish explanations."),
        ("⏳", "All 12 Tenses", "Learn structures, uses, examples, and practice questions."),
        ("🗣️", "Spoken English", "Learn natural expressions for everyday situations."),
        ("🧩", "Long Sentence Builder", "Turn short ideas into clear, natural sentences."),
        ("🌐", "Hinglish to English", "Learn how to form English sentences from your ideas."),
        ("🎯", "Learning Games", "Practice vocabulary, grammar, and sentence order."),
        ("🤖", "AI English Teacher", "Ask questions in English or Hinglish."),
    ]
    cols = st.columns(2)
    for i, (icon, title, desc) in enumerate(modules):
        with cols[i % 2]:
            card(title, desc, icon)
    st.info("Tip: Start with Self Introduction or Present Simple, then practice a little every day.")

# --------------------------- Self introduction ---------------------------

elif page == "Self Introduction":
    page_title("Self Introduction Masterclass", "Learn to introduce yourself in simple, natural, and professional English.")
    st.markdown("### Learn the structure")
    examples = [
        ("Greeting", "Hello! / Good morning.", "Salam / Subah bakhair."),
        ("Name", "My name is ...", "Mera naam ... hai."),
        ("Education", "I am a university student.", "Main university ki student/ka student hoon."),
        ("Interests", "I am interested in technology and learning new skills.", "Mujhe technology aur naye skills seekhne mein dilchaspi hai."),
        ("Goals", "My goal is to become a skilled professional.", "Mera maqsad ek skilled professional banna hai."),
        ("Closing", "Thank you for listening.", "Meri baat sunne ka shukriya."),
    ]
    for heading, english, hinglish in examples:
        with st.expander(heading):
            st.write(f"**English:** {english}")
            st.write(f"**Hinglish:** {hinglish}")

    st.markdown("### Build your own introduction")
    with st.form("intro_form"):
        name = st.text_input("Name or preferred name")
        education = st.text_input("Education (e.g. BS Software Engineering student)")
        interests = st.text_input("Interests (e.g. technology, reading, research)")
        strengths = st.text_input("Strengths (optional)")
        goals = st.text_input("Future goals")
        level = st.selectbox("Your English level", ["Beginner", "Elementary", "Intermediate"])
        submitted = st.form_submit_button("Create my introduction 🌷")
    if submitted:
        if not name.strip() or not education.strip():
            st.warning("Please enter at least your name and education.")
        else:
            prompt = f"""Create a natural self-introduction for this learner.
Name: {name}
Education: {education}
Interests: {interests or 'Not provided'}
Strengths: {strengths or 'Not provided'}
Goals: {goals or 'Not provided'}
Level: {level}
Give: (1) a clear English introduction, (2) sentence-by-sentence Hinglish meaning,
(3) 3 useful vocabulary notes, and (4) two practice questions.
Use only details supplied. Do not invent personal facts."""
            result = ai_call("Creating your introduction", TEACHER_SYSTEM, prompt)
            if result:
                st.session_state.intro_result = result
                mark_lesson("Self Introduction")
    render_ai_result(st.session_state.intro_result)

    st.markdown("### Check your own introduction")
    user_intro = st.text_area("Write your introduction in English or Hinglish", height=130, key="intro_check")
    if st.button("Correct my introduction"):
        if user_intro.strip():
            result = ai_call("Checking your introduction", TEACHER_SYSTEM,
                             f"Please correct and teach this introduction. Give a natural version, explain each important correction in Hinglish, and provide one short practice task:\n{user_intro}")
            render_ai_result(result)
        else:
            st.warning("Please write your introduction first.")

# --------------------------- Grammar ---------------------------

elif page == "Grammar Masterclass":
    page_title("Grammar Masterclass", "Build a strong foundation with simple rules, examples, and practice.")
    topic = st.selectbox("Choose a grammar topic", list(GRAMMAR_TOPICS.keys()))
    english, hinglish = GRAMMAR_TOPICS[topic]
    card(topic, english, "📖")
    st.markdown("**Hinglish explanation**")
    st.write(hinglish)
    if topic == "Parts of Speech":
        st.markdown("| Type | Example | Hinglish hint |\n|---|---|---|\n| Noun | student, city | Naam |\n| Pronoun | she, they | Noun ki jagah |\n| Verb | learn, write | Kaam/action |\n| Adjective | useful, kind | Noun ki quality |\n| Adverb | slowly, carefully | Action ka tareeqa |\n| Preposition | in, on, at | Relation/jagah/waqt |\n| Conjunction | and, but | Words/ideas jorna |\n| Interjection | wow, oh | Jazbaat ka izhar |")
    st.markdown("### Ask AI for a lesson")
    extra = st.text_input("What part is confusing you? (optional)", key="grammar_question")
    if st.button("Explain this topic with more examples"):
        prompt = f"Teach {topic} to a beginner. Explain in simple Hinglish, give rules, positive/negative/question examples, common mistakes and 3 practice questions. Extra question: {extra}"
        result = ai_call("Preparing your grammar lesson", TEACHER_SYSTEM, prompt)
        render_ai_result(result)
        mark_lesson(f"Grammar: {topic}")
    st.markdown("### Quick practice")
    grammar_quiz = [
        ("She ___ a book every week.", ["read", "reads", "reading"], "reads", "She is singular, so Present Simple uses reads."),
        ("I am interested ___ science.", ["on", "in", "at"], "in", "The natural phrase is interested in."),
        ("They ___ ready.", ["is", "am", "are"], "are", "Use are with they."),
    ]
    q = st.selectbox("Choose a practice question", [x[0] for x in grammar_quiz])
    item = next(x for x in grammar_quiz if x[0] == q)
    ans = st.radio("Choose your answer", item[1], horizontal=True, key="grammar_ans")
    if st.button("Check grammar answer"):
        if ans == item[2]:
            st.success("Correct! 🌸 " + item[3])
            st.session_state.points += 2
        else:
            st.error(f"Not quite. Correct answer: {item[2]}. {item[3]}")

# --------------------------- Tenses ---------------------------

elif page == "All 12 Tenses":
    page_title("All 12 English Tenses", "Learn the purpose, formula, examples, and common clues for each tense.")
    tense_name = st.selectbox("Select a tense", list(TENSES.keys()))
    t = TENSES[tense_name]
    st.markdown(f"### {tense_name}")
    card("When do we use it?", t["use"], "⏳")
    st.markdown("### Sentence structures")
    a, b, c = st.columns(3)
    a.markdown(f"<div class='soft-card'><b>Positive</b><br>{t['positive']}</div>", unsafe_allow_html=True)
    b.markdown(f"<div class='soft-card'><b>Negative</b><br>{t['negative']}</div>", unsafe_allow_html=True)
    c.markdown(f"<div class='soft-card'><b>Question</b><br>{t['question']}</div>", unsafe_allow_html=True)
    st.markdown("### Examples")
    for en, hi in t["examples"]:
        st.markdown(f"**{en}**")
        st.caption(f"Hinglish: {hi}")
    st.markdown(f"**Common clue words:** {t['clue']}")
    with st.expander("Explain this tense more deeply with AI"):
        if st.button("Generate detailed tense lesson", key=f"tense_{tense_name}"):
            prompt = f"Teach {tense_name} to a beginner in Hinglish. Include uses, formula, positive/negative/interrogative examples, daily routine examples, comparison with a similar tense, common mistakes, and 5 MCQs with answers at the end."
            result = ai_call("Preparing tense lesson", TEACHER_SYSTEM, prompt)
            render_ai_result(result)
            mark_lesson(f"Tense: {tense_name}")
    st.markdown("### Tense practice")
    tense_practice = {
        "Present Simple": ("He ___ English every day.", ["study", "studies", "studying"], "studies"),
        "Present Continuous": ("I ___ writing a sentence now.", ["am", "is", "are"], "am"),
        "Present Perfect": ("She has ___ her work.", ["finish", "finished", "finishing"], "finished"),
        "Present Perfect Continuous": ("I have been ___ for an hour.", ["read", "reading", "reads"], "reading"),
        "Past Simple": ("We ___ the museum yesterday.", ["visit", "visited", "visiting"], "visited"),
        "Past Continuous": ("They ___ sleeping at 10 pm.", ["was", "were", "are"], "were"),
        "Past Perfect": ("He had ___ before I arrived.", ["leave", "left", "leaving"], "left"),
        "Past Perfect Continuous": ("She had been ___ all morning.", ["work", "working", "worked"], "working"),
        "Future Simple": ("I ___ call you tomorrow.", ["will", "am", "did"], "will"),
        "Future Continuous": ("At 8 pm, I will be ___.", ["study", "studying", "studied"], "studying"),
        "Future Perfect": ("By Friday, we will have ___ it.", ["complete", "completed", "completing"], "completed"),
        "Future Perfect Continuous": ("By June, I will have been ___ here for a year.", ["work", "working", "worked"], "working"),
    }
    pq, opts, correct = tense_practice[tense_name]
    st.write(pq)
    chosen = st.radio("Choose the correct form", opts, horizontal=True, key=f"practice_{tense_name}")
    if st.button("Check tense answer", key=f"check_{tense_name}"):
        if chosen == correct:
            st.success("Correct! You earned 2 points.")
            st.session_state.points += 2
        else:
            st.error(f"Correct answer: {correct}")

# --------------------------- Vocabulary ---------------------------

elif page == "Daily Routine Vocabulary":
    page_title("Daily Routine & Practical Vocabulary", "Learn useful words and phrases for real-life situations.")
    categories = {
        "Daily routine": VOCAB[:5],
        "Communication & feelings": VOCAB[5:10],
        "Useful everyday words": VOCAB[10:],
    }
    category = st.selectbox("Choose a vocabulary group", list(categories.keys()))
    words = categories[category]
    word_options = [x[0] for x in words]
    selected_word = st.selectbox("Choose a word", word_options)
    entry = next(x for x in words if x[0] == selected_word)
    st.markdown(
        f"<div class='hero'><div class='eyebrow'>VOCABULARY CARD</div>"
        f"<h1 style='font-size:2.4rem'>{entry[0]}</h1><p>{entry[1]}</p></div>",
        unsafe_allow_html=True,
    )
    st.markdown(f"**Example:** {entry[2]}")
    st.caption(f"Hinglish: {entry[3]}")
    if st.button("Mark this word as learned"):
        if entry[0] not in st.session_state.words_learned:
            st.session_state.words_learned.append(entry[0])
            st.session_state.points += 1
            st.success("Word saved to your learning progress!")
        else:
            st.info("You have already marked this word as learned.")
    if st.button("Create 5 more examples with AI"):
        result = ai_call("Creating vocabulary examples", TEACHER_SYSTEM,
                         f"Teach the phrase/word '{entry[0]}'. Give 5 natural daily-life English sentences with Hinglish translations and one short fill-in-the-blank question.")
        render_ai_result(result)
    st.markdown("### Useful spoken expressions")
    for phrase, meaning, usage in SPOKEN[:5]:
        with st.expander(phrase):
            st.write(f"**Hinglish:** {meaning}")
            st.write(usage)

# --------------------------- Spoken English ---------------------------

elif page == "Spoken English":
    page_title("Spoken English & Daily Expressions", "Learn natural English phrases and how to respond in everyday conversations.")
    group = st.selectbox("Choose a situation", ["Everyday expressions", "Polite requests", "Sharing opinions", "Conversation replies"])
    phrase_groups = {
        "Everyday expressions": SPOKEN,
        "Polite requests": [
            ("Could you help me, please?", "Kya aap meri madad kar sakte hain?", "A polite request."),
            ("Would you mind repeating that?", "Kya aap dobara keh sakte hain?", "Ask someone to repeat politely."),
            ("May I ask a question?", "Kya main ek sawal pooch sakti/sakta hoon?", "Use in class or formal situations."),
        ],
        "Sharing opinions": [
            ("In my opinion...", "Meri raaye mein...", "Introduce your point of view."),
            ("I see your point, but...", "Main aapki baat samajhti/samajhta hoon, lekin...", "Respectfully disagree."),
            ("I completely agree.", "Main bilkul agree karti/karta hoon.", "Show agreement."),
        ],
        "Conversation replies": [
            ("Not really, but thanks for asking.", "Zyada nahi, lekin poochne ka shukriya.", "A natural response."),
            ("That sounds interesting.", "Yeh interesting lag raha hai.", "Respond positively."),
            ("I'll let you know.", "Main aapko bata dungi/dunga.", "Use when you will confirm later."),
        ],
    }
    for phrase, meaning, usage in phrase_groups[group]:
        with st.expander(phrase):
            st.write(f"**Hinglish meaning:** {meaning}")
            st.write(f"**When to use:** {usage}")
    st.markdown("### Practice a natural reply")
    scenario = st.text_area("Write a reply to this situation: Someone asks, 'What have you been up to lately?'")
    if st.button("Improve my spoken English reply"):
        if scenario.strip():
            result = ai_call("Improving your reply", TEACHER_SYSTEM,
                             f"Improve this spoken English reply. Give a natural conversational version, explain corrections in Hinglish, and offer 2 alternative replies:\n{scenario}")
            render_ai_result(result)
        else:
            st.warning("Write your reply first.")

# --------------------------- Long sentence builder ---------------------------

elif page == "Long Sentence Builder":
    page_title("Long Sentence Builder", "Learn to expand simple ideas into clear, natural, detailed English.")
    st.markdown("### Example")
    card("Simple", "I study.", "1")
    card("More detail", "I study software engineering at university.", "2")
    card("Detailed and natural", "I study software engineering at university, where I am building my technical knowledge and improving my practical skills.", "3")
    st.markdown("### Build your sentence")
    source = st.radio("Your starting language", ["Hinglish / Roman Urdu", "English"], horizontal=True)
    sentence = st.text_area("Write a short sentence or idea", height=110, placeholder="Example: Main roz English practice karti hoon.")
    style = st.selectbox("What would you like to create?", ["Natural detailed sentence", "Professional sentence", "Two connected sentences", "Step-by-step sentence expansion"])
    if st.button("Build my sentence ✨"):
        if sentence.strip():
            prompt = f"""The learner wrote this in {source}: {sentence}
Task: {style}.
Give: (1) corrected natural English, (2) a slightly more detailed version, (3) sentence parts and connectors,
(4) Hinglish explanation of how the sentence is built, (5) one similar practice prompt.
Do not add facts that are not implied by the original."""
            result = ai_call("Building your sentence", TEACHER_SYSTEM, prompt)
            render_ai_result(result)
        else:
            st.warning("Please enter a sentence or idea.")

# --------------------------- Hinglish converter ---------------------------

elif page == "Hinglish to English":
    page_title("Hinglish to English Learning", "Translate the meaning, understand the grammar, and learn to build the sentence yourself.")
    direction = st.radio("Learning direction", ["Hinglish → English", "English → Hinglish"], horizontal=True)
    text_input = st.text_area("Enter your sentence", height=130, placeholder="Main kal apni friend se milne jaungi.")
    if st.button("Explain my sentence"):
        if text_input.strip():
            if direction == "Hinglish → English":
                task = "Translate this Roman Urdu/Hinglish sentence into natural English."
            else:
                task = "Explain this English sentence in simple Roman Urdu/Hinglish."
            prompt = f"""{task}
Sentence: {text_input}
Do not only translate. Include:
1. Natural translation/explanation.
2. Word or phrase meanings.
3. Tense and sentence structure where identifiable.
4. Why this wording is natural.
5. One similar example.
6. A short practice question for the learner."""
            result = ai_call("Explaining your sentence", TEACHER_SYSTEM, prompt)
            st.session_state.translation_result = result or ""
            render_ai_result(result)
        else:
            st.warning("Please enter a sentence.")

# --------------------------- Games ---------------------------

elif page == "Grammar & Vocabulary Games":
    page_title("Grammar & Vocabulary Games", "Practice through short challenges. Learn from every answer.")
    if "game_order" not in st.session_state:
        st.session_state.game_order = random.sample(range(len(GAME_QUESTIONS)), 5)
        st.session_state.game_index = 0
        st.session_state.game_score = 0
        st.session_state.game_feedback = ""
        st.session_state.game_done = False

    game_mode = st.selectbox("Choose a game", ["Grammar Challenge", "Sentence Correction", "Word Meaning Challenge"])
    if game_mode == "Grammar Challenge":
        if st.session_state.game_done:
            st.success(f"Challenge complete! Your score: {st.session_state.game_score}/5")
            if st.button("Play another round"):
                st.session_state.game_order = random.sample(range(len(GAME_QUESTIONS)), 5)
                st.session_state.game_index = 0
                st.session_state.game_score = 0
                st.session_state.game_feedback = ""
                st.session_state.game_done = False
                st.rerun()
        else:
            idx = st.session_state.game_order[st.session_state.game_index]
            question = GAME_QUESTIONS[idx]
            st.progress(st.session_state.game_index / 5)
            st.caption(f"Question {st.session_state.game_index + 1} of 5")
            st.markdown(f"### {question['q']}")
            answer = st.radio("Select your answer", question["options"], key=f"game_answer_{st.session_state.game_index}")
            if st.button("Check answer", key=f"game_check_{st.session_state.game_index}"):
                if answer == question["answer"]:
                    st.session_state.game_score += 1
                    st.session_state.points += 2
                    st.session_state.game_feedback = "Correct! " + question["why"]
                else:
                    st.session_state.game_feedback = f"Correct answer: {question['answer']}. {question['why']}"
                st.session_state.game_index += 1
                if st.session_state.game_index >= 5:
                    st.session_state.game_done = True
                st.rerun()
            if st.session_state.game_feedback:
                st.info(st.session_state.game_feedback)
    elif game_mode == "Sentence Correction":
        incorrect = st.selectbox("Choose a sentence to correct", [
            "She go to university every day.",
            "I am agree with you.",
            "He don't like tea.",
            "They was studying yesterday.",
        ])
        correction = st.text_input("Write the corrected sentence")
        if st.button("Check correction"):
            result = ai_call("Checking your sentence", TEACHER_SYSTEM,
                             f"Check this sentence correction. Original: {incorrect}. Learner correction: {correction}. Explain whether it is correct, give the correct version and Hinglish grammar explanation.")
            render_ai_result(result)
    else:
        word = st.selectbox("Choose a word", [x[0] for x in VOCAB])
        meaning = next(x[1] for x in VOCAB if x[0] == word)
        st.markdown(f"### What does **{word}** mean?")
        guess = st.text_input("Write the meaning in Roman Urdu or English")
        if st.button("Check meaning"):
            result = ai_call("Checking vocabulary meaning", TEACHER_SYSTEM,
                             f"Target word: {word}. Correct meaning: {meaning}. Learner's guess: {guess}. Give friendly feedback and one example sentence.")
            render_ai_result(result)

# --------------------------- Daily conversations ---------------------------

elif page == "Daily Conversations":
    page_title("Daily Conversation Practice", "Have a guided conversation with your AI English coach.")
    topic = st.selectbox("Choose a conversation topic", list(CONVERSATION_STARTERS.keys()))
    if "conversation_topic" not in st.session_state or st.session_state.conversation_topic != topic:
        st.session_state.conversation_topic = topic
        st.session_state.conversation_history = []
    level = st.select_slider("Your practice level", options=["Beginner", "Elementary", "Intermediate"], value="Beginner")
    st.info(f"Start here: {CONVERSATION_STARTERS[topic]}")
    for item in st.session_state.conversation_history:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
    user_reply = st.chat_input("Write your reply in English or Hinglish...")
    if user_reply:
        st.session_state.conversation_history.append({"role": "user", "content": user_reply})
        context = "\n".join([f"{m['role']}: {m['content']}" for m in st.session_state.conversation_history[-8:]])
        prompt = f"""Topic: {topic}. Learner level: {level}.
Conversation so far:
{context}
Reply naturally as a supportive English teacher. First briefly respond to the meaning.
If the learner makes an English mistake, gently show a corrected sentence and explain in Hinglish.
Ask exactly ONE relevant follow-up question. If they use Hinglish, help them express the idea in English."""
        answer = ai_call("Thinking of a conversation reply", TEACHER_SYSTEM, prompt)
        if answer:
            st.session_state.conversation_history.append({"role": "assistant", "content": answer})
            st.session_state.conversation_count += 1
            st.rerun()
    if st.button("Clear this conversation"):
        st.session_state.conversation_history = []
        st.rerun()

# --------------------------- AI teacher ---------------------------

elif page == "AI English Teacher":
    page_title("Ask Your AI English Teacher", "Ask in English or Hinglish. Learn grammar, vocabulary, tenses, and sentence formation.")
    st.caption("Example: 'Present Perfect aur Past Simple mein kya difference hai?'")
    for item in st.session_state.chat_history:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
    prompt_text = st.chat_input("Ask your English teacher anything...")
    if prompt_text:
        st.session_state.chat_history.append({"role": "user", "content": prompt_text})
        messages_context = "\n".join([f"{m['role']}: {m['content']}" for m in st.session_state.chat_history[-10:]])
        answer = ai_call("Your AI teacher is preparing an explanation", TEACHER_SYSTEM, messages_context, 0.5)
        if answer:
            st.session_state.chat_history.append({"role": "assistant", "content": answer})
            st.rerun()
    if st.button("Clear teacher chat"):
        st.session_state.chat_history = []
        st.rerun()

# --------------------------- Interview ---------------------------

elif page == "Interview Practice":
    page_title("Interview & Professional English Practice", "Practice clear, confident answers for university, internships, and entry-level interviews.")
    questions = [
        "Tell me about yourself.",
        "Why did you choose your field of study?",
        "What are your strengths?",
        "What skill are you currently improving?",
        "Tell me about a project or assignment you worked on.",
        "What are your future career goals?",
    ]
    question = st.selectbox("Choose an interview question", questions)
    answer = st.text_area("Write your answer in English or Hinglish", height=150)
    if st.button("Review my interview answer"):
        if answer.strip():
            prompt = f"""Interview question: {question}
Learner answer: {answer}
Review it for a beginner. Give:
1. What the answer communicates.
2. Grammar corrections.
3. A polished but honest version using only the learner's information.
4. Hinglish explanations.
5. One follow-up interview question.
Do not invent qualifications or experience."""
            result = ai_call("Reviewing your answer", TEACHER_SYSTEM, prompt)
            render_ai_result(result)
        else:
            st.warning("Please write your answer first.")

# --------------------------- Progress ---------------------------

elif page == "My Progress":
    page_title("My Learning Progress", "A snapshot of the learning activities completed in this active session.")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Words learned", len(st.session_state.words_learned))
    c2.metric("Lessons completed", len(st.session_state.completed_lessons))
    c3.metric("Conversation turns", st.session_state.conversation_count)
    c4.metric("Points", st.session_state.points)

    if st.session_state.words_learned:
        st.markdown("### Your learned vocabulary")
        st.write(", ".join(st.session_state.words_learned))
    if st.session_state.completed_lessons:
        st.markdown("### Completed lessons")
        for lesson in st.session_state.completed_lessons:
            st.markdown(f"- {lesson}")
    chart_data = {
        "Activity": ["Words learned", "Lessons completed", "Conversation turns"],
        "Count": [len(st.session_state.words_learned), len(st.session_state.completed_lessons), st.session_state.conversation_count],
    }
    fig = px.bar(chart_data, x="Activity", y="Count", color="Activity",
                 color_discrete_sequence=["#D96F98", "#B88ACB", "#E8A7BE"],
                 title="Your learning activity")
    fig.update_layout(showlegend=False, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Note: This first version uses Streamlit session state. Progress is temporary and may reset when your session expires or the app restarts.")
    if st.button("Reset my session progress"):
        for key, value in DEFAULTS.items():
            st.session_state[key] = value.copy() if isinstance(value, list) else value
        st.rerun()


# --------------------------- New AI conversation ---------------------------

elif page == "AI Conversation":
    render_new_page_header("AI Conversation Partner", "Practice English or Arabic in a supportive, one-question-at-a-time conversation.")
    topic = st.selectbox(
        "Choose a conversation scenario",
        ["Daily conversations", "Self introduction", "University", "Job interviews",
         "Professional meetings", "Travel", "Shopping", "Making friends",
         "Expressing opinions", "Free conversation", "Custom topic"]
    )
    custom_topic = st.text_input("Write your custom topic") if topic == "Custom topic" else ""
    if "multilingual_chat" not in st.session_state:
        st.session_state.multilingual_chat = []
    active_topic = custom_topic.strip() if topic == "Custom topic" and custom_topic.strip() else topic
    for item in st.session_state.multilingual_chat:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
    if not st.session_state.multilingual_chat:
        st.info(f"Your topic: {active_topic}. Send a short message to begin. The tutor will ask one question at a time.")
    chat_input = st.chat_input("Write your response in your target language...")
    if chat_input:
        st.session_state.multilingual_chat.append({"role": "user", "content": chat_input})
        context = st.session_state.multilingual_chat[-10:]
        messages = [{"role": "system", "content": learner_system_prompt() +
                     f"\nScenario: {active_topic}. Reply naturally, gently correct important mistakes, and ask exactly one relevant follow-up question."}]
        messages.extend({"role": m["role"], "content": m["content"]} for m in context)
        with st.spinner("Your language partner is thinking..."):
            try:
                answer = call_groq_chat(messages)
                st.session_state.multilingual_chat.append({"role": "assistant", "content": answer})
                st.session_state.conversation_count += 1
                save_practice("AI Conversation", st.session_state.target_language, chat_input, answer)
                st.rerun()
            except Exception as exc:
                st.error(friendly_groq_error(exc))
    if st.button("Clear AI conversation"):
        st.session_state.multilingual_chat = []
        st.rerun()

# --------------------------- Voice speaking practice ---------------------------

elif page == "Voice Speaking Practice":
    render_new_page_header("Voice Speaking Practice", "Record a short response, review the transcript, edit recognition errors, and get learning feedback.")
    st.info("Whisper converts speech to text. It does not provide a reliable pronunciation, accent or speaking-score assessment.")
    exercise = st.selectbox("Choose an exercise", VOICE_EXERCISES)
    exercise_prompts = {
        "Read and Speak": "Read this aloud: I am learning a new language because I want to communicate with confidence.",
        "Answer a Question": "What is one thing you learned recently, and why was it useful?",
        "Describe a Situation": "Describe what you would do if you arrived late for an important class or meeting.",
        "Self Introduction": "Introduce yourself in 4–6 sentences. Include your education, interests and one goal.",
        "Interview Practice": "Answer this interview question: Tell me about yourself.",
        "Free Speaking Practice": "Speak for 30–60 seconds about a topic you enjoy."
    }
    st.markdown("### Your speaking prompt")
    st.write(exercise_prompts[exercise])
    st.caption("Tip: Keep each recording short (around 30–60 seconds). Microphone access depends on your browser permissions and a secure connection.")
    audio = st.audio_input("Record your answer", sample_rate=16000, key="speakbloom_audio")
    if audio is not None:
        audio_bytes = audio.getvalue()
        audio_hash = hashlib.sha256(audio_bytes).hexdigest()
        st.success(f"Recording received ({len(audio_bytes) / 1024:.1f} KB).")
        if st.session_state.voice_audio_hash != audio_hash:
            st.session_state.voice_audio_hash = audio_hash
            st.session_state.voice_transcript = ""
            st.session_state.voice_feedback = ""
        if st.button("Transcribe recording", type="primary"):
            if not audio_bytes:
                st.error("Recording is empty. Please record again.")
            else:
                with st.spinner("Transcribing your recording with Groq Whisper..."):
                    try:
                        transcript = transcribe_audio(audio_bytes, getattr(audio, "name", "speech.wav"))
                        if not transcript:
                            st.warning("No speech was recognized. Try recording again in a quiet place.")
                        else:
                            st.session_state.voice_transcript = transcript
                            st.success("Transcription completed. Please review it below.")
                    except Exception as exc:
                        st.error(friendly_groq_error(exc))
                        st.caption("Your current recording remains available in this page. You can retry transcription.")
        if st.session_state.voice_transcript:
            st.markdown("### Review and edit your transcript")
            edited = st.text_area("Recognized speech (you can correct it before submitting)", value=st.session_state.voice_transcript, height=130, key="edited_voice_transcript")
            if st.button("Submit transcript for feedback", type="primary"):
                if not edited.strip():
                    st.warning("Please enter or correct the transcript first.")
                else:
                    with st.spinner("Reviewing your speaking response..."):
                        try:
                            feedback = call_groq_chat([
                                {"role": "system", "content": learner_system_prompt()},
                                {"role": "user", "content": render_feedback_prompt(edited, f"Review this transcript from the exercise: {exercise}. Prompt: {exercise_prompts[exercise]}")}
                            ])
                            st.session_state.voice_feedback = feedback
                            save_practice(f"Voice: {exercise}", st.session_state.target_language, edited, feedback)
                        except Exception as exc:
                            st.error(friendly_groq_error(exc))
            if st.session_state.voice_feedback:
                st.markdown("### Your speaking practice feedback")
                st.markdown(st.session_state.voice_feedback)
                st.caption("Try recording another response after practicing the corrected version.")
    else:
        st.caption("When you start recording, the recording control will show the captured audio. If the microphone does not appear, check your browser's microphone permission.")

# --------------------------- Multilingual translation ---------------------------

elif page == "Translation":
    render_new_page_header("Multilingual Translation", "Translate naturally while preserving meaning, tone and the writing system you selected.")
    mode = st.radio("Translation setup", ["Choose a direction", "Auto-detect source"], horizontal=True)
    if mode == "Choose a direction":
        direction = st.selectbox("Translation direction", TRANSLATION_DIRECTIONS)
        source_lang, target_lang = [x.strip() for x in direction.split("→")]
    else:
        source_lang = "Auto Detect"
        target_lang = st.selectbox("Translate into", LANGUAGES, index=0)
    source_text = st.text_area("Enter the text you want to translate", height=150, placeholder="Type or paste English, Urdu, Roman Urdu, Hinglish or Arabic...")
    if st.button("Translate text", type="primary"):
        if not source_text.strip():
            st.warning("Please enter some text first.")
        else:
            prompt = f"""Translate the following text.
Source language: {source_lang}. Target language: {explain_language_name(target_lang)}.
Preserve meaning, tone and context. Do not translate Roman Urdu/Hinglish as if it were standard English.
If target is Urdu, use Urdu script. If target is Roman Urdu or Hinglish, use Latin characters.
Return:
1. Natural translation.
2. Two alternative natural expressions if appropriate.
3. Explanation of difficult words/phrases in {selected_explanation_language()}.
Text:
{source_text}"""
            with st.spinner("Translating..."):
                try:
                    result = call_groq_chat([
                        {"role": "system", "content": learner_system_prompt()},
                        {"role": "user", "content": prompt}
                    ], temperature=0.2)
                    st.session_state.translation_output = result
                    save_practice("Translation", target_lang, source_text, result)
                except Exception as exc:
                    st.error(friendly_groq_error(exc))
    if st.session_state.translation_output:
        st.markdown("### Translation result")
        st.markdown(st.session_state.translation_output)
        st.button("Copy is available by selecting the result text", disabled=True)
    st.caption("Automatic detection is AI-based. Mixed Urdu/Roman Urdu/Hinglish text may need manual source selection for best results.")

# --------------------------- Grammar coach ---------------------------

elif page == "Grammar Coach":
    render_new_page_header("Grammar Coach", "Understand what needs correction and learn to build a more natural sentence.")
    grammar_text = st.text_area("Write a sentence or short paragraph", height=150, placeholder="Example: I am go to university every day.")
    if st.button("Check my grammar", type="primary"):
        if not grammar_text.strip():
            st.warning("Please write a sentence first.")
        else:
            with st.spinner("Checking grammar and word usage..."):
                try:
                    feedback = call_groq_chat([
                        {"role": "system", "content": learner_system_prompt()},
                        {"role": "user", "content": render_feedback_prompt(grammar_text, "Act as a grammar coach. Identify grammar, word choice, sentence structure, spelling and unnatural expressions.")}
                    ])
                    st.markdown("### Your correction")
                    st.markdown(feedback)
                    save_practice("Grammar Coach", st.session_state.target_language, grammar_text, feedback)
                except Exception as exc:
                    st.error(friendly_groq_error(exc))

# --------------------------- Vocabulary builder ---------------------------

elif page == "Vocabulary Builder":
    render_new_page_header("Vocabulary Builder", "Generate useful vocabulary from a topic and save words for later review.")
    vocab_topic = st.text_input("What topic do you want vocabulary for?", placeholder="e.g. university, interviews, daily routine, travel")
    vocab_count = st.slider("Number of words", 3, 10, 5)
    if st.button("Generate vocabulary"):
        if not vocab_topic.strip():
            st.warning("Enter a topic first.")
        else:
            prompt = f"""Create {vocab_count} useful {st.session_state.target_language} vocabulary items for the topic '{vocab_topic}'.
For each item give: word/phrase, meaning, Urdu meaning, Roman Urdu meaning, natural example sentence, and a short usage note.
Keep it appropriate for level {st.session_state.learner_level}. Clearly distinguish Urdu script and Roman Urdu."""
            with st.spinner("Building your vocabulary list..."):
                try:
                    result = call_groq_chat([
                        {"role": "system", "content": learner_system_prompt()},
                        {"role": "user", "content": prompt}
                    ])
                    st.session_state.generated_vocab = result
                except Exception as exc:
                    st.error(friendly_groq_error(exc))
    if st.session_state.get("generated_vocab"):
        st.markdown("### Your new vocabulary")
        st.markdown(st.session_state.generated_vocab)
        st.caption("To save an individual item, enter it below.")
    with st.form("save_vocab_form"):
        word_to_save = st.text_input("Word or phrase")
        word_meaning = st.text_input("Meaning / Urdu or Roman Urdu translation")
        word_example = st.text_area("Example sentence")
        save_vocab_clicked = st.form_submit_button("Save this word")
    if save_vocab_clicked:
        if not word_to_save.strip():
            st.warning("Enter a word or phrase.")
        else:
            try:
                added = save_word(word_to_save, word_meaning, word_example, selected_explanation_language())
                st.success("Vocabulary saved." if added else "This word is already in your saved list.")
            except Exception as exc:
                st.error(f"Could not save vocabulary: {exc}")
    st.markdown("### Saved vocabulary")
    try:
        saved_words = get_saved_words()
        if saved_words:
            for word, meaning, example, created_at in saved_words:
                with st.expander(word):
                    st.write(meaning or "Meaning not added")
                    if example:
                        st.caption(example)
                    st.caption(f"Saved: {created_at}")
        else:
            st.info("You have not saved any words yet.")
    except Exception as exc:
        st.warning(f"Saved vocabulary is not available: {exc}")

# --------------------------- Learning dashboard ---------------------------

elif page == "My Learning Dashboard":
    render_new_page_header("My Learning Dashboard", "Review saved practice activity and vocabulary from this app's SQLite database.")
    try:
        sessions = get_saved_sessions()
        saved_words = get_saved_words()
        c1, c2, c3 = st.columns(3)
        c1.metric("Saved practice sessions", len(sessions))
        c2.metric("Vocabulary saved", len(saved_words))
        c3.metric("Practice days", len({s[4][:10] for s in sessions if s[4]}))
        if sessions:
            st.markdown("### Recent practice")
            for session_type, language, user_text, feedback, created_at in sessions[:15]:
                with st.expander(f"{session_type} · {language or '—'} · {created_at}"):
                    st.markdown("**Your input**")
                    st.write(user_text or "—")
                    st.markdown("**Feedback / result**")
                    st.write(feedback or "—")
        else:
            st.info("Your practice history will appear here after you complete a conversation, translation or correction.")
        if saved_words:
            st.markdown("### Saved vocabulary")
            st.write(", ".join(row[0] for row in saved_words))
    except Exception as exc:
        st.error(f"Could not load dashboard data: {exc}")
    st.caption("SQLite stores data on the app's local filesystem. Streamlit Community Cloud storage may be temporary across app restarts or redeployments; use a managed database for durable multi-user production storage.")

# --------------------------- Settings ---------------------------

elif page == "Settings":
    render_new_page_header("Learning Settings", "Choose your target language, current learning level and preferred explanation language.")
    with st.form("learning_settings_form"):
        target = st.selectbox("Target language", ["English", "Arabic"],
                              index=["English", "Arabic"].index(st.session_state.target_language))
        level = st.selectbox("Current level", LEVELS, index=LEVELS.index(st.session_state.learner_level))
        explanation = st.selectbox("Preferred explanation language", EXPLANATION_LANGUAGES,
                                   index=EXPLANATION_LANGUAGES.index(st.session_state.explanation_language))
        goals = st.multiselect("Learning goals", LEARNING_GOALS, default=st.session_state.learning_goals)
        save_settings = st.form_submit_button("Save learning preferences")
    if save_settings:
        st.session_state.target_language = target
        st.session_state.learner_level = level
        st.session_state.explanation_language = explanation
        st.session_state.learning_goals = goals
        st.success("Your learning preferences have been updated.")
    st.markdown("### Model configuration")
    st.caption(f"Chat model: {os.getenv('GROQ_MODEL', DEFAULT_GROQ_MODEL)}")
    st.caption(f"Whisper model: {os.getenv('GROQ_WHISPER_MODEL', GROQ_WHISPER_MODEL)}")
    st.caption("Set GROQ_MODEL, GROQ_WHISPER_MODEL and GROQ_FAST_WHISPER_MODEL in your local environment or Streamlit Secrets. API keys are never displayed.")
    if not get_api_key():
        st.warning("Groq API key is not configured yet.")
    else:
        st.success("Groq API key detected.")


# --------------------------- Footer ---------------------------

st.markdown("---")
st.markdown(
    "<div style='text-align:center;color:#9a7183;font-size:.85rem'>"
    "🌸 SpeakBloom AI · Learn at your pace · Practice with confidence"
    "</div>",
    unsafe_allow_html=True,
)
