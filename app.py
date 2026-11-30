
import os
import re
import io
import json
import base64
import hashlib
import secrets
import sqlite3
import datetime as dt
from typing import Optional

import requests
import streamlit as st
import streamlit.components.v1 as components

# Optional libraries
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

try:
    from docx import Document
except Exception:
    Document = None

try:
    import pandas as pd
except Exception:
    pd = None


# ============================================================
# APP CONFIGURATION
# ============================================================

APP_NAME = "NEXTGEN AI"
APP_AUTHOR = "Arav"
APP_TAGLINE = "Think Beyond Limits"
DB_PATH = "nextgen.db"

st.set_page_config(
    page_title=APP_NAME,
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded"
)

def get_secret(name, default=""):
    try:
        return st.secrets.get(name, os.getenv(name, default))
    except Exception:
        return os.getenv(name, default)


GROQ_API_KEY = get_secret("GROQ_API_KEY")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
OPENAI_API_KEY = get_secret("OPENAI_API_KEY")

TAVILY_API_KEY = get_secret("TAVILY_API_KEY")
FINNHUB_API_KEY = get_secret("FINNHUB_API_KEY")

CF_ACCOUNT_ID = get_secret("CLOUDFLARE_ACCOUNT_ID")
CF_API_TOKEN = get_secret("CLOUDFLARE_API_TOKEN")

GROQ_MODEL = get_secret(
    "GROQ_MODEL", "openai/gpt-oss-120b"
)
GEMINI_MODEL = get_secret(
    "GEMINI_MODEL", "gemini-3.5-flash"
)
OPENAI_MODEL = get_secret(
    "OPENAI_MODEL", "gpt-6.2-sol"
)

CUSTOM_API_KEY = get_secret("CUSTOM_API_KEY")
CUSTOM_API_BASE = get_secret("CUSTOM_API_BASE")
CUSTOM_MODEL = get_secret("CUSTOM_MODEL")


# ============================================================
# DATABASE
# ============================================================

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT,
            created_at TEXT,
            updated_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            role TEXT,
            content TEXT,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS creations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            kind TEXT,
            title TEXT,
            content TEXT,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            content TEXT,
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()


init_db()


# ============================================================
# PASSWORD SECURITY
# ============================================================

def hash_password(password):
    salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        150000
    ).hex()
    return salt + ":" + hashed


def verify_password(password, stored):
    try:
        salt, original = stored.split(":")
        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            150000
        ).hex()
        return secrets.compare_digest(new_hash, original)
    except Exception:
        return False


# ============================================================
# SESSION STATE
# ============================================================

defaults = {
    "logged_in": False,
    "user_id": None,
    "username": "Guest",
    "guest": True,
    "chat_id": None,
    "page": "Chat",
    "messages": [],
    "provider": "Auto",
    "search_query": "",
    "uploaded_text": "",
    "uploaded_name": "",
    "notice": ""
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ============================================================
# DATABASE HELPERS
# ============================================================

def create_user(username, password):
    conn = db()
    try:
        conn.execute(
            "INSERT INTO users(username,password,created_at) VALUES(?,?,?)",
            (
                username.strip(),
                hash_password(password),
                dt.datetime.now().isoformat()
            )
        )
        conn.commit()
        return True, "Account created successfully."
    except sqlite3.IntegrityError:
        return False, "This username is already registered."
    finally:
        conn.close()


def login_user(username, password):
    conn = db()
    row = conn.execute(
        "SELECT * FROM users WHERE username=?",
        (username.strip(),)
    ).fetchone()
    conn.close()

    if row and verify_password(password, row["password"]):
        st.session_state.logged_in = True
        st.session_state.guest = False
        st.session_state.user_id = row["id"]
        st.session_state.username = row["username"]
        return True

    return False


def create_chat(title="New Chat"):
    if st.session_state.guest:
        return None

    now = dt.datetime.now().isoformat()
    conn = db()
    cur = conn.cursor()

    cur.execute(
        """
        INSERT INTO chats(user_id,title,created_at,updated_at)
        VALUES(?,?,?,?)
        """,
        (st.session_state.user_id, title, now, now)
    )

    chat_id = cur.lastrowid
    conn.commit()
    conn.close()
    return chat_id


def save_message(chat_id, role, content):
    if not chat_id:
        return

    conn = db()
    conn.execute(
        """
        INSERT INTO messages(chat_id,role,content,created_at)
        VALUES(?,?,?,?)
        """,
        (
            chat_id,
            role,
            content,
            dt.datetime.now().isoformat()
        )
    )

    conn.execute(
        "UPDATE chats SET updated_at=? WHERE id=?",
        (dt.datetime.now().isoformat(), chat_id)
    )

    conn.commit()
    conn.close()


def load_messages(chat_id):
    conn = db()
    rows = conn.execute(
        "SELECT role,content FROM messages WHERE chat_id=? ORDER BY id",
        (chat_id,)
    ).fetchall()
    conn.close()

    return [
        {"role": row["role"], "content": row["content"]}
        for row in rows
    ]


def get_chats():
    if st.session_state.guest:
        return []

    conn = db()
    rows = conn.execute(
        """
        SELECT * FROM chats
        WHERE user_id=?
        ORDER BY updated_at DESC
        """,
        (st.session_state.user_id,)
    ).fetchall()
    conn.close()
    return rows


def save_creation(kind, title, content):
    if st.session_state.guest:
        return

    conn = db()
    conn.execute(
        """
        INSERT INTO creations(user_id,kind,title,content,created_at)
        VALUES(?,?,?,?,?)
        """,
        (
            st.session_state.user_id,
            kind,
            title,
            content,
            dt.datetime.now().isoformat()
        )
    )
    conn.commit()
    conn.close()


def get_creations():
    if st.session_state.guest:
        return []

    conn = db()
    rows = conn.execute(
        """
        SELECT * FROM creations
        WHERE user_id=?
        ORDER BY id DESC
        """,
        (st.session_state.user_id,)
    ).fetchall()
    conn.close()
    return rows


def add_favorite(content):
    if st.session_state.guest:
        return

    conn = db()
    conn.execute(
        "INSERT INTO favorites(user_id,content,created_at) VALUES(?,?,?)",
        (
            st.session_state.user_id,
            content,
            dt.datetime.now().isoformat()
        )
    )
    conn.commit()
    conn.close()


def get_favorites():
    if st.session_state.guest:
        return []

    conn = db()
    rows = conn.execute(
        "SELECT * FROM favorites WHERE user_id=? ORDER BY id DESC",
        (st.session_state.user_id,)
    ).fetchall()
    conn.close()
    return rows


# ============================================================
# PREMIUM UI
# ============================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');

:root {
    --bg: #080914;
    --panel: #111326;
    --panel2: #171a32;
    --purple: #8657ff;
    --blue: #398bff;
    --text: #f5f5ff;
    --muted: #a3a6c2;
}

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background:
        radial-gradient(ellipse at 15% 0%, #25205a 0%, transparent 35%),
        radial-gradient(ellipse at 90% 10%, #14264b 0%, transparent 32%),
        var(--bg);
    color: var(--text);
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1450px;
    padding-top: 1.5rem;
    padding-bottom: 3rem;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #111326, #0b0d1b);
    border-right: 1px solid #292b48;
}

[data-testid="stSidebar"] * {
    color: #f3f3ff;
}

.brand {
    font-size: 25px;
    font-weight: 900;
    letter-spacing: -1px;
    background: linear-gradient(90deg,#a98aff,#54a7ff);
    -webkit-background-clip: text;
    color: transparent;
}

.brand-small {
    color: #a5a7c2;
    font-size: 11px;
    letter-spacing: 2px;
    margin-top: -5px;
}

.hero {
    padding: 45px 25px;
    border: 1px solid #34365e;
    border-radius: 25px;
    background:
        radial-gradient(circle at 80% 20%, #47308b 0%, transparent 38%),
        linear-gradient(125deg,#191735,#111b36);
    box-shadow: 0 20px 65px #0005;
    margin-bottom: 25px;
}

.hero h1 {
    font-size: clamp(34px,5vw,55px);
    font-weight: 900;
    letter-spacing: -2px;
    margin-bottom: 8px;
}

.gradient-text {
    background: linear-gradient(90deg,#b18cff,#64b7ff);
    -webkit-background-clip: text;
    color: transparent;
}

.hero p {
    color: #c0c2dc;
    font-size: 15px;
}

.section-title {
    font-size: 21px;
    font-weight: 800;
    margin: 25px 0 14px;
}

.feature-card {
    background: linear-gradient(145deg,#1a1c38,#111326);
    border: 1px solid #303252;
    border-radius: 18px;
    padding: 20px;
    min-height: 145px;
    transition: .2s ease;
}

.feature-card:hover {
    border-color: #8c6aff;
    transform: translateY(-3px);
}

.feature-icon {
    font-size: 27px;
    margin-bottom: 12px;
}

.feature-name {
    font-weight: 800;
    font-size: 16px;
}

.feature-desc {
    font-size: 12px;
    color: #aeb1ce;
    margin-top: 6px;
}

div.stButton > button {
    border-radius: 12px;
    border: 1px solid #37395f;
    background: linear-gradient(120deg,#252448,#1a2a4d);
    color: white;
    font-weight: 650;
    transition: .2s;
}

div.stButton > button:hover {
    border-color: #9b7aff;
    color: white;
    background: linear-gradient(120deg,#453080,#234c85);
}

.stTextInput input, .stTextArea textarea,
.stSelectbox div[data-baseweb="select"] {
    background: #15172c !important;
    color: white !important;
    border-color: #36385b !important;
    border-radius: 12px !important;
}

[data-testid="stChatMessage"] {
    background: #14162a;
    border: 1px solid #292b48;
    border-radius: 16px;
    padding: 15px;
}

[data-testid="stChatInput"] {
    border: 1px solid #48416f;
    border-radius: 18px;
    background: #15172a;
}

[data-testid="stChatInput"] textarea {
    color: white !important;
}

hr {
    border-color: #292b48;
}

.small-muted {
    color: #a5a7c2;
    font-size: 12px;
}

.status {
    display: inline-block;
    border: 1px solid #34365e;
    background: #191b35;
    padding: 6px 10px;
    border-radius: 20px;
    color: #c9c9e6;
    font-size: 11px;
    margin-right: 5px;
}
</style>
""", unsafe_allow_html=True)


# ============================================================
# AUTHENTICATION SCREEN
# ============================================================

def auth_screen():
    st.markdown(
        f"""
        <div class="hero">
            <div class="brand">{APP_NAME}</div>
            <h1>Welcome to <span class="gradient-text">NEXTGEN AI</span></h1>
            <p>Your intelligent workspace. {APP_TAGLINE}.</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    left, right = st.columns([1.2, 1])

    with left:
        st.markdown("### ✦ Your AI workspace")
        st.write("Chat, research, understand documents and create images in one place.")
        st.markdown("""
        - Intelligent AI chat
        - Web research when useful
        - Document understanding
        - Image creation
        - Saved conversations
        """)

    with right:
        login_tab, signup_tab = st.tabs(["Login", "Create Account"])

        with login_tab:
            username = st.text_input("Username", key="login_user")
            password = st.text_input(
                "Password", type="password", key="login_pass"
            )

            if st.button("Login", use_container_width=True):
                if login_user(username, password):
                    st.success("Login successful!")
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")

        with signup_tab:
            new_user = st.text_input("Choose username", key="new_user")
            new_pass = st.text_input(
                "Create password", type="password", key="new_pass"
            )
            confirm = st.text_input(
                "Confirm password", type="password", key="confirm_pass"
            )

            if st.button("Create Account", use_container_width=True):
                if len(new_user.strip()) < 3:
                    st.error("Username must have at least 3 characters.")
                elif len(new_pass) < 8:
                    st.error("Use a password with at least 8 characters.")
                elif new_pass != confirm:
                    st.error("Passwords do not match.")
                else:
                    ok, message = create_user(new_user, new_pass)
                    if ok:
                        st.success(message + " Please log in.")
                    else:
                        st.error(message)

        st.divider()

        if st.button("Continue as Guest", use_container_width=True):
            st.session_state.logged_in = True
            st.session_state.guest = True
            st.session_state.user_id = None
            st.session_state.username = "Guest"
            st.rerun()


if not st.session_state.logged_in:
    auth_screen()
    st.stop()


# ============================================================
# CHAT HELPERS
# ============================================================

def start_new_chat():
    st.session_state.chat_id = create_chat()
    st.session_state.messages = []
    st.session_state.page = "Chat"


def ensure_chat():
    if st.session_state.chat_id is None:
        st.session_state.chat_id = create_chat()


def add_message(role, content):
    st.session_state.messages.append(
        {"role": role, "content": content}
    )
    save_message(st.session_state.chat_id, role, content)


# ============================================================
# DOCUMENT EXTRACTION
# ============================================================

def extract_document(uploaded_file):
    if uploaded_file is None:
        return ""

    name = uploaded_file.name.lower()

    try:
        raw = uploaded_file.getvalue()

        if name.endswith(".txt") or name.endswith(".md"):
            return raw.decode("utf-8", errors="ignore")

        if name.endswith(".pdf") and PdfReader:
            reader = PdfReader(io.BytesIO(raw))
            return "\n".join(
                page.extract_text() or "" for page in reader.pages
            )

        if name.endswith(".docx") and Document:
            document = Document(io.BytesIO(raw))
            return "\n".join(p.text for p in document.paragraphs)

        if name.endswith(".csv") and pd:
            frame = pd.read_csv(io.BytesIO(raw))
            return frame.head(100).to_string()

        if name.endswith(".xlsx") and pd:
            frame = pd.read_excel(io.BytesIO(raw))
            return frame.head(100).to_string()

        return "This file type is not supported by the document reader."

    except Exception as exc:
        return "Could not read this document: " + str(exc)


# ============================================================
# WEB SEARCH
# ============================================================

def should_search(text):
    patterns = [
        "latest", "today", "current", "news", "price",
        "weather", "recent", "right now", "2026",
        "अभी", "आज", "ताजा", "लेटेस्ट", "समाचार",
        "कितना है", "कौन है", "इस समय"
    ]

    low = text.lower()
    return any(word in low for word in patterns)


def web_search(query):
    if not TAVILY_API_KEY:
        return ""

    try:
        response = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": TAVILY_API_KEY,
                "query": query,
                "search_depth": "basic",
                "max_results": 5
            },
            timeout=25
        )

        response.raise_for_status()
        data = response.json()

        results = []
        for item in data.get("results", []):
            results.append(
                f"Title: {item.get('title','')}\n"
                f"URL: {item.get('url','')}\n"
                f"Content: {item.get('content','')}"
            )

        return "\n\n".join(results)

    except Exception:
        return ""


# ============================================================
# AI PROVIDERS
# ============================================================

SYSTEM_PROMPT = """
You are NEXTGEN AI, a helpful, accurate and thoughtful AI assistant.
Answer in the language used by the user.
Be clear, useful and honest.
Never invent web sources, facts, API results or capabilities.
Use simple explanations when the user asks for them.
"""



import time

# Keep requests small to prevent oversized API payloads.
MAX_USER_PROMPT_CHARS = 10000
MAX_HISTORY_CHARS = 4500
MAX_MESSAGE_CHARS = 2500


def compact_messages(user_prompt, history):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Limit the current prompt.
    user_prompt = str(user_prompt)[:MAX_USER_PROMPT_CHARS]

    # Keep only recent conversation messages.
    recent = history[-6:]
    selected = []
    remaining = MAX_HISTORY_CHARS

    for item in reversed(recent):
        role = item.get("role")
        content = str(item.get("content", ""))

        if role not in ("user", "assistant") or remaining <= 0:
            continue

        content = content[-min(MAX_MESSAGE_CHARS, remaining):]
        if content.strip():
            selected.append({
                "role": role,
                "content": content
            })
            remaining -= len(content)

    messages.extend(reversed(selected))
    messages.append({"role": "user", "content": user_prompt})

    return messages


def post_with_retry(url, headers, payload, timeout=90):
    last_error = None

    for attempt in range(3):
        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=timeout
            )

            # Retry temporary server errors only.
            if response.status_code in (502, 503, 504):
                last_error = RuntimeError(
                    f"Temporary server error {response.status_code}"
                )
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue

            response.raise_for_status()
            return response

        except requests.exceptions.HTTPError:
            raise
        except requests.exceptions.RequestException as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(f"Provider request failed: {last_error}")


def call_openai_compatible(api_key, base_url, model, messages):
    if not api_key:
        raise RuntimeError("API key is missing.")

    response = post_with_retry(
        base_url.rstrip("/") + "/chat/completions",
        {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        {
            "model": model,
            "messages": messages,
            "temperature": 0.7
        }
    )

    data = response.json()

    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("Unexpected response from AI provider.")


def call_gemini(messages):
    if not GEMINI_API_KEY:
        raise RuntimeError("Gemini API key is missing.")

    contents = []

    for message in messages:
        if message["role"] == "system":
            continue

        role = "model" if message["role"] == "assistant" else "user"

        contents.append({
            "role": role,
            "parts": [{"text": message["content"]}]
        })

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + GEMINI_MODEL
        + ":generateContent"
    )

    response = post_with_retry(
        url,
        {
            "Content-Type": "application/json",
            "x-goog-api-key": GEMINI_API_KEY
        },
        {
            "systemInstruction": {
                "parts": [{"text": SYSTEM_PROMPT}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": 0.7
            }
        }
    )

    data = response.json()

    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError(
            "Gemini returned no usable answer. Check model availability or quota."
        )


def ask_ai(user_prompt, history, provider="Auto"):
    messages = compact_messages(user_prompt, history)

    if provider == "Groq":
        providers = ["Groq"]
    elif provider == "Gemini":
        providers = ["Gemini"]
    elif provider == "OpenAI":
        providers = ["OpenAI"]
    else:
        providers = ["Groq", "Gemini", "OpenAI", "Custom"]

    errors = []

    for name in providers:
        try:
            if name == "Groq" and GROQ_API_KEY:
                answer = call_openai_compatible(
                    GROQ_API_KEY,
                    "https://api.groq.com/openai/v1",
                    GROQ_MODEL,
                    messages
                )
                return answer, "Groq"

            elif name == "Gemini" and GEMINI_API_KEY:
                answer = call_gemini(messages)
                return answer, "Gemini"

            elif name == "OpenAI" and OPENAI_API_KEY:
                answer = call_openai_compatible(
                    OPENAI_API_KEY,
                    "https://api.openai.com/v1",
                    OPENAI_MODEL,
                    messages
                )
                return answer, "OpenAI"

            elif (
                name == "Custom"
                and CUSTOM_API_KEY
                and CUSTOM_API_BASE
                and CUSTOM_MODEL
            ):
                answer = call_openai_compatible(
                    CUSTOM_API_KEY,
                    CUSTOM_API_BASE,
                    CUSTOM_MODEL,
                    messages
                )
                return answer, "Custom API"

        except requests.exceptions.HTTPError as exc:
            response = exc.response
            status = response.status_code if response is not None else "HTTP"
            detail = response.text[:500] if response is not None else str(exc)

            if status == 413:
                errors.append(
                    f"{name}: Payload too large. Request was limited, "
                    "but this provider still rejected it."
                )
            elif status == 429:
                errors.append(
                    f"{name}: Rate limit or quota exceeded (429). "
                    "Check provider usage and billing."
                )
            else:
                errors.append(f"{name}: HTTP {status}: {detail}")

        except Exception as exc:
            errors.append(f"{name}: {str(exc)[:500]}")

    if not errors:
        return (
            "No configured AI provider is available. Check your API keys.",
            "Unavailable"
        )

    return (
        "NEXTGEN AI could not get a response.\n\n"
        + "\n".join(errors),
        "Provider error"
    )


def ask_ai(user_prompt, history, provider="Auto"):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    for item in history[-16:]:
        if item["role"] in ("user", "assistant"):
            messages.append({
                "role": item["role"],
                "content": item["content"]
            })

    messages.append({
        "role": "user",
        "content": user_prompt
    })

    providers = []

    if provider == "Groq":
        providers = ["Groq"]
    elif provider == "Gemini":
        providers = ["Gemini"]
    elif provider == "OpenAI":
        providers = ["OpenAI"]
    else:
        providers = ["Groq", "Gemini", "OpenAI", "Custom"]

    errors = []

    for name in providers:
        try:
            if name == "Groq" and GROQ_API_KEY:
                answer = call_openai_compatible(
                    GROQ_API_KEY,
                    "https://api.groq.com/openai/v1",
                    GROQ_MODEL,
                    messages
                )
                return answer, "Groq"

            if name == "Gemini" and GEMINI_API_KEY:
                return call_gemini(messages), "Gemini"

            if name == "OpenAI" and OPENAI_API_KEY:
                answer = call_openai_compatible(
                    OPENAI_API_KEY,
                    "https://api.openai.com/v1",
                    OPENAI_MODEL,
                    messages
                )
                return answer, "OpenAI"

            if (
                name == "Custom"
                and CUSTOM_API_KEY
                and CUSTOM_API_BASE
                and CUSTOM_MODEL
            ):
                answer = call_openai_compatible(
                    CUSTOM_API_KEY,
                    CUSTOM_API_BASE,
                    CUSTOM_MODEL,
                    messages
                )
                return answer, "Custom API"

        except Exception as exc:
            errors.append(name + ": " + str(exc))

    if not errors:
        return (
            "No AI provider is configured. Add a Groq, Gemini or OpenAI API key in Streamlit Secrets.",
            "Unavailable"
        )

    return (
        "I could not get a response from the configured AI providers.\n\n"
        + "\n".join(errors),
        "Provider error"
    )


# ============================================================
# IMAGE GENERATION
# ============================================================

def generate_image(prompt, ratio):
    if not CF_ACCOUNT_ID or not CF_API_TOKEN:
        return None, "Cloudflare credentials are missing."

    dimensions = {
        "1:1": (1024, 1024),
        "16:9": (1360, 768),
        "9:16": (768, 1360)
    }

    width, height = dimensions.get(ratio, (1024, 1024))

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    )

    try:
        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {CF_API_TOKEN}",
                "Content-Type": "application/json"
            },
            json={
                "prompt": prompt,
                "width": width,
                "height": height
            },
            timeout=180
        )

        response.raise_for_status()

        content_type = response.headers.get("content-type", "")

        if "image/" in content_type:
            return response.content, None

        data = response.json()
        result = data.get("result", {})

        if isinstance(result, dict) and result.get("image"):
            return base64.b64decode(result["image"]), None

        return None, "The image provider returned an unexpected response."

    except Exception as exc:
        return None, str(exc)


# ============================================================
# STOCK LOOKUP
# ============================================================

def get_stock(symbol):
    if not FINNHUB_API_KEY:
        return None, "Finnhub API key is missing."

    try:
        response = requests.get(
            "https://finnhub.io/api/v1/quote",
            params={
                "symbol": symbol.upper(),
                "token": FINNHUB_API_KEY
            },
            timeout=20
        )

        response.raise_for_status()
        data = response.json()

        if not data or not data.get("c"):
            return None, "No quote data found for this symbol."

        return data, None

    except Exception as exc:
        return None, str(exc)


# ============================================================
# SIDEBAR
# ============================================================

with st.sidebar:
    st.markdown(
        f"""
        <div class="brand">✦ {APP_NAME}</div>
        <div class="brand-small">THINK BEYOND LIMITS</div>
        """,
        unsafe_allow_html=True
    )

    st.write("")

    if st.button("＋  New Chat", use_container_width=True):
        start_new_chat()
        st.rerun()

    st.divider()

    st.markdown("**WORKSPACE**")

    navigation = [
        ("Chat", "✦  AI Chat"),
        ("Explore", "◈  Explore"),
        ("History", "◷  Chat History"),
        ("Creations", "▧  My Creations"),
        ("Favorites", "♡  Favorites"),
        
("Learning Hub", "📚  Learning Hub"),

        ("About", "ⓘ  About")
    ]

    for page_name, label in navigation:
        if st.button(label, use_container_width=True):
            st.session_state.page = page_name
            st.rerun()

    st.divider()

    st.markdown("**SEARCH CHATS**")
    chat_search = st.text_input(
        "Search your conversations",
        label_visibility="collapsed",
        placeholder="Search history..."
    )

    if chat_search:
        matches = [
            chat for chat in get_chats()
            if chat_search.lower() in (chat["title"] or "").lower()
        ]
        for chat in matches[:5]:
            if st.button(
                "▸ " + (chat["title"] or "Untitled")[:28],
                key="search_chat_" + str(chat["id"]),
                use_container_width=True
            ):
                st.session_state.chat_id = chat["id"]
                st.session_state.messages = load_messages(chat["id"])
                st.session_state.page = "Chat"
                st.rerun()

    st.divider()

    st.markdown(
        f"""
        <div style="padding:12px;background:#191b35;border-radius:14px;">
            <b>◉ {st.session_state.username}</b><br>
            <span class="small-muted">
                {"Guest workspace" if st.session_state.guest else "Personal workspace"}
            </span>
        </div>
        """,
        unsafe_allow_html=True
    )

    if st.button("Log out", use_container_width=True):
        for key in defaults:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()


# ============================================================
# PAGE: CHAT
# ============================================================

def render_chat_page():
    messages = st.session_state.messages

    if not messages:
        st.markdown(
            f"""
            <div class="hero">
                <div class="status">✦ NEXTGEN AI</div>
                <h1>Think <span class="gradient-text">Beyond Limits.</span></h1>
                <p>
                    Hello {st.session_state.username}. What would you like
                    to create, learn or explore today?
                </p>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="section-title">Explore your AI workspace</div>',
            unsafe_allow_html=True
        )

        cards = [
            ("✦", "AI Chat", "Ask questions and solve problems."),
            ("◈", "Image Studio", "Create images from text prompts."),
            ("▤", "Document AI", "Understand your documents."),
            ("⌕", "Web Research", "Research topics using the web."),
        ]

        columns = st.columns(4)

        for col, card in zip(columns, cards):
            with col:
                st.markdown(
                    f"""
                    <div class="feature-card">
                        <div class="feature-icon">{card[0]}</div>
                        <div class="feature-name">{card[1]}</div>
                        <div class="feature-desc">{card[2]}</div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

        st.write("")

        quick1, quick2, quick3 = st.columns(3)

        with quick1:
            if st.button("✍️ Help me write", use_container_width=True):
                st.session_state.quick_prompt = "Help me write something useful."
        with quick2:
            if st.button("📚 Explain a topic", use_container_width=True):
                st.session_state.quick_prompt = "Explain a difficult topic simply."
        with quick3:
            if st.button("💡 Give me ideas", use_container_width=True):
                st.session_state.quick_prompt = "Give me some creative ideas."

    else:
        for index, message in enumerate(messages):
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

                if message["role"] == "assistant":
                    col1, col2, col3 = st.columns([1, 1, 5])

                    with col1:
                        st.download_button(
                            "Download",
                            data=message["content"],
                            file_name="nextgen_response.txt",
                            mime="text/plain",
                            key=f"download_{index}"
                        )

                    with col2:
                        if st.button("Favorite", key=f"favorite_{index}"):
                            add_favorite(message["content"])
                            st.success("Saved to Favorites.")

                    with col3:
                        components.html(
                            f"""
                            <button onclick="speakText()"
                            style="background:#242644;color:white;
                            border:1px solid #555;border-radius:8px;
                            padding:7px 12px;cursor:pointer;">
                            🔊 Read aloud
                            </button>
                            <script>
                            function speakText() {{
                                const text = {json.dumps(message["content"])};
                                if ('speechSynthesis' in window) {{
                                    window.speechSynthesis.cancel();
                                    const utterance = new SpeechSynthesisUtterance(text);
                                    window.speechSynthesis.speak(utterance);
                                }}
                            }}
                            </script>
                            """,
                            height=45
                        )

    st.divider()

    st.markdown("**Choose a workspace tool**")

    tool = st.selectbox(
        "Workspace",
        [
            "AI Chat",
            "Image Generation",
            "Document AI",
            "Stock Market"
        ],
        label_visibility="collapsed"
    )

    if tool == "Image Generation":
        ratio = st.selectbox(
            "Image aspect ratio",
            ["1:1", "16:9", "9:16"]
        )

        image_prompt = st.text_area(
            "Describe the image you want",
            placeholder="A cinematic futuristic city at sunset..."
        )

        if st.button("Generate Image", use_container_width=True):
            if not image_prompt.strip():
                st.warning("Please enter an image prompt.")
            else:
                with st.spinner("Creating your image..."):
                    image_bytes, error = generate_image(
                        image_prompt, ratio
                    )

                if image_bytes:
                    st.image(image_bytes, use_container_width=True)
                    st.download_button(
                        "Download Image",
                        data=image_bytes,
                        file_name="nextgen_image.png",
                        mime="image/png"
                    )
                    save_creation(
                        "Image",
                        image_prompt[:60],
                        "Generated image"
                    )
                else:
                    st.error(error)

    elif tool == "Document AI":
        uploaded = st.file_uploader(
            "Upload PDF, DOCX, TXT, CSV or XLSX",
            type=["pdf", "docx", "txt", "md", "csv", "xlsx"]
        )

        if uploaded:
            extracted = extract_document(uploaded)
            st.session_state.uploaded_text = extracted
            st.session_state.uploaded_name = uploaded.name
            st.success("Document loaded: " + uploaded.name)

            st.text_area(
                "Extracted document preview",
                extracted[:5000],
                height=180
            )

            if st.button("Summarize Document"):
                prompt = (
                    "Summarize this document clearly:\n\n"
                    + extracted[:18000]
                )
                process_user_message(prompt)

    elif tool == "Stock Market":
        symbol = st.text_input(
            "Stock symbol",
            placeholder="AAPL, MSFT, RELIANCE.NS"
        )

        if st.button("Get Stock Quote"):
            if symbol.strip():
                data, error = get_stock(symbol.strip())

                if data:
                    a, b, c = st.columns(3)
                    a.metric("Current", data.get("c"))
                    b.metric("Previous Close", data.get("pc"))
                    c.metric("Change", round(
                        data.get("c", 0) - data.get("pc", 0), 2
                    ))
                else:
                    st.error(error)

    # Chat input
    prompt = st.chat_input("Message NEXTGEN AI...")

    if "quick_prompt" in st.session_state:
        quick = st.session_state.pop("quick_prompt")
        process_user_message(quick)
        st.rerun()

    if prompt:
        process_user_message(prompt)
        st.rerun()


# ============================================================
# MESSAGE PROCESSING
# ============================================================

def process_user_message(prompt):
    ensure_chat()

    full_prompt = prompt

    if st.session_state.uploaded_text:
        full_prompt += (
            "\n\nAttached document: "
            + st.session_state.uploaded_name
            + "\n"
            + st.session_state.uploaded_text[:18000]
        )

    add_message("user", prompt)

    search_context = ""

    if should_search(prompt):
        search_context = web_search(prompt)

    if search_context:
        full_prompt += (
            "\n\nThe following are web search results. "
            "Use them as supporting context and do not invent details:\n"
            + search_context[:12000]
        )

    history = st.session_state.messages[:-1]

    with st.spinner("NEXTGEN AI is thinking..."):
        answer, provider_name = ask_ai(
            full_prompt,
            history,
            st.session_state.provider
        )

    if search_context:
        answer += "\n\n---\n*Web research was used as supporting context.*"

    add_message("assistant", answer)

    if len(st.session_state.messages) == 2 and not st.session_state.guest:
        title = re.sub(r"\s+", " ", prompt).strip()[:55]
        conn = db()
        conn.execute(
            "UPDATE chats SET title=? WHERE id=?",
            (title or "New Chat", st.session_state.chat_id)
        )
        conn.commit()
        conn.close()


# ============================================================
# PAGE: EXPLORE
# ============================================================

def render_explore():
    st.markdown("## ◈ Explore NEXTGEN AI")
    st.write("Your tools, organized in one intelligent workspace.")

    features = [
        ("✦ AI Chat", "Ask questions, learn and brainstorm."),
        ("▧ Image Studio", "Generate images with Cloudflare FLUX."),
        ("▤ Document AI", "Read and summarize supported documents."),
        ("⌕ Web Research", "Use web search when current information is needed."),
        ("▥ Stock Market", "Look up supported stock quotes."),
        ("⌘ Code Assistant", "Ask AI to explain or write code.")
    ]

    cols = st.columns(3)

    for i, feature in enumerate(features):
        with cols[i % 3]:
            st.markdown(
                f"""
                <div class="feature-card">
                    <div class="feature-icon">{feature[0]}</div>
                    <div class="feature-name">{feature[1]}</div>
                    <div class="feature-desc">{feature[2]}</div>
                </div>
                """,
                unsafe_allow_html=True
            )

    st.write("")
    if st.button("Start chatting", use_container_width=True):
        st.session_state.page = "Chat"
        st.rerun()

def render_learning_hub():
    import streamlit as st
    import streamlit.components.v1 as components
    import json

    st.markdown("""
    <style>
    .lh-hero {
        padding: 26px;
        border-radius: 18px;
        background: linear-gradient(120deg,#24134b,#172b62);
        border: 1px solid #51418b;
        margin-bottom: 20px;
    }
    .lh-hero h1 {color:white; margin-bottom:5px;}
    .lh-hero p {color:#ded9ff; margin:0;}
    </style>
    <div class="lh-hero">
      <h1>📚 Learning Hub</h1>
      <p>Learn anything. Prepare for exams. Improve every day.</p>
    </div>
    """, unsafe_allow_html=True)

    st.subheader("🎯 Choose Your Learning Path")

    path = st.selectbox(
        "What do you want to learn?",
        [
            "School Study",
            "College / University",
            "Competitive Exam Preparation",
            "Open Learning / New Skills",
            "Language Learning"
        ]
    )

    boards = [
        "CBSE", "ICSE", "ISC", "NIOS",
        "Bihar Board", "UP Board", "Jharkhand Board",
        "West Bengal Board", "Maharashtra Board",
        "Rajasthan Board", "MP Board", "Punjab Board",
        "Haryana Board", "Gujarat Board", "Odisha Board",
        "Chhattisgarh Board", "Uttarakhand Board",
        "Himachal Pradesh Board", "Assam Board",
        "Tamil Nadu Board", "Karnataka Board",
        "Kerala Board", "Andhra Pradesh Board",
        "Telangana Board", "Goa Board", "Other Indian Board"
    ]

    exams = {
        "Engineering": [
            "JEE Main", "JEE Advanced", "BITSAT", "State Engineering Entrance"
        ],
        "Medical": [
            "NEET UG", "NEET PG", "AIIMS INI-CET"
        ],
        "University Entrance": [
            "CUET UG", "CUET PG", "IIT JAM"
        ],
        "Government Jobs": [
            "UPSC Civil Services", "BPSC", "State PSC",
            "SSC CGL", "SSC CHSL", "SSC MTS", "SSC GD", "SSC CPO"
        ],
        "Banking": [
            "IBPS PO", "IBPS Clerk", "SBI PO", "SBI Clerk", "RBI Exams"
        ],
        "Railways": [
            "RRB NTPC", "RRB Group D", "RRB ALP", "RRB Technician"
        ],
        "Defence": [
            "NDA", "CDS", "AFCAT", "Agniveer"
        ],
        "Teaching": [
            "CTET", "State TET", "UGC NET", "CSIR NET", "KVS", "DSSSB"
        ],
        "Law": [
            "CLAT", "AILET", "Judiciary Exams"
        ],
        "Management": [
            "CAT", "XAT", "MAT", "CMAT"
        ],
        "Professional Courses": [
            "CA", "CMA", "CS", "GATE"
        ],
        "Design and Architecture": [
            "NIFT", "NID", "UCEED", "CEED", "NATA"
        ],
        "Olympiads and Scholarships": [
            "SOF Olympiad", "NSO", "IMO", "NTSE-style Scholarship Practice",
            "School Scholarship Exams"
        ]
    }

    # SCHOOL STUDY
    if path == "School Study":
        st.markdown("### 🏫 Indian School Education")

        board = st.selectbox("Select Board", boards)
        standard = st.selectbox(
            "Select Class",
            [f"Class {i}" for i in range(1, 13)]
        )

        subjects = [
            "Mathematics", "Science", "English", "Hindi",
            "Social Science", "History", "Geography", "Civics",
            "Economics", "Sanskrit", "Computer Science",
            "Artificial Intelligence", "Environmental Studies",
            "Physics", "Chemistry", "Biology", "Accountancy",
            "Business Studies", "Political Science", "Other Subject"
        ]

        subject = st.selectbox("Select Subject", subjects)

        stream = "Not applicable"
        if standard in ["Class 11", "Class 12"]:
            stream = st.selectbox(
                "Select Stream",
                [
                    "Science - PCM",
                    "Science - PCB",
                    "Science - PCMB",
                    "Commerce",
                    "Humanities / Arts",
                    "Vocational",
                    "Not decided"
                ]
            )

        chapter = st.text_input(
            "Chapter / Topic",
            placeholder="Example: Integers, Electricity, Photosynthesis..."
        )

        st.caption("You can also enter a question or paste a paragraph.")

    # COLLEGE
    elif path == "College / University":
        st.markdown("### 🎓 College and University Learning")

        course = st.text_input(
            "Course / Degree",
            placeholder="Example: B.Tech, B.Sc, B.Com, BA, BCA..."
        )
        year = st.selectbox(
            "Year / Semester",
            ["Not specified", "1st Year", "2nd Year", "3rd Year",
             "4th Year", "Semester 1", "Semester 2", "Other"]
        )
        subject = st.text_input("Subject")
        chapter = st.text_input("Topic / Unit")

    # COMPETITIVE EXAMS
    elif path == "Competitive Exam Preparation":
        st.markdown("### 🏆 Indian Competitive Exams")

        category = st.selectbox("Exam Category", list(exams.keys()))
        exam = st.selectbox("Choose Exam", exams[category] + ["Other / Custom Exam"])

        if exam == "Other / Custom Exam":
            exam = st.text_input("Enter your exam name")

        subject = st.text_input("Subject / Section")
        chapter = st.text_input(
            "Topic",
            placeholder="Example: Algebra, Polity, Biology..."
        )

    # OPEN LEARNING
    elif path == "Open Learning / New Skills":
        st.markdown("### 🚀 Explore New Skills")

        subject = st.selectbox(
            "Choose a Learning Area",
            [
                "Python Programming",
                "Web Development",
                "Artificial Intelligence",
                "Machine Learning",
                "Robotics",
                "Cyber Safety",
                "Science",
                "Astronomy",
                "Mathematics",
                "Physics",
                "Chemistry",
                "Biology",
                "History",
                "Geography",
                "Finance Basics",
                "Communication Skills",
                "Creative Writing",
                "Other"
            ]
        )
        chapter = st.text_input("What do you want to learn?")

    # LANGUAGE LEARNING
    else:
        st.markdown("### 🌐 Language Learning")

        subject = st.selectbox(
            "Choose Language",
            [
                "English", "Hindi", "Sanskrit", "Bengali",
                "Bhojpuri", "Maithili", "Tamil", "Telugu",
                "Marathi", "Gujarati", "Punjabi", "Urdu",
                "French", "German", "Spanish", "Japanese",
                "Other"
            ]
        )
        chapter = st.text_input(
            "Learning Goal",
            placeholder="Example: Basic conversation, grammar, vocabulary..."
        )

    st.divider()
    st.markdown("### ⚙️ Customize Your Lesson")

    col1, col2 = st.columns(2)

    with col1:
        language = st.selectbox(
            "Explanation Language",
            [
                "Hindi",
                "English",
                "Hinglish",
                "Hindi + English (Bilingual)",
                "English + Hindi (Bilingual)"
            ]
        )

        level = st.selectbox(
            "Difficulty Level",
            ["Beginner", "Easy", "Medium", "Advanced", "Expert"]
        )

    with col2:
        mode = st.selectbox(
            "Learning Mode",
            [
                "Explain Full Chapter",
                "Step-by-Step Explanation",
                "Short Notes",
                "Detailed Notes",
                "Important Questions & Answers",
                "MCQ Quiz",
                "Practice Test",
                "Revision",
                "Flashcards",
                "Study Timetable",
                "Solve My Doubt",
                "Exam Strategy"
            ]
        )

        question_count = st.selectbox(
            "Questions (for Quiz / Test)",
            [5, 10, 15, 20, 25, 50]
        )

    extra = st.text_area(
        "Your Question / Additional Instructions",
        placeholder="Write your doubt, paste a question, or tell AI what you need..."
    )

    if st.button("🚀 Start Learning", type="primary", use_container_width=True):
        if not chapter.strip() and not extra.strip():
            st.warning("Please enter a topic, chapter, or question first.")
        else:
            details = f"""
You are NEXTGEN AI Learning Hub, an expert and patient teacher.

TEACHING CONTEXT:
Learning path: {path}
Board / Course / Exam: {locals().get('board', locals().get('course', locals().get('exam', 'Not specified')))}
Class: {locals().get('standard', 'Not specified')}
Stream: {locals().get('stream', 'Not specified')}
Subject: {subject}
Chapter / Topic: {chapter}
Explanation language: {language}
Difficulty: {level}
Learning mode: {mode}
Question count: {question_count}

STUDENT REQUEST:
{extra}

IMPORTANT RULES:
1. Teach accurately and clearly, step by step.
2. For school study, follow the selected Indian board and class level.
3. Do not invent official syllabus details. If unsure, say so.
4. Explain difficult words in simple language.
5. Give examples and important points wherever useful.
6. For MCQs, provide options and put the answer key at the end.
7. For notes, use clear headings and bullet points.
8. For exam preparation, focus on concepts, practice and reasoning.
9. Keep the explanation age-appropriate.
10. If the user asks a doubt, answer that exact doubt first.

Now create the requested learning material.
"""

            try:
                process_user_message(details)

                messages = st.session_state.get("messages", [])
                latest = ""
                for msg in reversed(messages):
                    if msg.get("role") == "assistant":
                        latest = msg.get("content", "")
                        break

                st.session_state["learning_hub_last_lesson"] = latest
                st.rerun()

            except Exception as e:
                st.error(f"Could not generate lesson: {e}")

    # SHOW LAST LESSON
    lesson = st.session_state.get("learning_hub_last_lesson", "")

    if lesson:
        st.divider()
        st.markdown("## 📖 Your Learning Material")
        st.markdown(lesson)

        st.download_button(
            "⬇️ Download Lesson",
            data=lesson,
            file_name="NEXTGEN_AI_Lesson.txt",
            mime="text/plain",
            use_container_width=True
        )

        # Read aloud and Stop controls run in the same browser frame.
        safe_lesson = json.dumps(lesson, ensure_ascii=False)

        components.html(
            f"""
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <button onclick="speakLesson()"
                style="background:#6846d9;color:white;border:0;padding:11px 18px;border-radius:9px;cursor:pointer;">
                🔊 Read Aloud
              </button>
              <button onclick="stopLesson()"
                style="background:#34344b;color:white;border:0;padding:11px 18px;border-radius:9px;cursor:pointer;">
                ⏹ Stop Voice
              </button>
            </div>
            <script>
              const lessonText = {safe_lesson};
              function speakLesson() {{
                window.speechSynthesis.cancel();
                const msg = new SpeechSynthesisUtterance(lessonText);
                msg.lang = "hi-IN";
                msg.rate = 0.95;
                window.speechSynthesis.speak(msg);
              }}
              function stopLesson() {{
                window.speechSynthesis.cancel();
              }}
            </script>
            """,
            height=65
        )


# ============================================================
# PAGE: CHAT HISTORY
# ============================================================

def render_history():
    st.markdown("## ◷ Chat History")

    if st.session_state.guest:
        st.info("Guest conversations are not saved permanently. Create an account to keep your history.")
        return

    chats = get_chats()

    if not chats:
        st.info("No saved conversations yet.")
        return

    for chat in chats:
        col1, col2 = st.columns([5, 1])

        with col1:
            if st.button(
                "◈  " + (chat["title"] or "Untitled Chat"),
                key="history_" + str(chat["id"]),
                use_container_width=True
            ):
                st.session_state.chat_id = chat["id"]
                st.session_state.messages = load_messages(chat["id"])
                st.session_state.page = "Chat"
                st.rerun()

        with col2:
            st.caption(
                (chat["updated_at"] or "")[:10]
            )


# ============================================================
# PAGE: MY CREATIONS
# ============================================================

def render_creations():
    st.markdown("## ▧ My Creations")

    if st.session_state.guest:
        st.info("Sign in to save your creations.")
        return

    creations = get_creations()

    if not creations:
        st.info("Your saved creations will appear here.")
        return

    for item in creations:
        with st.expander(
            f"{item['kind']} — {item['title']}"
        ):
            st.write(item["content"])
            st.caption(item["created_at"])


# ============================================================
# PAGE: FAVORITES
# ============================================================

def render_favorites():
    st.markdown("## ♡ Favorites")

    if st.session_state.guest:
        st.info("Sign in to save favorite answers.")
        return

    favorites = get_favorites()

    if not favorites:
        st.info("No favorites saved yet.")
        return

    for item in favorites:
        with st.expander(
            "Saved answer — " + item["created_at"][:10]
        ):
            st.markdown(item["content"])





# ============================================================
# PAGE: ABOUT
# ============================================================

def render_about():
    st.markdown(
        f"""
        <div class="hero">
            <div class="brand">✦ {APP_NAME}</div>
            <h1>Think <span class="gradient-text">Beyond Limits.</span></h1>
            <p>A personal AI workspace created to make learning,
            research and creativity easier.</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown("### About this project")
    st.write(
        "NEXTGEN AI is an independent AI application created by Arav. "
        "It connects to configured AI and utility providers to offer "
        "chat, document assistance, image generation, web research "
        "and other tools."
    )

    st.markdown("### Developer")
    st.write("Created by **Arav**")

    st.markdown("### Important")
    st.caption(
        "NEXTGEN AI is an independent project. Provider availability, "
        "usage limits and API costs depend on the services configured "
        "by the developer."
    )


# ============================================================
# MAIN ROUTER
# ============================================================

page = st.session_state.page

if page == "Chat":
    render_chat_page()

elif page == "Explore":
    render_explore()

elif page == "History":
    render_history()

elif page == "Creations":
    render_creations()

elif page == "Favorites":
    render_favorites()


elif page == "Learning Hub":
    render_learning_hub()


elif page == "About":
    render_about()

else:
    st.session_state.page = "Chat"
    st.rerun()


# ============================================================
# FOOTER
# ============================================================

st.markdown(
    """
    <br><hr>
    <div style="text-align:center;color:#8588a8;font-size:11px;">
        ✦ NEXTGEN AI · Think Beyond Limits · Created by Arav
    </div>
    """,
    unsafe_allow_html=True
)
