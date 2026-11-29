
# ============================================================
# NEXTGEN AI V15 — FULL PLATFORM
# SECTION 1 / CORE FOUNDATION
# Created by Arav Roy
# ============================================================

import os
import re
import io
import sys
import json
import csv
import time
import uuid
import base64
import shutil
import sqlite3
import hashlib
import secrets
import mimetypes
import tempfile
import subprocess
import textwrap
import threading
import logging

from pathlib import Path
from datetime import datetime, timedelta, date
from typing import Optional, Any, Dict, List, Tuple

import streamlit as st
import requests

try:
    import pandas as pd
except ImportError:
    pd = None

try:
    from PIL import Image
except ImportError:
    Image = None


# ============================================================
# 01. APPLICATION CONFIGURATION
# ============================================================

APP_NAME = "NEXTGEN AI"
APP_VERSION = "V15"
APP_CREATOR = "Arav Roy"
APP_DESCRIPTION = "Your Intelligent AI Universe"

APP_DIR = Path(__file__).resolve().parent

DATA_DIR = APP_DIR / "data"
DATABASE_DIR = DATA_DIR / "database"
UPLOAD_DIR = DATA_DIR / "uploads"
IMAGE_DIR = DATA_DIR / "images"
VIDEO_DIR = DATA_DIR / "videos"
PDF_DIR = DATA_DIR / "pdfs"
EXPORT_DIR = DATA_DIR / "exports"
PROJECT_DIR = DATA_DIR / "projects"
CACHE_DIR = DATA_DIR / "cache"
LOG_DIR = DATA_DIR / "logs"

DIRECTORIES = [
    DATA_DIR,
    DATABASE_DIR,
    UPLOAD_DIR,
    IMAGE_DIR,
    VIDEO_DIR,
    PDF_DIR,
    EXPORT_DIR,
    PROJECT_DIR,
    CACHE_DIR,
    LOG_DIR
]

for directory in DIRECTORIES:
    directory.mkdir(parents=True, exist_ok=True)

DB_PATH = DATABASE_DIR / "nextgen_v15.db"

MAX_UPLOAD_MB = 30
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

MAX_CHAT_HISTORY = 40
MAX_CONTEXT_MESSAGES = 15

SUPPORTED_IMAGE_TYPES = [
    "png", "jpg", "jpeg", "webp"
]

SUPPORTED_VIDEO_TYPES = [
    "mp4", "mov", "mkv", "webm"
]

SUPPORTED_DOCUMENT_TYPES = [
    "pdf", "txt", "md", "csv", "json",
    "py", "html", "css", "js"
]


# ============================================================
# 02. STREAMLIT CONFIGURATION
# ============================================================

st.set_page_config(
    page_title=f"{APP_NAME} {APP_VERSION}",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "Get Help": None,
        "Report a bug": None,
        "About": f"{APP_NAME} by {APP_CREATOR}"
    }
)


# ============================================================
# 03. LOGGING SYSTEM
# ============================================================

LOG_FILE = LOG_DIR / "nextgen.log"

logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(APP_NAME)


def log_info(message):
    logger.info(str(message))


def log_error(message):
    logger.error(str(message))


def log_warning(message):
    logger.warning(str(message))


# ============================================================
# 04. SECRET MANAGEMENT
# ============================================================

def get_secret(key, default=""):
    try:
        value = st.secrets.get(key, default)
        if value:
            return str(value)
    except Exception:
        pass

    return os.environ.get(key, default)


GROQ_API_KEY = get_secret("GROQ_API_KEY")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
OPENAI_API_KEY = get_secret("OPENAI_API_KEY")
ANTHROPIC_API_KEY = get_secret("ANTHROPIC_API_KEY")

TAVILY_API_KEY = get_secret("TAVILY_API_KEY")

CLOUDFLARE_ACCOUNT_ID = get_secret(
    "CLOUDFLARE_ACCOUNT_ID"
)

CLOUDFLARE_API_TOKEN = get_secret(
    "CLOUDFLARE_API_TOKEN"
)

CLOUDFLARE_VOICE_URL = get_secret(
    "CLOUDFLARE_VOICE_URL"
)

GROQ_MODEL = get_secret(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)

GEMINI_MODEL = get_secret(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
)

OPENAI_MODEL = get_secret(
    "OPENAI_MODEL",
    "gpt-4.1-mini"
)

CLAUDE_MODEL = get_secret(
    "CLAUDE_MODEL",
    "claude-3-7-sonnet-latest"
)

IMAGE_MODEL = get_secret(
    "IMAGE_MODEL",
    "@cf/black-forest-labs/flux-1-schnell"
)


# ============================================================
# 05. GENERAL UTILITIES
# ============================================================

def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def make_id():
    return str(uuid.uuid4())


def safe_filename(filename):
    filename = Path(filename).name
    filename = re.sub(
        r"[^a-zA-Z0-9._-]",
        "_",
        filename
    )
    return filename[:150] or "upload.bin"


def human_size(size):
    units = ["B", "KB", "MB", "GB"]

    value = float(size)

    for unit in units:
        if value < 1024:
            return f"{value:.2f} {unit}"
        value /= 1024

    return f"{value:.2f} TB"


def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def truncate_text(text, limit=12000):
    text = str(text or "")
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n[Content truncated]"


def validate_extension(filename, allowed):
    extension = Path(filename).suffix.lower().lstrip(".")
    return extension in allowed


def save_bytes(directory, filename, content):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    safe_name = safe_filename(filename)
    destination = directory / safe_name

    if destination.exists():
        destination = directory / (
            f"{destination.stem}_{uuid.uuid4().hex[:8]}"
            f"{destination.suffix}"
        )

    destination.write_bytes(content)

    return destination


def notify(message, kind="success"):
    if kind == "error":
        st.error(message)
    elif kind == "warning":
        st.warning(message)
    elif kind == "info":
        st.info(message)
    else:
        st.success(message)


# ============================================================
# 06. DATABASE CONNECTION
# ============================================================

def get_db():
    connection = sqlite3.connect(
        DB_PATH,
        timeout=30,
        check_same_thread=False
    )

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=30000")

    return connection


# ============================================================
# 07. DATABASE INITIALIZATION
# ============================================================

def initialize_database():

    con = get_db()

    con.executescript("""

    CREATE TABLE IF NOT EXISTS users(
        id TEXT PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        last_login TEXT
    );

    CREATE TABLE IF NOT EXISTS chats(
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        provider TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(chat_id) REFERENCES chats(id)
        ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS creations(
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        filepath TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS feedback(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        rating TEXT,
        message TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS trade_holdings(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        symbol TEXT NOT NULL,
        quantity REAL NOT NULL,
        average_price REAL NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS trade_watchlists(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        symbol TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(user_id,symbol)
    );

    CREATE TABLE IF NOT EXISTS trade_journal(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        symbol TEXT,
        entry_type TEXT,
        notes TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS learning_progress(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        course TEXT,
        topic TEXT,
        status TEXT,
        score REAL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS projects(
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        project_type TEXT,
        description TEXT,
        filepath TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS notifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT,
        title TEXT,
        message TEXT,
        is_read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_messages_chat
    ON messages(chat_id);

    CREATE INDEX IF NOT EXISTS idx_chats_user
    ON chats(user_id);

    CREATE INDEX IF NOT EXISTS idx_creations_user
    ON creations(user_id);

    CREATE INDEX IF NOT EXISTS idx_holdings_user
    ON trade_holdings(user_id);

    """)

    con.commit()
    con.close()


initialize_database()


# ============================================================
# 08. PASSWORD SECURITY
# ============================================================

def password_hash(password, salt=None):

    if salt is None:
        salt = secrets.token_hex(16)

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        310000
    )

    return salt + "$" + derived.hex()


def verify_password(password, stored_hash):

    try:
        salt, original = stored_hash.split("$", 1)

        candidate = password_hash(
            password,
            salt
        ).split("$", 1)[1]

        return secrets.compare_digest(
            candidate,
            original
        )

    except Exception:
        return False


# ============================================================
# 09. ACCOUNT MANAGEMENT
# ============================================================

def create_account(username, password):

    username = username.strip()

    if not re.fullmatch(
        r"[a-zA-Z0-9_.-]{3,30}",
        username
    ):
        return False, (
            "Username 3–30 characters का होना चाहिए। "
            "Letters, numbers, underscore और hyphen इस्तेमाल करें।"
        )

    if len(password) < 8:
        return False, "Password कम से कम 8 characters का रखें।"

    user_id = make_id()

    con = get_db()

    try:
        con.execute(
            """
            INSERT INTO users(
                id,username,password_hash,created_at
            )
            VALUES(?,?,?,?)
            """,
            (
                user_id,
                username,
                password_hash(password),
                now_iso()
            )
        )

        con.commit()

        return True, "Account successfully created."

    except sqlite3.IntegrityError:
        return False, "यह username पहले से मौजूद है।"

    except Exception as exc:
        log_error(exc)
        return False, "Account create नहीं हो पाया।"

    finally:
        con.close()


def authenticate_user(username, password):

    con = get_db()

    user = con.execute(
        """
        SELECT id,username,password_hash
        FROM users
        WHERE username=?
        """,
        (username.strip(),)
    ).fetchone()

    if not user:
        con.close()
        return False

    valid = verify_password(
        password,
        user["password_hash"]
    )

    if not valid:
        con.close()
        return False

    con.execute(
        "UPDATE users SET last_login=? WHERE id=?",
        (now_iso(), user["id"])
    )

    con.commit()
    con.close()

    st.session_state.user_id = user["id"]
    st.session_state.username = user["username"]
    st.session_state.authenticated = True
    st.session_state.guest = False

    return True


def logout_user():

    keys = [
        "user_id",
        "username",
        "authenticated",
        "guest",
        "chat_id",
        "messages"
    ]

    for key in keys:
        if key == "messages":
            st.session_state[key] = []
        elif key == "authenticated":
            st.session_state[key] = False
        elif key == "guest":
            st.session_state[key] = False
        else:
            st.session_state[key] = None

    st.rerun()


# ============================================================
# 10. SESSION MANAGEMENT
# ============================================================

SESSION_DEFAULTS = {

    "authenticated": False,

    "guest": False,

    "user_id": None,

    "username": None,

    "page": "Dashboard",

    "chat_id": None,

    "messages": [],

    "ai_provider": "Auto",

    "web_search": True,

    "last_answer": "",

    "last_provider": None,

    "last_image": None,

    "uploaded_context": "",

    "trade_watchlist": [
        "RELIANCE.NS",
        "TCS.NS",
        "INFY.NS",
        "AAPL",
        "MSFT",
        "NVDA"
    ],

    "theme": "Dark",

    "notifications": [],

    "learning_topic": "",

    "learning_level": "School — Class 6 to 8",

    "editing_project": None,

    "website_project": None,

    "app_project": None,

    "voice_language": "en"

}


for key, value in SESSION_DEFAULTS.items():

    if key not in st.session_state:

        st.session_state[key] = value


def current_user_id():

    return st.session_state.get("user_id")


def is_authenticated():

    return bool(
        st.session_state.get("authenticated")
    )


def is_guest():

    return bool(
        st.session_state.get("guest")
    )


def require_login():

    if not current_user_id():
        notify(
            "इस feature को save करने के लिए account में login करें।",
            "warning"
        )
        return False

    return True


# ============================================================
# 11. USER FILE MANAGEMENT
# ============================================================

def user_directory(user_id, category):

    safe_user = re.sub(
        r"[^a-zA-Z0-9_-]",
        "_",
        str(user_id or "guest")
    )

    allowed = {
        "uploads",
        "images",
        "videos",
        "projects",
        "exports",
        "pdfs"
    }

    if category not in allowed:
        raise ValueError("Invalid directory category")

    directory = DATA_DIR / safe_user / category

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    return directory


def save_user_upload(uploaded_file, category="uploads"):

    if uploaded_file is None:
        return None

    content = uploaded_file.getvalue()

    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError(
            f"Maximum upload size is {MAX_UPLOAD_MB} MB."
        )

    directory = user_directory(
        current_user_id(),
        category
    )

    filename = (
        f"{uuid.uuid4().hex[:10]}_"
        f"{safe_filename(uploaded_file.name)}"
    )

    destination = directory / filename

    destination.write_bytes(content)

    return destination


# ============================================================
# 12. CREATION STORAGE
# ============================================================

def save_creation_record(
    title,
    category,
    filepath
):

    if not current_user_id():
        return False

    con = get_db()

    try:

        con.execute(
            """
            INSERT INTO creations(
                id,user_id,title,category,filepath,created_at
            )
            VALUES(?,?,?,?,?,?)
            """,
            (
                make_id(),
                current_user_id(),
                str(title)[:150],
                str(category)[:50],
                str(filepath),
                now_iso()
            )
        )

        con.commit()

        return True

    except Exception as exc:
        log_error(exc)
        return False

    finally:
        con.close()


def get_user_creations(limit=100):

    if not current_user_id():
        return []

    con = get_db()

    rows = con.execute(
        """
        SELECT *
        FROM creations
        WHERE user_id=?
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (current_user_id(), limit)
    ).fetchall()

    con.close()

    return rows


# ============================================================
# 13. CHAT STORAGE
# ============================================================

def create_new_chat(title="New Chat"):

    if not current_user_id():
        chat_id = make_id()
        st.session_state.chat_id = chat_id
        st.session_state.messages = []
        return chat_id

    chat_id = make_id()

    con = get_db()

    con.execute(
        """
        INSERT INTO chats(
            id,user_id,title,created_at,updated_at
        )
        VALUES(?,?,?,?,?)
        """,
        (
            chat_id,
            current_user_id(),
            title[:100],
            now_iso(),
            now_iso()
        )
    )

    con.commit()
    con.close()

    st.session_state.chat_id = chat_id
    st.session_state.messages = []

    return chat_id


def save_chat_message(
    role,
    content,
    provider=None
):

    if not current_user_id():
        return False

    chat_id = st.session_state.get("chat_id")

    if not chat_id:
        chat_id = create_new_chat()

    con = get_db()

    con.execute(
        """
        INSERT INTO messages(
            chat_id,role,content,provider,created_at
        )
        VALUES(?,?,?,?,?)
        """,
        (
            chat_id,
            role,
            str(content),
            provider,
            now_iso()
        )
    )

    con.execute(
        """
        UPDATE chats
        SET updated_at=?
        WHERE id=? AND user_id=?
        """,
        (
            now_iso(),
            chat_id,
            current_user_id()
        )
    )

    con.commit()
    con.close()

    return True


def get_user_chats(limit=100):

    if not current_user_id():
        return []

    con = get_db()

    rows = con.execute(
        """
        SELECT *
        FROM chats
        WHERE user_id=?
        ORDER BY updated_at DESC
        LIMIT ?
        """,
        (current_user_id(), limit)
    ).fetchall()

    con.close()

    return rows


def get_chat_messages(chat_id):

    if not current_user_id():
        return []

    con = get_db()

    rows = con.execute(
        """
        SELECT m.role,m.content,m.provider,m.created_at
        FROM messages m
        INNER JOIN chats c ON c.id=m.chat_id
        WHERE m.chat_id=? AND c.user_id=?
        ORDER BY m.id ASC
        """,
        (chat_id, current_user_id())
    ).fetchall()

    con.close()

    return [
        dict(row)
        for row in rows
    ]


def delete_chat(chat_id):

    if not current_user_id():
        return False

    con = get_db()

    con.execute(
        "DELETE FROM chats WHERE id=? AND user_id=?",
        (chat_id, current_user_id())
    )

    con.commit()
    con.close()

    if st.session_state.chat_id == chat_id:
        st.session_state.chat_id = None
        st.session_state.messages = []

    return True


# ============================================================
# 14. NOTIFICATION SYSTEM
# ============================================================

def add_notification(title, message):

    user_id = current_user_id()

    if not user_id:
        return

    con = get_db()

    con.execute(
        """
        INSERT INTO notifications(
            user_id,title,message,created_at
        )
        VALUES(?,?,?,?)
        """,
        (
            user_id,
            title,
            message,
            now_iso()
        )
    )

    con.commit()
    con.close()


def get_notifications():

    user_id = current_user_id()

    if not user_id:
        return []

    con = get_db()

    rows = con.execute(
        """
        SELECT *
        FROM notifications
        WHERE user_id=?
        ORDER BY id DESC
        LIMIT 30
        """,
        (user_id,)
    ).fetchall()

    con.close()

    return rows


# ============================================================
# 15. PREMIUM DESIGN SYSTEM
# ============================================================

CUSTOM_CSS = """
<style>

@import url(
'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap'
);

:root {
    --background: #080b16;
    --surface: #12182c;
    --surface2: #1a2040;
    --border: #30365c;
    --purple: #7954e8;
    --blue: #326bd8;
    --text: #f5f4ff;
    --muted: #aaa9c6;
}

html, body, [class*="css"] {
    font-family: Inter, sans-serif;
}

.stApp {
    background:
      radial-gradient(
        circle at 5% 0%,
        rgba(93, 54, 179, .24),
        transparent 34%
      ),
      radial-gradient(
        circle at 100% 15%,
        rgba(35, 89, 171, .20),
        transparent 32%
      ),
      var(--background);
    color: var(--text);
}

section[data-testid="stSidebar"] {
    background: linear-gradient(
        180deg,
        #13182e,
        #090e1d
    );
    border-right: 1px solid var(--border);
}

section[data-testid="stSidebar"] * {
    color: var(--text);
}

h1, h2, h3, h4, p, label {
    color: var(--text);
}

.hero-card {
    background:
      linear-gradient(
        125deg,
        #48218c,
        #253d85 65%,
        #12213d
      );
    border: 1px solid #6851aa;
    border-radius: 24px;
    padding: 34px;
    margin-bottom: 22px;
    box-shadow: 0 18px 55px rgba(0,0,0,.2);
}

.hero-card h1 {
    font-size: 40px;
    font-weight: 900;
    margin-bottom: 8px;
}

.hero-card p {
    color: #dedbff;
    font-size: 15px;
}

.panel-card {
    background: rgba(20,25,49,.88);
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 20px;
    margin-bottom: 16px;
}

.feature-card {
    background: linear-gradient(
        145deg,
        #191d3b,
        #11172c
    );
    border: 1px solid #373b67;
    border-radius: 18px;
    padding: 20px;
    min-height: 155px;
}

.feature-card h3 {
    font-size: 19px;
    font-weight: 800;
}

.feature-card p {
    color: var(--muted);
    font-size: 13px;
}

.stButton button {
    border-radius: 12px;
    border: 1px solid #7059bb;
    background: linear-gradient(
        110deg,
        #6943c9,
        #315fbb
    );
    color: white;
    font-weight: 700;
    min-height: 42px;
    transition: .2s ease;
}

.stButton button:hover {
    border-color: #b6a2ff;
    color: white;
    transform: translateY(-1px);
}

.stDownloadButton button {
    border-radius: 12px;
}

div[data-testid="stChatMessage"] {
    background: rgba(22,27,51,.85);
    border: 1px solid #373a61;
    border-radius: 17px;
}

input, textarea {
    color: white !important;
    background: #11172c !important;
}

div[data-baseweb="select"] > div {
    background: #11172c;
}

.small-muted {
    color: #a6a4c5;
    font-size: 12px;
}

.metric-box {
    background: #161d38;
    border: 1px solid #373b64;
    border-radius: 14px;
    padding: 16px;
}

hr {
    border-color: #34375a;
}

</style>
"""


st.markdown(
    CUSTOM_CSS,
    unsafe_allow_html=True
)


# ============================================================
# 16. COMMON UI COMPONENTS
# ============================================================

def render_hero(title, subtitle):

    st.markdown(
        f"""
        <div class="hero-card">
            <h1>{title}</h1>
            <p>{subtitle}</p>
            <span class="small-muted">
                NEXTGEN AI {APP_VERSION}
                • Created by {APP_CREATOR}
            </span>
        </div>
        """,
        unsafe_allow_html=True
    )


def render_panel(title, description=""):

    st.markdown(
        f"""
        <div class="panel-card">
            <h3>{title}</h3>
            <p>{description}</p>
        </div>
        """,
        unsafe_allow_html=True
    )


def render_metric(label, value, help_text=None):

    st.metric(
        label=label,
        value=value,
        help=help_text
    )


def render_empty_state(title, message):

    st.markdown(
        f"""
        <div class="panel-card">
            <h3>{title}</h3>
            <p>{message}</p>
        </div>
        """,
        unsafe_allow_html=True
    )


# ============================================================
# SECTION 1 COMPLETE
# NEXT: SECTION 2 — MULTI-AI ENGINE + WEB SEARCH
# ============================================================

# ============================================================
# NEXTGEN AI V15
# SECTION 2 — MULTI AI ENGINE + AUTO WEB SEARCH
# ============================================================

# ============================================================
# 01. AI PROVIDER CONFIGURATION
# ============================================================

AI_PROVIDERS = {
    "Groq": {
        "enabled": bool(GROQ_API_KEY),
        "model": GROQ_MODEL,
        "priority": 1
    },
    "Gemini": {
        "enabled": bool(GEMINI_API_KEY),
        "model": GEMINI_MODEL,
        "priority": 2
    },
    "OpenAI": {
        "enabled": bool(OPENAI_API_KEY),
        "model": OPENAI_MODEL,
        "priority": 3
    },
    "Claude": {
        "enabled": bool(ANTHROPIC_API_KEY),
        "model": CLAUDE_MODEL,
        "priority": 4
    }
}


def available_ai_providers():

    return [
        name
        for name, config in AI_PROVIDERS.items()
        if config["enabled"]
    ]


# ============================================================
# 02. AI SYSTEM PROMPT
# ============================================================

SYSTEM_PROMPT = """
You are NEXTGEN AI, an advanced intelligent assistant.

Your creator is Arav Roy.

Your goals:

1. Give accurate and useful answers.
2. Explain complicated topics in simple language.
3. Help with education, programming and research.
4. Help users create websites and applications.
5. Help users understand financial and market information.
6. Assist with creative writing and image prompts.
7. Never pretend that unavailable information is verified.
8. Clearly mention uncertainty when necessary.
9. Never invent sources or statistics.
10. Prefer structured and readable responses.

Communication style:

- Be friendly and respectful.
- Use headings when useful.
- Use examples for difficult concepts.
- Avoid unnecessary repetition.
- Match the language of the user.
- For Hindi questions, answer in natural Hindi or Hinglish.
- For programming, provide complete and usable code where possible.

You are NEXTGEN AI V15.
"""


# ============================================================
# 03. NORMALIZE CHAT MESSAGES
# ============================================================

def normalize_messages(messages):

    normalized = []

    for message in messages:

        role = message.get("role", "user")

        content = message.get("content", "")

        if role not in [
            "system",
            "user",
            "assistant"
        ]:
            continue

        if not isinstance(content, str):
            content = str(content)

        normalized.append({
            "role": role,
            "content": content
        })

    return normalized


def prepare_ai_messages(
    user_prompt,
    history=None,
    extra_context=""
):

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    if extra_context:

        messages.append({
            "role": "system",
            "content": (
                "Additional relevant context:\n"
                + truncate_text(extra_context, 12000)
            )
        })

    if history:

        clean_history = normalize_messages(history)

        clean_history = clean_history[
            -MAX_CONTEXT_MESSAGES:
        ]

        messages.extend(clean_history)

    messages.append({
        "role": "user",
        "content": str(user_prompt)
    })

    return messages


# ============================================================
# 04. REQUEST SESSION
# ============================================================

HTTP_SESSION = requests.Session()

HTTP_SESSION.headers.update({
    "User-Agent": "NEXTGEN-AI-V15/1.0"
})


def http_post(
    url,
    headers=None,
    json_data=None,
    timeout=45
):

    response = HTTP_SESSION.post(
        url,
        headers=headers or {},
        json=json_data,
        timeout=timeout
    )

    response.raise_for_status()

    return response


def http_get(
    url,
    headers=None,
    params=None,
    timeout=30
):

    response = HTTP_SESSION.get(
        url,
        headers=headers or {},
        params=params,
        timeout=timeout
    )

    response.raise_for_status()

    return response


# ============================================================
# 05. GROQ AI ENGINE
# ============================================================

def call_groq(
    messages,
    temperature=0.7,
    max_tokens=4096
):

    if not GROQ_API_KEY:
        raise RuntimeError("Groq API key missing.")

    url = "https://api.groq.com/openai/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    response = http_post(
        url,
        headers=headers,
        json_data=payload,
        timeout=60
    )

    data = response.json()

    answer = data["choices"][0]["message"]["content"]

    if not answer:
        raise RuntimeError("Groq returned an empty answer.")

    return answer.strip()


# ============================================================
# 06. GEMINI AI ENGINE
# ============================================================

def call_gemini(
    messages,
    temperature=0.7,
    max_tokens=4096
):

    if not GEMINI_API_KEY:
        raise RuntimeError("Gemini API key missing.")

    system_parts = []

    conversation = []

    for message in messages:

        role = message["role"]

        content = message["content"]

        if role == "system":

            system_parts.append(content)

        elif role == "user":

            conversation.append({
                "role": "user",
                "parts": [
                    {"text": content}
                ]
            })

        elif role == "assistant":

            conversation.append({
                "role": "model",
                "parts": [
                    {"text": content}
                ]
            })

    system_instruction = "\n\n".join(
        system_parts
    )

    model = GEMINI_MODEL

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key": GEMINI_API_KEY,
        "Content-Type": "application/json"
    }

    payload = {
        "systemInstruction": {
            "parts": [
                {"text": system_instruction}
            ]
        },
        "contents": conversation,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens
        }
    }

    response = http_post(
        url,
        headers=headers,
        json_data=payload,
        timeout=60
    )

    data = response.json()

    candidates = data.get("candidates", [])

    if not candidates:
        raise RuntimeError(
            "Gemini returned no candidates."
        )

    parts = candidates[0].get(
        "content", {}
    ).get("parts", [])

    answer = "\n".join(
        part.get("text", "")
        for part in parts
        if part.get("text")
    )

    if not answer.strip():
        raise RuntimeError(
            "Gemini returned an empty answer."
        )

    return answer.strip()


# ============================================================
# 07. OPENAI AI ENGINE
# ============================================================

def call_openai(
    messages,
    temperature=0.7,
    max_tokens=4096
):

    if not OPENAI_API_KEY:
        raise RuntimeError("OpenAI API key missing.")

    url = "https://api.openai.com/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": OPENAI_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    response = http_post(
        url,
        headers=headers,
        json_data=payload,
        timeout=60
    )

    data = response.json()

    answer = data["choices"][0]["message"]["content"]

    if not answer:
        raise RuntimeError("OpenAI returned an empty answer.")

    return answer.strip()


# ============================================================
# 08. CLAUDE AI ENGINE
# ============================================================

def call_claude(
    messages,
    temperature=0.7,
    max_tokens=4096
):

    if not ANTHROPIC_API_KEY:
        raise RuntimeError("Claude API key missing.")

    system_parts = []

    conversation = []

    for message in messages:

        role = message["role"]

        content = message["content"]

        if role == "system":

            system_parts.append(content)

        elif role in ["user", "assistant"]:

            conversation.append({
                "role": role,
                "content": content
            })

    payload = {
        "model": CLAUDE_MODEL,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": "\n\n".join(system_parts),
        "messages": conversation
    }

    headers = {
        "x-api-key": ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json"
    }

    response = http_post(
        "https://api.anthropic.com/v1/messages",
        headers=headers,
        json_data=payload,
        timeout=60
    )

    data = response.json()

    answer = "\n".join(
        item.get("text", "")
        for item in data.get("content", [])
        if item.get("type") == "text"
    )

    if not answer.strip():
        raise RuntimeError("Claude returned an empty answer.")

    return answer.strip()


# ============================================================
# 09. PROVIDER DISPATCHER
# ============================================================

def call_ai_provider(
    provider,
    messages,
    temperature=0.7,
    max_tokens=4096
):

    provider = provider.strip()

    if provider == "Groq":

        return call_groq(
            messages,
            temperature,
            max_tokens
        )

    elif provider == "Gemini":

        return call_gemini(
            messages,
            temperature,
            max_tokens
        )

    elif provider == "OpenAI":

        return call_openai(
            messages,
            temperature,
            max_tokens
        )

    elif provider == "Claude":

        return call_claude(
            messages,
            temperature,
            max_tokens
        )

    else:

        raise ValueError(
            f"Unsupported AI provider: {provider}"
        )


# ============================================================
# 10. AUTOMATIC AI FALLBACK
# ============================================================

def get_provider_order(preferred="Auto"):

    available = available_ai_providers()

    if not available:
        return []

    if preferred == "Auto":
        return available

    if preferred in available:

        remaining = [
            item
            for item in available
            if item != preferred
        ]

        return [preferred] + remaining

    return available


def generate_ai_response(
    prompt,
    history=None,
    extra_context="",
    preferred_provider="Auto",
    temperature=0.7,
    max_tokens=4096
):

    if not str(prompt).strip():

        raise ValueError(
            "Prompt cannot be empty."
        )

    messages = prepare_ai_messages(
        prompt,
        history,
        extra_context
    )

    provider_order = get_provider_order(
        preferred_provider
    )

    if not provider_order:

        raise RuntimeError(
            "कोई AI provider configured नहीं है। "
            "Groq या Gemini API key जोड़ें।"
        )

    errors = []

    for provider in provider_order:

        try:

            log_info(
                f"Trying AI provider: {provider}"
            )

            answer = call_ai_provider(
                provider,
                messages,
                temperature,
                max_tokens
            )

            if not answer.strip():
                raise RuntimeError(
                    "Provider returned empty response."
                )

            log_info(
                f"AI response generated using {provider}"
            )

            return {
                "success": True,
                "answer": answer,
                "provider": provider,
                "errors": errors
            }

        except Exception as exc:

            error_message = (
                f"{provider}: {str(exc)[:250]}"
            )

            errors.append(error_message)

            log_warning(error_message)

            continue

    return {
        "success": False,
        "answer": "",
        "provider": None,
        "errors": errors
    }


# ============================================================
# 11. WEB SEARCH ENGINE — TAVILY
# ============================================================

def search_web_tavily(
    query,
    max_results=5
):

    if not TAVILY_API_KEY:
        return []

    if not str(query).strip():
        return []

    url = "https://api.tavily.com/search"

    payload = {
        "api_key": TAVILY_API_KEY,
        "query": str(query),
        "search_depth": "basic",
        "topic": "general",
        "max_results": clamp(
            int(max_results),
            1,
            10
        ),
        "include_answer": True,
        "include_raw_content": False
    }

    try:

        response = http_post(
            url,
            json_data=payload,
            timeout=35
        )

        data = response.json()

        results = []

        for item in data.get("results", []):

            results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "score": item.get("score", 0)
            })

        return results

    except Exception as exc:

        log_error(
            f"Tavily search failed: {exc}"
        )

        return []


# ============================================================
# 12. SEARCH INTENT DETECTION
# ============================================================

LIVE_SEARCH_KEYWORDS = [

    "latest",
    "today",
    "current",
    "currently",
    "right now",
    "news",
    "recent",
    "2026",
    "price today",
    "weather",
    "live score",
    "stock price",
    "share price",
    "exchange rate",
    "who is the current",
    "latest version",
    "new update",
    "इस समय",
    "आज",
    "अभी",
    "ताजा",
    "नया अपडेट",
    "वर्तमान",
    "आज का भाव",
    "शेयर भाव",
    "मौसम",
    "ताजा खबर",
    "लेटेस्ट"
]


def should_search_web(prompt):

    prompt_lower = str(prompt).lower()

    if not st.session_state.get(
        "web_search",
        True
    ):
        return False

    return any(
        keyword in prompt_lower
        for keyword in LIVE_SEARCH_KEYWORDS
    )


# ============================================================
# 13. WEB RESULTS FORMATTER
# ============================================================

def format_search_results(results):

    if not results:
        return ""

    formatted = []

    formatted.append(
        "WEB SEARCH RESULTS. "
        "Use these sources carefully and do not invent facts."
    )

    for index, item in enumerate(results, start=1):

        formatted.append(
            f"""
SOURCE {index}
Title: {item.get('title', '')}
URL: {item.get('url', '')}
Information: {item.get('content', '')}
"""
        )

    return "\n\n".join(formatted)


# ============================================================
# 14. SMART RESPONSE ENGINE
# ============================================================

def smart_ai_response(
    prompt,
    history=None,
    preferred_provider="Auto",
    extra_context=""
):

    search_results = []

    search_context = ""

    searched = False

    if should_search_web(prompt):

        search_results = search_web_tavily(
            prompt,
            max_results=5
        )

        if search_results:

            searched = True

            search_context = format_search_results(
                search_results
            )

    combined_context = "\n\n".join(
        part
        for part in [
            extra_context,
            search_context
        ]
        if part
    )

    result = generate_ai_response(
        prompt=prompt,
        history=history,
        extra_context=combined_context,
        preferred_provider=preferred_provider
    )

    result["web_searched"] = searched

    result["sources"] = search_results

    return result


# ============================================================
# 15. PROVIDER STATUS
# ============================================================

def get_provider_status():

    status = []

    for name, config in AI_PROVIDERS.items():

        status.append({
            "provider": name,
            "configured": config["enabled"],
            "model": config["model"],
            "priority": config["priority"]
        })

    return status


def render_provider_status():

    st.markdown("### AI Provider Status")

    for item in get_provider_status():

        if item["configured"]:

            st.success(
                f"{item['provider']} — Configured"
            )

        else:

            st.warning(
                f"{item['provider']} — API key missing"
            )


# ============================================================
# 16. AI PROVIDER SETTINGS
# ============================================================

def render_ai_settings():

    st.markdown("### AI Engine Settings")

    providers = [
        "Auto",
        "Groq",
        "Gemini",
        "OpenAI",
        "Claude"
    ]

    current = st.session_state.get(
        "ai_provider",
        "Auto"
    )

    if current not in providers:
        current = "Auto"

    selected = st.selectbox(
        "Preferred AI Provider",
        providers,
        index=providers.index(current)
    )

    st.session_state.ai_provider = selected

    st.caption(
        "Auto mode पहले Groq और फिर उपलब्ध fallback "
        "providers को try करता है।"
    )

    render_provider_status()


# ============================================================
# 17. API KEY DIAGNOSTICS
# ============================================================

def api_configuration_report():

    report = {
        "Groq": bool(GROQ_API_KEY),
        "Gemini": bool(GEMINI_API_KEY),
        "OpenAI": bool(OPENAI_API_KEY),
        "Claude": bool(ANTHROPIC_API_KEY),
        "Tavily": bool(TAVILY_API_KEY),
        "Cloudflare": bool(
            CLOUDFLARE_ACCOUNT_ID
            and CLOUDFLARE_API_TOKEN
        )
    }

    return report


def render_api_diagnostics():

    st.markdown("### API Configuration")

    report = api_configuration_report()

    for service, configured in report.items():

        if configured:

            st.write(
                f"✅ {service}: Configured"
            )

        else:

            st.write(
                f"⚪ {service}: Not configured"
            )

    st.caption(
        "यह केवल configuration check है, "
        "API connection test नहीं।"
    )


# ============================================================
# 18. AI RESPONSE EXPORT
# ============================================================

def response_as_text(answer):

    return str(answer or "").strip()


def response_as_markdown(answer):

    return (
        "# NEXTGEN AI Response\n\n"
        + str(answer or "").strip()
        + "\n\n---\n"
        + f"Generated by {APP_NAME} {APP_VERSION}\n"
    )


def response_as_json(answer, provider=None):

    return json.dumps(
        {
            "application": APP_NAME,
            "version": APP_VERSION,
            "provider": provider,
            "answer": answer,
            "created_at": now_iso()
        },
        ensure_ascii=False,
        indent=2
    )


# ============================================================
# 19. AI ERROR HANDLING
# ============================================================

def friendly_ai_error(errors):

    if not errors:
        return (
            "AI response generate नहीं हो पाया। "
            "API configuration जाँचें।"
        )

    details = "\n".join(
        f"- {error}"
        for error in errors
    )

    return (
        "सभी configured AI providers fail हो गए।\n\n"
        + details
        + "\n\nAPI keys, model availability और "
        "internet connection जाँचें।"
    )


# ============================================================
# 20. AI ENGINE HEALTH
# ============================================================

def ai_engine_health():

    configured = available_ai_providers()

    return {
        "configured_providers": configured,
        "provider_count": len(configured),
        "web_search_available": bool(TAVILY_API_KEY),
        "primary_provider": (
            configured[0]
            if configured
            else None
        )
    }


# ============================================================
# SECTION 2 COMPLETE
# NEXT: SECTION 3 — ADVANCED CHAT + FILE ASSISTANT
# ============================================================

# ============================================================
# NEXTGEN AI V15
# SECTION 3 — ADVANCED CHAT + FILE ASSISTANT
# ============================================================

# ============================================================
# 01. OPTIONAL DOCUMENT LIBRARIES
# ============================================================

try:
    import fitz
    PDF_AVAILABLE = True
except ImportError:
    fitz = None
    PDF_AVAILABLE = False

try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    Document = None
    DOCX_AVAILABLE = False

try:
    import openpyxl
    XLSX_AVAILABLE = True
except ImportError:
    openpyxl = None
    XLSX_AVAILABLE = False


# ============================================================
# 02. DOCUMENT EXTRACTION
# ============================================================

def extract_pdf_text(file_bytes):

    if not PDF_AVAILABLE:
        raise RuntimeError(
            "PDF reading के लिए PyMuPDF install करें: pip install pymupdf"
        )

    document = fitz.open(
        stream=file_bytes,
        filetype="pdf"
    )

    pages = []

    for page_number, page in enumerate(document):

        text = page.get_text("text")

        if text.strip():

            pages.append(
                f"\n--- Page {page_number + 1} ---\n{text}"
            )

    document.close()

    return "\n".join(pages)


def extract_docx_text(file_bytes):

    if not DOCX_AVAILABLE:
        raise RuntimeError(
            "DOCX reading के लिए python-docx install करें।"
        )

    document = Document(
        io.BytesIO(file_bytes)
    )

    paragraphs = [
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    ]

    return "\n".join(paragraphs)


def extract_csv_text(file_bytes):

    text = file_bytes.decode(
        "utf-8-sig",
        errors="replace"
    )

    if pd is not None:

        frame = pd.read_csv(
            io.StringIO(text)
        )

        return frame.head(200).to_string(
            index=False
        )

    return text[:20000]


def extract_xlsx_text(file_bytes):

    if not XLSX_AVAILABLE:
        raise RuntimeError(
            "Excel reading के लिए openpyxl install करें।"
        )

    workbook = openpyxl.load_workbook(
        io.BytesIO(file_bytes),
        read_only=True,
        data_only=True
    )

    output = []

    for sheet in workbook.worksheets:

        output.append(
            f"\nSHEET: {sheet.title}\n"
        )

        for row in sheet.iter_rows(
            min_row=1,
            max_row=150,
            values_only=True
        ):

            output.append(
                " | ".join(
                    str(value) if value is not None else ""
                    for value in row
                )
            )

    workbook.close()

    return "\n".join(output)


def extract_uploaded_file(uploaded_file):

    filename = uploaded_file.name

    extension = Path(filename).suffix.lower()

    file_bytes = uploaded_file.getvalue()

    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError(
            f"File size {MAX_UPLOAD_MB} MB से अधिक है।"
        )

    if extension == ".pdf":
        content = extract_pdf_text(file_bytes)

    elif extension == ".docx":
        content = extract_docx_text(file_bytes)

    elif extension in [".txt", ".md", ".py", ".html", ".css", ".js"]:
        content = file_bytes.decode(
            "utf-8",
            errors="replace"
        )

    elif extension == ".csv":
        content = extract_csv_text(file_bytes)

    elif extension in [".xlsx", ".xlsm"]:
        content = extract_xlsx_text(file_bytes)

    elif extension == ".json":
        data = json.loads(
            file_bytes.decode("utf-8")
        )

        content = json.dumps(
            data,
            indent=2,
            ensure_ascii=False
        )

    else:
        raise ValueError(
            f"Unsupported file format: {extension}"
        )

    return truncate_text(
        content,
        30000
    )


# ============================================================
# 03. FILE ASSISTANT
# ============================================================

def render_file_assistant():

    st.markdown("## 📂 File Assistant")

    st.write(
        "PDF, Word, Excel, CSV और text files upload करके "
        "उनके बारे में AI से पूछें।"
    )

    uploaded = st.file_uploader(
        "Upload your document",
        type=[
            "pdf",
            "docx",
            "txt",
            "md",
            "csv",
            "xlsx",
            "xlsm",
            "json",
            "py",
            "html",
            "css",
            "js"
        ],
        key="document_assistant_upload"
    )

    if uploaded is None:
        return

    if st.button(
        "📖 Read Document",
        key="read_document_button"
    ):

        try:

            with st.spinner(
                "Document पढ़ा जा रहा है..."
            ):

                extracted = extract_uploaded_file(
                    uploaded
                )

                st.session_state.uploaded_context = (
                    extracted
                )

                st.session_state.uploaded_filename = (
                    uploaded.name
                )

            st.success(
                f"{uploaded.name} successfully read."
            )

        except Exception as exc:

            st.error(str(exc))
            log_error(exc)

    context = st.session_state.get(
        "uploaded_context",
        ""
    )

    if context:

        with st.expander(
            "Extracted Document Content"
        ):

            st.text_area(
                "Document text",
                context,
                height=250,
                disabled=True
            )

        question = st.text_input(
            "Ask something about this document",
            key="document_question"
        )

        if st.button(
            "Ask AI About Document",
            key="ask_document_button"
        ):

            if question.strip():

                result = smart_ai_response(
                    prompt=question,
                    extra_context=context,
                    preferred_provider=st.session_state.ai_provider
                )

                if result["success"]:

                    st.markdown(
                        result["answer"]
                    )

                    st.caption(
                        f"Provider: {result['provider']}"
                    )

                else:

                    st.error(
                        friendly_ai_error(
                            result["errors"]
                        )
                    )


# ============================================================
# 04. CHAT MESSAGE HISTORY
# ============================================================

def get_current_chat_history():

    messages = st.session_state.get(
        "messages",
        []
    )

    return normalize_messages(messages)


def append_local_message(
    role,
    content,
    provider=None
):

    message = {
        "role": role,
        "content": str(content),
        "provider": provider,
        "created_at": now_iso()
    }

    st.session_state.messages.append(
        message
    )

    if role in ["user", "assistant"]:

        save_chat_message(
            role,
            content,
            provider
        )


def load_chat_into_session(chat_id):

    if not current_user_id():
        return False

    messages = get_chat_messages(
        chat_id
    )

    st.session_state.chat_id = chat_id

    st.session_state.messages = messages

    return True


# ============================================================
# 05. CHAT TITLE GENERATOR
# ============================================================

def create_chat_title(prompt):

    prompt = str(prompt).strip()

    if not prompt:
        return "New Chat"

    title = re.sub(
        r"\s+",
        " ",
        prompt
    )

    return title[:55]


def update_chat_title(chat_id, title):

    if not current_user_id():
        return

    con = get_db()

    con.execute(
        """
        UPDATE chats
        SET title=?,updated_at=?
        WHERE id=? AND user_id=?
        """,
        (
            title[:100],
            now_iso(),
            chat_id,
            current_user_id()
        )
    )

    con.commit()
    con.close()


# ============================================================
# 06. START NEW CHAT
# ============================================================

def start_new_chat():

    st.session_state.chat_id = None

    st.session_state.messages = []

    st.session_state.last_answer = ""

    st.session_state.uploaded_context = ""

    if current_user_id():

        create_new_chat(
            "New Chat"
        )


# ============================================================
# 07. CHAT RESPONSE ENGINE
# ============================================================

def process_chat_prompt(prompt):

    prompt = str(prompt).strip()

    if not prompt:
        return None

    if not st.session_state.get("chat_id"):

        create_new_chat(
            create_chat_title(prompt)
        )

    if current_user_id():

        con = get_db()

        row = con.execute(
            """
            SELECT title
            FROM chats
            WHERE id=? AND user_id=?
            """,
            (
                st.session_state.chat_id,
                current_user_id()
            )
        ).fetchone()

        con.close()

        if row and row["title"] == "New Chat":

            update_chat_title(
                st.session_state.chat_id,
                create_chat_title(prompt)
            )

    history = get_current_chat_history()

    append_local_message(
        "user",
        prompt
    )

    extra_context = st.session_state.get(
        "uploaded_context",
        ""
    )

    result = smart_ai_response(
        prompt=prompt,
        history=history,
        extra_context=extra_context,
        preferred_provider=st.session_state.ai_provider
    )

    if result["success"]:

        answer = result["answer"]

        provider = result["provider"]

        append_local_message(
            "assistant",
            answer,
            provider
        )

        st.session_state.last_answer = answer

        st.session_state.last_provider = provider

        return result

    error = friendly_ai_error(
        result["errors"]
    )

    st.session_state.last_answer = error

    return result


# ============================================================
# 08. RESPONSE ACTIONS
# ============================================================

def render_response_actions(
    answer,
    provider=None
):

    st.markdown(
        "---"
    )

    col1, col2, col3 = st.columns(3)

    with col1:

        st.download_button(
            "⬇️ Download",
            data=response_as_markdown(answer),
            file_name="nextgen_response.md",
            mime="text/markdown",
            key=f"download_{uuid.uuid4().hex[:8]}"
        )

    with col2:

        st.download_button(
            "📄 JSON",
            data=response_as_json(
                answer,
                provider
            ),
            file_name="nextgen_response.json",
            mime="application/json",
            key=f"json_{uuid.uuid4().hex[:8]}"
        )

    with col3:

        st.caption(
            f"AI: {provider or 'Unknown'}"
        )

    st.text_area(
        "Copy response",
        value=answer,
        height=120,
        key=f"copy_{uuid.uuid4().hex[:8]}"
    )


# ============================================================
# 09. READ ALOUD
# ============================================================

def render_read_aloud(answer):

    st.markdown(
        "### 🔊 Read Aloud"
    )

    safe_text = json.dumps(
        str(answer),
        ensure_ascii=False
    )

    html = f"""
    <div style="
        background:#171d38;
        padding:14px;
        border-radius:12px;
        color:white;
    ">
      <button id="playButton"
        style="
          background:#7653db;
          color:white;
          padding:10px 18px;
          border:0;
          border-radius:9px;
          cursor:pointer;
          font-weight:bold;
        ">
        ▶ Play
      </button>

      <button id="stopButton"
        style="
          background:#34466e;
          color:white;
          padding:10px 18px;
          border:0;
          border-radius:9px;
          cursor:pointer;
          margin-left:8px;
        ">
        ■ Stop
      </button>

      <p id="voiceStatus"
        style="color:#b9b6d9;margin-top:12px;">
        Browser text-to-speech
      </p>
    </div>

    <script>
    const text = {safe_text};

    const play = document.getElementById("playButton");
    const stop = document.getElementById("stopButton");
    const status = document.getElementById("voiceStatus");

    play.onclick = () => {{
        window.speechSynthesis.cancel();

        const utterance =
            new SpeechSynthesisUtterance(text);

        utterance.rate = 1;
        utterance.pitch = 1;
        utterance.lang = "en-US";

        utterance.onstart = () => {{
            status.innerText = "Speaking...";
        }};

        utterance.onend = () => {{
            status.innerText = "Finished.";
        }};

        utterance.onerror = () => {{
            status.innerText = "Speech unavailable.";
        }};

        window.speechSynthesis.speak(utterance);
    }};

    stop.onclick = () => {{
        window.speechSynthesis.cancel();
        status.innerText = "Stopped.";
    }};
    </script>
    """

    st.components.v1.html(
        html,
        height=120
    )


# ============================================================
# 10. SOURCES DISPLAY
# ============================================================

def render_web_sources(sources):

    if not sources:
        return

    with st.expander(
        f"🌐 Web Sources ({len(sources)})"
    ):

        for index, source in enumerate(
            sources,
            start=1
        ):

            title = source.get(
                "title",
                f"Source {index}"
            )

            url = source.get(
                "url",
                ""
            )

            content = source.get(
                "content",
                ""
            )

            st.markdown(
                f"**{index}. {title}**"
            )

            if url.startswith(
                ("https://", "http://")
            ):

                st.markdown(
                    f"[Open Source]({url})"
                )

            st.write(
                truncate_text(
                    content,
                    500
                )
            )

            st.divider()


# ============================================================
# 11. CHAT INTERFACE
# ============================================================

def render_chat_interface():

    render_hero(
        "AI Chat",
        "Talk, create, learn and solve problems with NEXTGEN AI."
    )

    top1, top2, top3 = st.columns(
        [1, 1, 2]
    )

    with top1:

        if st.button(
            "＋ New Chat",
            key="chat_new_button",
            use_container_width=True
        ):

            start_new_chat()
            st.rerun()

    with top2:

        st.caption(
            f"Provider: {st.session_state.ai_provider}"
        )

    with top3:

        st.caption(
            "Automatic web search is enabled when useful."
        )

    st.divider()

    uploaded = st.file_uploader(
        "Attach a document for this chat",
        type=[
            "pdf",
            "docx",
            "txt",
            "md",
            "csv",
            "xlsx",
            "json",
            "py"
        ],
        key="chat_file_upload"
    )

    if uploaded is not None:

        if st.button(
            "Attach to Chat",
            key="attach_chat_file"
        ):

            try:

                extracted = extract_uploaded_file(
                    uploaded
                )

                st.session_state.uploaded_context = (
                    extracted
                )

                st.session_state.uploaded_filename = (
                    uploaded.name
                )

                st.success(
                    f"{uploaded.name} attached."
                )

            except Exception as exc:

                st.error(str(exc))

    if st.session_state.get(
        "uploaded_filename"
    ):

        st.info(
            "Attached: "
            + st.session_state.uploaded_filename
        )

        if st.button(
            "Remove Attached Document",
            key="remove_attached_document"
        ):

            st.session_state.uploaded_context = ""
            st.session_state.uploaded_filename = None

            st.rerun()

    # Display existing messages.

    for index, message in enumerate(
        st.session_state.messages
    ):

        role = message.get(
            "role",
            "assistant"
        )

        content = message.get(
            "content",
            ""
        )

        with st.chat_message(role):

            st.markdown(content)

            if role == "assistant":

                provider = message.get(
                    "provider"
                )

                if provider:

                    st.caption(
                        f"Generated by {provider}"
                    )

    # Chat input.

    prompt = st.chat_input(
        "Message NEXTGEN AI...",
        key="nextgen_chat_input"
    )

    if prompt:

        with st.spinner(
            "NEXTGEN AI is thinking..."
        ):

            result = process_chat_prompt(
                prompt
            )

        if result and result["success"]:

            st.rerun()

        elif result:

            st.error(
                friendly_ai_error(
                    result["errors"]
                )
            )


# ============================================================
# 12. CHAT HISTORY PAGE
# ============================================================

def render_chat_history_page():

    render_hero(
        "Chat History",
        "Access your saved conversations."
    )

    if not current_user_id():

        st.info(
            "Guest conversations इस session तक ही उपलब्ध हैं। "
            "History permanently save करने के लिए account में login करें।"
        )

        return

    chats = get_user_chats(
        limit=150
    )

    if not chats:

        render_empty_state(
            "No conversations yet",
            "Start chatting to build your history."
        )

        return

    for chat in chats:

        col1, col2, col3 = st.columns(
            [5, 1, 1]
        )

        with col1:

            st.markdown(
                f"**{chat['title']}**"
            )

            st.caption(
                chat["updated_at"]
            )

        with col2:

            if st.button(
                "Open",
                key=f"open_chat_{chat['id']}"
            ):

                load_chat_into_session(
                    chat["id"]
                )

                st.session_state.page = "AI Chat"

                st.rerun()

        with col3:

            if st.button(
                "Delete",
                key=f"delete_chat_{chat['id']}"
            ):

                delete_chat(
                    chat["id"]
                )

                st.rerun()


# ============================================================
# 13. CONVERSATION EXPORT
# ============================================================

def export_current_conversation():

    messages = get_current_chat_history()

    lines = [
        "# NEXTGEN AI Conversation",
        "",
        f"Created: {now_iso()}",
        ""
    ]

    for message in messages:

        role = message["role"].capitalize()

        lines.extend([
            f"## {role}",
            "",
            message["content"],
            ""
        ])

    return "\n".join(lines)


def render_conversation_export():

    st.markdown(
        "### Export Conversation"
    )

    content = export_current_conversation()

    st.download_button(
        "Download Complete Chat",
        data=content,
        file_name="nextgen_conversation.md",
        mime="text/markdown"
    )


# ============================================================
# 14. CHAT DATA SUMMARY
# ============================================================

def chat_statistics():

    if not current_user_id():

        return {
            "chats": 0,
            "messages": 0
        }

    con = get_db()

    chats = con.execute(
        """
        SELECT COUNT(*) AS total
        FROM chats
        WHERE user_id=?
        """,
        (current_user_id(),)
    ).fetchone()["total"]

    messages = con.execute(
        """
        SELECT COUNT(*) AS total
        FROM messages m
        JOIN chats c ON c.id=m.chat_id
        WHERE c.user_id=?
        """,
        (current_user_id(),)
    ).fetchone()["total"]

    con.close()

    return {
        "chats": chats,
        "messages": messages
    }


# ============================================================
# 15. CHAT SETTINGS
# ============================================================

def render_chat_settings():

    st.markdown(
        "### Chat Preferences"
    )

    st.checkbox(
        "Automatic web search when useful",
        key="web_search"
    )

    st.selectbox(
        "AI Provider",
        [
            "Auto",
            "Groq",
            "Gemini",
            "OpenAI",
            "Claude"
        ],
        key="ai_provider"
    )

    st.caption(
        "Automatic search केवल उन सवालों पर उपयोग होगा "
        "जिनमें ताजा जानकारी की जरूरत हो।"
    )


# ============================================================
# 16. FILE ASSISTANT QUICK ACTIONS
# ============================================================

def document_summary_prompt():
    return (
        "इस document का सरल और व्यवस्थित summary बनाओ। "
        "मुख्य बिंदु, जरूरी तथ्य और निष्कर्ष बताओ।"
    )


def document_question_prompt(question):
    return (
        "नीचे दिए गए document के आधार पर "
        "इस प्रश्न का उत्तर दो:\n\n"
        + str(question)
    )


def document_translation_prompt(language):
    return (
        f"इस document को {language} में translate करो। "
        "मूल अर्थ सुरक्षित रखो।"
    )


def document_key_points_prompt():
    return (
        "इस document के सबसे जरूरी points "
        "bullet list में निकालो।"
    )


# ============================================================
# 17. DOCUMENT QUICK ACTION UI
# ============================================================

def render_document_quick_actions():

    context = st.session_state.get(
        "uploaded_context",
        ""
    )

    if not context:
        return

    st.markdown(
        "### Document Quick Actions"
    )

    actions = {
        "Summarize": document_summary_prompt(),
        "Key Points": document_key_points_prompt(),
        "Explain Simply": (
            "इस document को आसान भाषा में "
            "step-by-step समझाओ।"
        ),
        "Create Questions": (
            "इस document से 10 महत्वपूर्ण "
            "प्रश्न और उनके उत्तर बनाओ।"
        )
    }

    columns = st.columns(2)

    for index, (label, prompt) in enumerate(
        actions.items()
    ):

        with columns[index % 2]:

            if st.button(
                label,
                key=f"doc_action_{index}"
            ):

                result = smart_ai_response(
                    prompt,
                    extra_context=context,
                    preferred_provider=st.session_state.ai_provider
                )

                if result["success"]:

                    st.markdown(
                        result["answer"]
                    )

                else:

                    st.error(
                        friendly_ai_error(
                            result["errors"]
                        )
                    )


# ============================================================
# 18. CHAT PAGE ROUTER
# ============================================================

def render_chat_module():

    tabs = st.tabs([
        "💬 AI Chat",
        "📚 Chat History",
        "📂 File Assistant",
        "⚙️ Chat Settings"
    ])

    with tabs[0]:

        render_chat_interface()

    with tabs[1]:

        render_chat_history_page()

    with tabs[2]:

        render_file_assistant()

        render_document_quick_actions()

    with tabs[3]:

        render_chat_settings()

        render_conversation_export()

        stats = chat_statistics()

        st.markdown(
            "### Your Usage"
        )

        c1, c2 = st.columns(2)

        c1.metric(
            "Saved Chats",
            stats["chats"]
        )

        c2.metric(
            "Saved Messages",
            stats["messages"]
        )


# ============================================================
# SECTION 3 COMPLETE
# NEXT: SECTION 4 — IMAGE GENERATION + IMAGE STUDIO
# ============================================================

# ============================================================
# NEXTGEN AI V15
# SECTION 4 — IMAGE GENERATION + IMAGE STUDIO
# ============================================================

# ============================================================
# 01. IMAGE CONFIGURATION
# ============================================================

IMAGE_RATIOS = {
    "Square 1:1": (1024, 1024),
    "Portrait 9:16": (576, 1024),
    "Landscape 16:9": (1024, 576),
    "Portrait 4:5": (819, 1024),
    "Landscape 4:3": (1024, 768),
    "Landscape 3:2": (1024, 683)
}

IMAGE_STYLES = [
    "Realistic Photography",
    "Cinematic",
    "3D Render",
    "Anime",
    "Digital Art",
    "Fantasy",
    "Minimalist",
    "Product Photography",
    "Architectural Visualization",
    "Watercolor",
    "Oil Painting",
    "Cyberpunk",
    "Editorial",
    "Portrait Photography",
    "Nature Photography"
]

IMAGE_LIGHTING = [
    "Natural lighting",
    "Golden hour",
    "Studio lighting",
    "Soft cinematic lighting",
    "Dramatic shadows",
    "Neon lighting",
    "Blue hour",
    "Sunset lighting",
    "Overcast daylight"
]

IMAGE_CAMERA = [
    "35mm photography",
    "50mm portrait lens",
    "85mm portrait lens",
    "Wide angle photography",
    "Macro photography",
    "Drone aerial view",
    "Professional studio camera",
    "Medium format photography"
]


# ============================================================
# 02. IMAGE PROMPT BUILDER
# ============================================================

def build_image_prompt(
    subject,
    style="Realistic Photography",
    lighting="Natural lighting",
    camera="50mm portrait lens",
    details="",
    mood="Professional",
    background="",
    quality="High detail"
):

    parts = [
        str(subject).strip(),
        f"Visual style: {style}",
        f"Lighting: {lighting}",
        f"Camera: {camera}",
        f"Mood: {mood}",
        f"Quality: {quality}"
    ]

    if background.strip():
        parts.append(
            f"Background: {background}"
        )

    if details.strip():
        parts.append(
            f"Additional details: {details}"
        )

    parts.append(
        "Carefully composed image, "
        "balanced composition, "
        "coherent perspective, "
        "professional visual quality."
    )

    return ", ".join(parts)


# ============================================================
# 03. NEGATIVE PROMPT BUILDER
# ============================================================

DEFAULT_NEGATIVE_PROMPT = (
    "low quality, blurry, pixelated, "
    "distorted perspective, poorly composed, "
    "unwanted text, watermark, logo artifacts, "
    "visual noise, oversaturated colors"
)


def build_negative_prompt(custom=""):

    if not custom.strip():
        return DEFAULT_NEGATIVE_PROMPT

    return (
        DEFAULT_NEGATIVE_PROMPT
        + ", "
        + custom.strip()
    )


# ============================================================
# 04. IMAGE DIMENSIONS
# ============================================================

def get_image_dimensions(ratio_name):

    return IMAGE_RATIOS.get(
        ratio_name,
        (1024, 1024)
    )


def image_aspect_ratio(width, height):

    if height == 0:
        return "1:1"

    ratio = width / height

    if abs(ratio - 1) < 0.03:
        return "1:1"

    if abs(ratio - 9 / 16) < 0.03:
        return "9:16"

    if abs(ratio - 16 / 9) < 0.03:
        return "16:9"

    if abs(ratio - 4 / 5) < 0.03:
        return "4:5"

    return f"{width}:{height}"


# ============================================================
# 05. CLOUDFLARE IMAGE GENERATION
# ============================================================

def generate_cloudflare_image(
    prompt,
    width=1024,
    height=1024
):

    if not CLOUDFLARE_ACCOUNT_ID:
        raise RuntimeError(
            "Cloudflare Account ID missing."
        )

    if not CLOUDFLARE_API_TOKEN:
        raise RuntimeError(
            "Cloudflare API token missing."
        )

    endpoint = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/"
        f"{IMAGE_MODEL}"
    )

    headers = {
        "Authorization": (
            f"Bearer {CLOUDFLARE_API_TOKEN}"
        ),
        "Content-Type": "application/json"
    }

    payload = {
        "prompt": prompt,
        "width": int(width),
        "height": int(height)
    }

    response = http_post(
        endpoint,
        headers=headers,
        json_data=payload,
        timeout=120
    )

    content_type = response.headers.get(
        "content-type",
        ""
    )

    if "image/" in content_type:

        return response.content

    data = response.json()

    if data.get("success") is False:
        raise RuntimeError(
            str(data.get("errors", "Cloudflare generation failed"))
        )

    result = data.get("result", {})

    if isinstance(result, dict):

        image_data = result.get(
            "image"
        )

        if image_data:

            return base64.b64decode(
                image_data
            )

    raise RuntimeError(
        "Cloudflare ने usable image return नहीं की। "
        "Model response format या API compatibility जाँचें।"
    )


# ============================================================
# 06. GEMINI IMAGE GENERATION FALLBACK
# ============================================================

def generate_gemini_image(
    prompt,
    aspect_ratio="1:1"
):

    if not GEMINI_API_KEY:
        raise RuntimeError(
            "Gemini API key missing."
        )

    model = get_secret(
        "GEMINI_IMAGE_MODEL",
        "gemini-2.0-flash-preview-image-generation"
    )

    endpoint = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key": GEMINI_API_KEY,
        "Content-Type": "application/json"
    }

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            f"Generate an image: {prompt}. "
                            f"Requested aspect ratio: {aspect_ratio}."
                        )
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": [
                "TEXT",
                "IMAGE"
            ]
        }
    }

    response = http_post(
        endpoint,
        headers=headers,
        json_data=payload,
        timeout=120
    )

    data = response.json()

    candidates = data.get(
        "candidates",
        []
    )

    if not candidates:
        raise RuntimeError(
            "Gemini returned no image candidates."
        )

    parts = candidates[0].get(
        "content",
        {}
    ).get(
        "parts",
        []
    )

    for part in parts:

        inline_data = part.get(
            "inlineData"
        ) or part.get(
            "inline_data"
        )

        if inline_data:

            encoded = inline_data.get(
                "data"
            )

            if encoded:
                return base64.b64decode(
                    encoded
                )

    raise RuntimeError(
        "Gemini ने image data return नहीं किया। "
        "Configured model image generation support करता है या नहीं, जाँचें।"
    )


# ============================================================
# 07. IMAGE GENERATION ROUTER
# ============================================================

def generate_image_auto(
    prompt,
    width=1024,
    height=1024
):

    errors = []

    aspect_ratio = image_aspect_ratio(
        width,
        height
    )

    # Primary provider: Cloudflare.

    if (
        CLOUDFLARE_ACCOUNT_ID
        and CLOUDFLARE_API_TOKEN
    ):

        try:

            image_data = generate_cloudflare_image(
                prompt,
                width,
                height
            )

            return {
                "success": True,
                "image": image_data,
                "provider": "Cloudflare",
                "errors": errors
            }

        except Exception as exc:

            errors.append(
                "Cloudflare: " + str(exc)[:250]
            )

            log_warning(
                errors[-1]
            )

    # Secondary provider: Gemini.

    if GEMINI_API_KEY:

        try:

            image_data = generate_gemini_image(
                prompt,
                aspect_ratio
            )

            return {
                "success": True,
                "image": image_data,
                "provider": "Gemini",
                "errors": errors
            }

        except Exception as exc:

            errors.append(
                "Gemini: " + str(exc)[:250]
            )

            log_warning(
                errors[-1]
            )

    return {
        "success": False,
        "image": None,
        "provider": None,
        "errors": errors
    }


# ============================================================
# 08. IMAGE VALIDATION
# ============================================================

def validate_generated_image(image_data):

    if not image_data:
        raise ValueError(
            "Empty image data."
        )

    if Image is None:
        raise RuntimeError(
            "Image validation के लिए Pillow install करें।"
        )

    try:

        image = Image.open(
            io.BytesIO(image_data)
        )

        image.verify()

        return True

    except Exception as exc:

        raise ValueError(
            "Generated data valid image नहीं है।"
        ) from exc


# ============================================================
# 09. SAVE GENERATED IMAGE
# ============================================================

def save_generated_image(
    image_data,
    prompt,
    provider
):

    validate_generated_image(
        image_data
    )

    filename = (
        f"nextgen_{datetime.now().strftime('%Y%m%d_%H%M%S')}_"
        f"{uuid.uuid4().hex[:6]}.png"
    )

    if current_user_id():

        directory = user_directory(
            current_user_id(),
            "images"
        )

    else:

        directory = IMAGE_DIR

    filepath = directory / filename

    filepath.write_bytes(
        image_data
    )

    if current_user_id():

        save_creation_record(
            title=prompt[:100],
            category="Image",
            filepath=str(filepath)
        )

    return filepath


# ============================================================
# 10. IMAGE PREVIEW
# ============================================================

def render_image_preview(
    image_data,
    caption="Generated Image"
):

    if Image is None:

        st.error(
            "Image preview के लिए Pillow install करें।"
        )

        return

    image = Image.open(
        io.BytesIO(image_data)
    )

    st.image(
        image,
        caption=caption,
        use_container_width=True
    )


# ============================================================
# 11. IMAGE DOWNLOAD
# ============================================================

def render_image_download(
    image_data,
    filename="nextgen_generated_image.png"
):

    st.download_button(
        "⬇️ Download Image",
        data=image_data,
        file_name=filename,
        mime="image/png",
        key=f"image_download_{uuid.uuid4().hex[:8]}"
    )


# ============================================================
# 12. IMAGE STYLE PRESETS
# ============================================================

IMAGE_PRESETS = {

    "Cinematic Portrait": {
        "style": "Realistic Photography",
        "lighting": "Soft cinematic lighting",
        "camera": "85mm portrait lens",
        "mood": "Cinematic and dramatic"
    },

    "Luxury Product": {
        "style": "Product Photography",
        "lighting": "Studio lighting",
        "camera": "Macro photography",
        "mood": "Premium luxury"
    },

    "Social Media Poster": {
        "style": "Digital Art",
        "lighting": "Dramatic shadows",
        "camera": "Professional studio camera",
        "mood": "Bold and modern"
    },

    "Nature Cinematic": {
        "style": "Nature Photography",
        "lighting": "Golden hour",
        "camera": "Wide angle photography",
        "mood": "Peaceful and immersive"
    },

    "3D Character": {
        "style": "3D Render",
        "lighting": "Studio lighting",
        "camera": "Professional studio camera",
        "mood": "Stylized and expressive"
    },

    "Anime Artwork": {
        "style": "Anime",
        "lighting": "Neon lighting",
        "camera": "Wide angle photography",
        "mood": "Vibrant and imaginative"
    }
}


# ============================================================
# 13. IMAGE PROMPT ENHANCER
# ============================================================

def enhance_image_prompt(
    basic_prompt,
    provider="Auto"
):

    instruction = f"""
Improve the following image generation prompt.

Make it:
- Clear and descriptive
- Visually coherent
- Specific about composition
- Specific about lighting
- Specific about camera perspective
- Suitable for professional image generation

Do not change the central subject.

Return only the improved image prompt.

Original prompt:
{basic_prompt}
"""

    result = generate_ai_response(
        prompt=instruction,
        preferred_provider=provider,
        temperature=0.6,
        max_tokens=1200
    )

    if result["success"]:

        return result["answer"]

    return basic_prompt


# ============================================================
# 14. IMAGE STUDIO MAIN UI
# ============================================================

def render_image_studio():

    render_hero(
        "AI Image Studio",
        "Create visual ideas, cinematic artwork and professional images."
    )

    st.markdown(
        "### 1. Describe Your Image"
    )

    subject = st.text_area(
        "Image prompt",
        placeholder=(
            "Example: A cinematic photograph of a futuristic "
            "city during sunset..."
        ),
        height=120,
        key="image_subject"
    )

    c1, c2 = st.columns(2)

    with c1:

        style = st.selectbox(
            "Visual Style",
            IMAGE_STYLES,
            key="image_style"
        )

        lighting = st.selectbox(
            "Lighting",
            IMAGE_LIGHTING,
            key="image_lighting"
        )

        camera = st.selectbox(
            "Camera / Lens",
            IMAGE_CAMERA,
            key="image_camera"
        )

    with c2:

        ratio = st.selectbox(
            "Aspect Ratio",
            list(IMAGE_RATIOS.keys()),
            index=0,
            key="image_ratio"
        )

        mood = st.selectbox(
            "Mood",
            [
                "Professional",
                "Luxury",
                "Dramatic",
                "Peaceful",
                "Mysterious",
                "Energetic",
                "Minimal",
                "Futuristic"
            ],
            key="image_mood"
        )

        quality = st.selectbox(
            "Quality Direction",
            [
                "High detail",
                "Photorealistic",
                "Editorial quality",
                "Commercial quality",
                "Fine art quality"
            ],
            key="image_quality"
        )

    background = st.text_input(
        "Background (optional)",
        key="image_background"
    )

    details = st.text_area(
        "Additional details",
        key="image_details",
        height=70
    )

    custom_negative = st.text_input(
        "Things to avoid (optional)",
        key="image_negative"
    )

    # Build prompt.

    if st.button(
        "✨ Build Professional Prompt",
        key="build_image_prompt_button"
    ):

        if subject.strip():

            final_prompt = build_image_prompt(
                subject=subject,
                style=style,
                lighting=lighting,
                camera=camera,
                details=details,
                mood=mood,
                background=background,
                quality=quality
            )

            st.session_state.generated_image_prompt = (
                final_prompt
            )

        else:

            st.warning(
                "पहले image का subject लिखें।"
            )

    current_prompt = st.session_state.get(
        "generated_image_prompt",
        ""
    )

    if current_prompt:

        st.markdown(
            "### Generated Prompt"
        )

        st.text_area(
            "Final image prompt",
            value=current_prompt,
            height=130,
            key="image_final_prompt_display"
        )

        if st.button(
            "🤖 Enhance Prompt with AI",
            key="enhance_image_prompt_button"
        ):

            with st.spinner(
                "Prompt improve हो रहा है..."
            ):

                enhanced = enhance_image_prompt(
                    current_prompt,
                    st.session_state.ai_provider
                )

                st.session_state.generated_image_prompt = (
                    enhanced
                )

            st.rerun()

    # Image generation.

    if st.button(
        "🎨 Generate Image",
        key="generate_image_button",
        type="primary"
    ):

        final_prompt = st.session_state.get(
            "generated_image_prompt",
            ""
        )

        if not final_prompt:
            final_prompt = build_image_prompt(
                subject=subject,
                style=style,
                lighting=lighting,
                camera=camera,
                details=details,
                mood=mood,
                background=background,
                quality=quality
            )

        if not subject.strip():

            st.warning(
                "Image description लिखें।"
            )

        else:

            width, height = get_image_dimensions(
                ratio
            )

            with st.spinner(
                "AI image generate कर रहा है..."
            ):

                result = generate_image_auto(
                    final_prompt,
                    width,
                    height
                )

            if result["success"]:

                try:

                    validate_generated_image(
                        result["image"]
                    )

                    filepath = save_generated_image(
                        result["image"],
                        final_prompt,
                        result["provider"]
                    )

                    st.session_state.last_image = (
                        result["image"]
                    )

                    st.session_state.last_image_path = (
                        str(filepath)
                    )

                    st.session_state.last_image_provider = (
                        result["provider"]
                    )

                    st.success(
                        "Image successfully generated!"
                    )

                except Exception as exc:

                    st.error(
                        f"Image save error: {exc}"
                    )

            else:

                st.error(
                    "Image generation failed."
                )

                for error in result["errors"]:

                    st.caption(error)

    # Display last generated image.

    image_data = st.session_state.get(
        "last_image"
    )

    if image_data:

        st.divider()

        st.markdown(
            "### Your Generated Image"
        )

        st.caption(
            "Provider: "
            + str(
                st.session_state.get(
                    "last_image_provider",
                    "Unknown"
                )
            )
        )

        render_image_preview(
            image_data,
            "NEXTGEN AI Generated Image"
        )

        render_image_download(
            image_data
        )


# ============================================================
# 15. IMAGE PRESET SELECTOR
# ============================================================

def render_image_presets():

    st.markdown(
        "### Quick Image Presets"
    )

    selected = st.selectbox(
        "Choose a preset",
        list(IMAGE_PRESETS.keys()),
        key="image_preset_selector"
    )

    preset = IMAGE_PRESETS[selected]

    st.json(preset)

    if st.button(
        "Apply Preset",
        key="apply_image_preset"
    ):

        st.session_state.image_style = (
            preset["style"]
        )

        st.session_state.image_lighting = (
            preset["lighting"]
        )

        st.session_state.image_camera = (
            preset["camera"]
        )

        st.session_state.image_mood = (
            preset["mood"]
        )

        st.success(
            f"{selected} preset selected."
        )


# ============================================================
# 16. MY IMAGE CREATIONS
# ============================================================

def render_my_image_creations():

    st.markdown(
        "### My Image Creations"
    )

    if not current_user_id():

        st.info(
            "Saved account creations देखने के लिए login करें।"
        )

        return

    creations = get_user_creations(
        limit=100
    )

    image_creations = [
        item
        for item in creations
        if item["category"] == "Image"
    ]

    if not image_creations:

        render_empty_state(
            "No saved images",
            "Your generated images will appear here."
        )

        return

    for creation in image_creations:

        filepath = Path(
            creation["filepath"]
        )

        if not filepath.exists():
            continue

        st.markdown(
            f"**{creation['title']}**"
        )

        try:

            st.image(
                str(filepath),
                use_container_width=True
            )

        except Exception:

            st.warning(
                "इस image को preview नहीं किया जा सका।"
            )

        with open(filepath, "rb") as file:

            st.download_button(
                "Download",
                data=file.read(),
                file_name=filepath.name,
                mime="image/png",
                key=f"creation_download_{creation['id']}"
            )

        st.divider()


# ============================================================
# 17. IMAGE STUDIO ROUTER
# ============================================================

def render_image_module():

    tabs = st.tabs([
        "🎨 Generate",
        "⚡ Presets",
        "🖼️ My Creations"
    ])

    with tabs[0]:

        render_image_studio()

    with tabs[1]:

        render_image_presets()

    with tabs[2]:

        render_my_image_creations()


# ============================================================
# SECTION 4 COMPLETE
# NEXT: SECTION 5 — UNIVERSAL LEARNING HUB
# ============================================================

# ============================================================
# SECTION 5 / 8
# UNIVERSAL LEARNING HUB
# AI TUTOR + NOTES + QUIZ + STUDY PLANNER + PROGRESS TRACKER
# ============================================================

import json
import re
from datetime import datetime, date, timedelta


# ------------------------------------------------------------
# 5.1 LEARNING CONFIGURATION
# ------------------------------------------------------------

LEARNING_LEVELS = [
    "Class 1", "Class 2", "Class 3", "Class 4",
    "Class 5", "Class 6", "Class 7", "Class 8",
    "Class 9", "Class 10", "Class 11", "Class 12",
    "College / University",
    "Competitive Exams",
    "Professional Learning",
    "Creative Skills"
]

LEARNING_SUBJECTS = [
    "Mathematics",
    "Science",
    "Physics",
    "Chemistry",
    "Biology",
    "English",
    "Hindi",
    "Social Science",
    "History",
    "Geography",
    "Civics",
    "Computer Science",
    "Python Programming",
    "Artificial Intelligence",
    "Logical Reasoning",
    "General Knowledge",
    "Current Affairs",
    "Business & Finance",
    "Video Editing",
    "Mobile Cinematography",
    "Graphic Design",
    "Other"
]

LEARNING_MODES = [
    "Explain Simply",
    "Detailed Explanation",
    "Make Study Notes",
    "Give Real-Life Examples",
    "Quick Revision",
    "Important Questions",
    "Step-by-Step Solution",
    "Teach Me Like a Tutor"
]


def learning_ai(prompt, system_instruction=None):
    """Use the existing NEXTGEN AI engine for learning tasks."""
    try:
        full_prompt = prompt

        if system_instruction:
            full_prompt = (
                system_instruction
                + "\n\nSTUDENT REQUEST:\n"
                + prompt
            )

        result = smart_ai_response(
            full_prompt,
            history=[],
            auto_search=False
        )

        return response_as_text(result)

    except Exception as first_error:
        try:
            result = generate_ai_response(
                prompt,
                history=[]
            )
            return response_as_text(result)
        except Exception as second_error:
            return (
                "AI Tutor अभी जवाब नहीं दे पाया।\n\n"
                f"Error: {str(second_error)[:300]}"
            )


# ------------------------------------------------------------
# 5.2 LEARNING SESSION STATE
# ------------------------------------------------------------

def initialize_learning_state():
    defaults = {
        "learning_level": "Class 7",
        "learning_subject": "Science",
        "learning_topic": "",
        "learning_output": "",
        "learning_task_type": "Explain Simply",
        "learning_quiz": [],
        "learning_quiz_answers": {},
        "learning_quiz_result": None,
        "learning_study_plan": "",
        "learning_current_page": "AI Tutor",
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


# ------------------------------------------------------------
# 5.3 STUDENT PROFILE AND PROGRESS
# ------------------------------------------------------------

def save_learning_progress(
    course,
    topic,
    status="Started",
    score=None
):
    """Save progress for signed-in users."""
    if not is_authenticated():
        return False

    try:
        user_id = current_user_id()

        with get_db() as conn:
            existing = conn.execute(
                """
                SELECT id
                FROM learning_progress
                WHERE user_id = ?
                AND course = ?
                AND topic = ?
                """,
                (str(user_id), str(course), str(topic))
            ).fetchone()

            if existing:
                conn.execute(
                    """
                    UPDATE learning_progress
                    SET status = ?,
                        score = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        score,
                        now_iso(),
                        existing["id"]
                    )
                )
            else:
                conn.execute(
                    """
                    INSERT INTO learning_progress
                    (user_id, course, topic, status, score, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(user_id),
                        str(course),
                        str(topic),
                        status,
                        score,
                        now_iso()
                    )
                )

            conn.commit()

        return True

    except Exception as e:
        logger.exception("Learning progress save failed: %s", e)
        return False


def get_learning_progress():
    if not is_authenticated():
        return []

    try:
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT course, topic, status, score, updated_at
                FROM learning_progress
                WHERE user_id = ?
                ORDER BY updated_at DESC
                """,
                (str(current_user_id()),)
            ).fetchall()

        return [dict(row) for row in rows]

    except Exception as e:
        logger.exception("Learning progress read failed: %s", e)
        return []


def render_learning_progress():
    st.subheader("📊 My Learning Progress")

    if not is_authenticated():
        st.info(
            "Guest mode में progress केवल इस session तक उपलब्ध है। "
            "Account बनाकर अपना learning progress save कर सकते हो।"
        )
        return

    progress = get_learning_progress()

    if not progress:
        render_empty_state(
            "अभी कोई learning progress नहीं है",
            "AI Tutor से कोई topic पढ़ना शुरू करो।"
        )
        return

    total = len(progress)
    completed = sum(
        1 for item in progress
        if item.get("status") == "Completed"
    )
    started = sum(
        1 for item in progress
        if item.get("status") == "Started"
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        render_metric("Total Topics", total)

    with col2:
        render_metric("Completed", completed)

    with col3:
        render_metric("In Progress", started)

    st.divider()

    for item in progress:
        with st.container(border=True):
            st.markdown(f"**{item['topic']}**")
            st.caption(item["course"])

            status = item.get("status", "Started")
            st.write(f"Status: {status}")

            if item.get("score") is not None:
                st.write(f"Quiz Score: {item['score']}%")

            st.caption(
                f"Updated: {item.get('updated_at', 'Unknown')}"
            )


# ------------------------------------------------------------
# 5.4 AI TUTOR
# ------------------------------------------------------------

def build_tutor_prompt(
    level,
    subject,
    topic,
    mode,
    extra_instructions=""
):
    return f"""
You are NEXTGEN AI's educational tutor.

STUDENT LEVEL: {level}
SUBJECT: {subject}
TOPIC: {topic}
TEACHING MODE: {mode}

TEACHING RULES:
1. Match the student's educational level.
2. Start with simple language.
3. Explain difficult words.
4. Use headings and bullet points.
5. Give examples wherever useful.
6. Show calculations step by step for mathematics.
7. Do not invent facts or formulas.
8. If syllabus information is uncertain, clearly say so.
9. Do not assume that every topic is in the student's syllabus.
10. End with a short recap.

ADDITIONAL INSTRUCTIONS:
{extra_instructions}

Teach the topic now.
"""


def render_ai_tutor():
    st.subheader("🎓 AI Tutor")

    st.caption(
        "अपना class, subject और topic चुनो। "
        "NEXTGEN AI तुम्हें step-by-step पढ़ाएगा।"
    )

    col1, col2 = st.columns(2)

    with col1:
        level = st.selectbox(
            "Your Learning Level",
            LEARNING_LEVELS,
            key="learning_level"
        )

    with col2:
        subject = st.selectbox(
            "Choose Subject",
            LEARNING_SUBJECTS,
            key="learning_subject"
        )

    topic = st.text_input(
        "Enter Topic",
        placeholder="Example: Integers, Electricity, Python Loops...",
        key="learning_topic"
    )

    mode = st.selectbox(
        "How should AI teach you?",
        LEARNING_MODES,
        key="learning_task_type"
    )

    extra = st.text_area(
        "Additional Instructions (Optional)",
        placeholder=(
            "Example: Explain in simple Hinglish, "
            "give 5 examples, avoid advanced topics..."
        ),
        height=90
    )

    if st.button(
        "🚀 Start Learning",
        type="primary",
        use_container_width=True
    ):
        if not topic.strip():
            st.warning("पहले अपना topic लिखो।")
            return

        prompt = build_tutor_prompt(
            level,
            subject,
            topic,
            mode,
            extra
        )

        with st.spinner("AI Tutor तुम्हारे लिए lesson तैयार कर रहा है..."):
            answer = learning_ai(prompt)

        st.session_state.learning_output = answer

        save_learning_progress(
            course=f"{level} - {subject}",
            topic=topic,
            status="Started"
        )

    if st.session_state.learning_output:
        st.divider()
        st.markdown("### 📖 Your Lesson")
        st.markdown(st.session_state.learning_output)

        st.download_button(
            "⬇️ Download Lesson",
            data=st.session_state.learning_output,
            file_name="nextgen_ai_lesson.md",
            mime="text/markdown",
            use_container_width=True
        )

        if st.button(
            "✅ Mark Topic as Completed",
            use_container_width=True
        ):
            save_learning_progress(
                course=(
                    f"{st.session_state.learning_level} - "
                    f"{st.session_state.learning_subject}"
                ),
                topic=st.session_state.learning_topic,
                status="Completed"
            )
            st.success("Topic progress updated!")


# ------------------------------------------------------------
# 5.5 SMART NOTES MAKER
# ------------------------------------------------------------

def generate_study_notes(
    level,
    subject,
    topic,
    note_style,
    source_text=""
):
    prompt = f"""
Create educational study notes.

Level: {level}
Subject: {subject}
Topic: {topic}
Style: {note_style}

SOURCE MATERIAL:
{source_text if source_text else "Use general educational knowledge."}

REQUIREMENTS:
- Use clear headings.
- Explain concepts in simple language.
- Include important definitions.
- Include formulas where relevant.
- Include examples.
- Include key points for revision.
- Do not invent textbook page numbers.
- Do not claim that questions are guaranteed to appear in exams.
- Clearly identify information that may need syllabus verification.

Make the notes organized and easy to revise.
"""

    return learning_ai(prompt)


def render_notes_maker():
    st.subheader("📝 Smart Notes Maker")

    col1, col2 = st.columns(2)

    with col1:
        level = st.selectbox(
            "Class / Level",
            LEARNING_LEVELS,
            key="notes_level"
        )

    with col2:
        subject = st.selectbox(
            "Subject",
            LEARNING_SUBJECTS,
            key="notes_subject"
        )

    topic = st.text_input(
        "Chapter or Topic",
        key="notes_topic",
        placeholder="Enter chapter name"
    )

    style = st.selectbox(
        "Notes Style",
        [
            "Short Revision Notes",
            "Detailed Notes",
            "Exam Preparation Notes",
            "Question and Answer Notes",
            "Formula Sheet",
            "Hinglish Notes",
            "Flashcards"
        ]
    )

    source = st.text_area(
        "Paste your textbook content (Optional)",
        height=150,
        placeholder="Paste the relevant chapter text here..."
    )

    if st.button(
        "✨ Generate Notes",
        type="primary",
        use_container_width=True
    ):
        if not topic.strip():
            st.warning("Chapter या topic लिखो।")
            return

        with st.spinner("Notes तैयार हो रहे हैं..."):
            notes = generate_study_notes(
                level,
                subject,
                topic,
                style,
                source
            )

        st.session_state.notes_result = notes

    if st.session_state.get("notes_result"):
        st.divider()
        st.markdown(st.session_state.notes_result)

        st.download_button(
            "⬇️ Download Notes",
            data=st.session_state.notes_result,
            file_name="NEXTGEN_AI_Study_Notes.md",
            mime="text/markdown",
            use_container_width=True
        )


# ------------------------------------------------------------
# 5.6 QUIZ GENERATOR
# ------------------------------------------------------------

def extract_json_array(text_value):
    """Safely extract a JSON array from an AI response."""
    if not text_value:
        return []

    cleaned = str(text_value).strip()

    cleaned = re.sub(
        r"^```(?:json)?",
        "",
        cleaned,
        flags=re.IGNORECASE
    )

    cleaned = re.sub(r"```$", "", cleaned).strip()

    try:
        data = json.loads(cleaned)
        if isinstance(data, list):
            return data
    except Exception:
        pass

    match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)

    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return data
        except Exception:
            pass

    return []


def generate_quiz_questions(
    level,
    subject,
    topic,
    number_of_questions,
    difficulty
):
    prompt = f"""
Generate exactly {number_of_questions} multiple-choice questions.

Level: {level}
Subject: {subject}
Topic: {topic}
Difficulty: {difficulty}

Return ONLY a valid JSON array.
Do not use Markdown code fences.

Required structure:
[
  {{
    "question": "Question text",
    "options": {{
      "A": "Option A",
      "B": "Option B",
      "C": "Option C",
      "D": "Option D"
    }},
    "answer": "A",
    "explanation": "Short explanation"
  }}
]

Rules:
- Exactly four options per question.
- Only one correct answer.
- Answer must be A, B, C, or D.
- Keep questions appropriate for the given level.
- Do not create ambiguous questions.
- Do not include information outside the topic.
"""

    result = learning_ai(prompt)
    questions = extract_json_array(result)

    valid_questions = []

    for question in questions:
        if not isinstance(question, dict):
            continue

        options = question.get("options", {})

        if not isinstance(options, dict):
            continue

        if not all(key in options for key in ["A", "B", "C", "D"]):
            continue

        answer = str(question.get("answer", "")).upper().strip()

        if answer not in ["A", "B", "C", "D"]:
            continue

        valid_questions.append({
            "question": str(question.get("question", "")),
            "options": options,
            "answer": answer,
            "explanation": str(
                question.get("explanation", "")
            )
        })

    return valid_questions


def render_quiz_generator():
    st.subheader("🧠 AI Quiz Generator")

    col1, col2 = st.columns(2)

    with col1:
        level = st.selectbox(
            "Learning Level",
            LEARNING_LEVELS,
            key="quiz_level"
        )

    with col2:
        subject = st.selectbox(
            "Subject",
            LEARNING_SUBJECTS,
            key="quiz_subject"
        )

    topic = st.text_input(
        "Quiz Topic",
        key="quiz_topic",
        placeholder="Example: Integers"
    )

    col3, col4 = st.columns(2)

    with col3:
        count = st.selectbox(
            "Number of Questions",
            [5, 10, 15, 20],
            index=1
        )

    with col4:
        difficulty = st.selectbox(
            "Difficulty",
            ["Easy", "Medium", "Hard", "Extreme"]
        )

    if st.button(
        "🎯 Generate Quiz",
        type="primary",
        use_container_width=True
    ):
        if not topic.strip():
            st.warning("Quiz topic लिखो।")
            return

        with st.spinner("Quiz questions बन रहे हैं..."):
            questions = generate_quiz_questions(
                level,
                subject,
                topic,
                count,
                difficulty
            )

        if not questions:
            st.error(
                "Quiz तैयार नहीं हो पाया। "
                "कृपया दोबारा कोशिश करो।"
            )
            return

        st.session_state.learning_quiz = questions
        st.session_state.learning_quiz_answers = {}
        st.session_state.learning_quiz_result = None

    questions = st.session_state.learning_quiz

    if questions:
        st.divider()
        st.markdown("### Your Quiz")

        with st.form("nextgen_learning_quiz_form"):
            answers = {}

            for index, question in enumerate(questions):
                st.markdown(
                    f"**Q{index + 1}. {question['question']}**"
                )

                options = question["options"]

                selected = st.radio(
                    f"Choose your answer for Q{index + 1}",
                    options=["A", "B", "C", "D"],
                    format_func=lambda key, opts=options: (
                        f"{key}. {opts.get(key, '')}"
                    ),
                    key=f"learning_quiz_answer_{index}",
                    index=None
                )

                answers[index] = selected
                st.divider()

            submitted = st.form_submit_button(
                "Submit Quiz",
                use_container_width=True
            )

        if submitted:
            correct = 0
            details = []

            for index, question in enumerate(questions):
                selected = answers.get(index)
                answer = question["answer"]

                is_correct = selected == answer

                if is_correct:
                    correct += 1

                details.append({
                    "question": question["question"],
                    "selected": selected,
                    "correct": answer,
                    "explanation": question["explanation"],
                    "is_correct": is_correct
                })

            score = round(
                (correct / len(questions)) * 100,
                1
            )

            st.session_state.learning_quiz_result = {
                "correct": correct,
                "total": len(questions),
                "score": score,
                "details": details
            }

            save_learning_progress(
                course=(
                    f"{st.session_state.get('quiz_level')} - "
                    f"{st.session_state.get('quiz_subject')}"
                ),
                topic=st.session_state.get("quiz_topic", "Quiz"),
                status="Completed",
                score=score
            )

    result = st.session_state.learning_quiz_result

    if result:
        st.divider()
        st.markdown("### 🏆 Quiz Result")

        col1, col2, col3 = st.columns(3)

        with col1:
            render_metric(
                "Correct",
                result["correct"]
            )

        with col2:
            render_metric(
                "Total",
                result["total"]
            )

        with col3:
            render_metric(
                "Score",
                f"{result['score']}%"
            )

        if result["score"] >= 80:
            st.success("Excellent work! बहुत अच्छा!")
        elif result["score"] >= 50:
            st.info("अच्छा प्रयास! थोड़ी और practice करो।")
        else:
            st.warning(
                "कोई बात नहीं। Explanations पढ़कर दोबारा practice करो।"
            )

        st.markdown("### Answer Review")

        for index, item in enumerate(result["details"]):
            icon = "✅" if item["is_correct"] else "❌"

            with st.expander(
                f"{icon} Question {index + 1}"
            ):
                st.write(item["question"])
                st.write(
                    f"Your Answer: {item['selected'] or 'Not answered'}"
                )
                st.write(
                    f"Correct Answer: {item['correct']}"
                )
                st.write(
                    f"Explanation: {item['explanation']}"
                )


# ------------------------------------------------------------
# 5.7 STEP-BY-STEP ANSWER SOLVER
# ------------------------------------------------------------

def render_answer_solver():
    st.subheader("✍️ Step-by-Step Answer Solver")

    level = st.selectbox(
        "Your Class / Level",
        LEARNING_LEVELS,
        key="solver_level"
    )

    subject = st.selectbox(
        "Subject",
        LEARNING_SUBJECTS,
        key="solver_subject"
    )

    question = st.text_area(
        "Enter Your Question",
        height=140,
        placeholder="यहाँ अपना question लिखो..."
    )

    explanation_style = st.selectbox(
        "Explanation Style",
        [
            "Very Simple",
            "Step by Step",
            "Detailed",
            "Exam Answer Format",
            "Hinglish"
        ]
    )

    if st.button(
        "Solve My Question",
        type="primary",
        use_container_width=True
    ):
        if not question.strip():
            st.warning("पहले question लिखो।")
            return

        prompt = f"""
Solve this educational question.

Student Level: {level}
Subject: {subject}
Explanation Style: {explanation_style}

QUESTION:
{question}

Instructions:
1. Understand the question carefully.
2. Explain the concept before solving if needed.
3. Show every important step.
4. Do not skip calculations.
5. Verify the final answer.
6. Use units where applicable.
7. If the question is unclear, explain what information is missing.
8. Finish with the final answer.
"""

        with st.spinner("Question solve हो रहा है..."):
            answer = learning_ai(prompt)

        st.session_state.solver_result = answer

    if st.session_state.get("solver_result"):
        st.divider()
        st.markdown(st.session_state.solver_result)


# ------------------------------------------------------------
# 5.8 SMART STUDY PLANNER
# ------------------------------------------------------------

def generate_study_plan(
    level,
    subjects,
    available_minutes,
    exam_date,
    weak_topics,
    preferences
):
    prompt = f"""
Create a realistic study plan for a student.

Level: {level}
Subjects: {subjects}
Daily available study time: {available_minutes} minutes
Exam date: {exam_date}
Topics needing more practice: {weak_topics}
Student preferences: {preferences}

Create:
1. Daily timetable.
2. Subject-wise time allocation.
3. Short breaks.
4. Revision sessions.
5. Practice question sessions.
6. Weekly progress review.
7. A realistic plan that allows sleep, school and rest.

Do not recommend excessive study hours.
Do not promise exam results.
Use a clear table where useful.
"""

    return learning_ai(prompt)


def render_study_planner():
    st.subheader("📅 Smart Study Planner")

    level = st.selectbox(
        "Your Level",
        LEARNING_LEVELS,
        key="planner_level"
    )

    subjects = st.multiselect(
        "Subjects to Study",
        LEARNING_SUBJECTS,
        default=["Mathematics", "Science"]
    )

    daily_minutes = st.slider(
        "Daily Study Time (minutes)",
        min_value=20,
        max_value=240,
        value=90,
        step=10
    )

    exam_date = st.date_input(
        "Exam Date",
        value=date.today() + timedelta(days=30),
        min_value=date.today()
    )

    weak_topics = st.text_area(
        "Topics You Find Difficult",
        placeholder="Example: Fractions, Electricity, Grammar..."
    )

    preferences = st.text_area(
        "Your Preferences",
        placeholder=(
            "Example: School in morning, "
            "short sessions, more math practice..."
        )
    )

    if st.button(
        "📚 Create My Study Plan",
        type="primary",
        use_container_width=True
    ):
        if not subjects:
            st.warning("कम से कम एक subject चुनो।")
            return

        with st.spinner("तुम्हारा study plan बन रहा है..."):
            plan = generate_study_plan(
                level,
                subjects,
                daily_minutes,
                exam_date.isoformat(),
                weak_topics,
                preferences
            )

        st.session_state.learning_study_plan = plan

    if st.session_state.learning_study_plan:
        st.divider()
        st.markdown("### Your Study Plan")
        st.markdown(st.session_state.learning_study_plan)

        st.download_button(
            "⬇️ Download Study Plan",
            data=st.session_state.learning_study_plan,
            file_name="NEXTGEN_AI_Study_Plan.md",
            mime="text/markdown",
            use_container_width=True
        )


# ------------------------------------------------------------
# 5.9 FLASHCARD GENERATOR
# ------------------------------------------------------------

def generate_flashcards(level, subject, topic, count):
    prompt = f"""
Generate {count} useful educational flashcards.

Level: {level}
Subject: {subject}
Topic: {topic}

Return only a JSON array:
[
  {{
    "front": "Question or term",
    "back": "Short accurate answer"
  }}
]

Keep answers concise and appropriate for the level.
"""

    result = learning_ai(prompt)
    cards = extract_json_array(result)

    valid_cards = []

    for card in cards:
        if isinstance(card, dict):
            front = card.get("front")
            back = card.get("back")

            if front and back:
                valid_cards.append({
                    "front": str(front),
                    "back": str(back)
                })

    return valid_cards


def render_flashcards():
    st.subheader("🗂️ AI Flashcards")

    level = st.selectbox(
        "Level",
        LEARNING_LEVELS,
        key="flashcard_level"
    )

    subject = st.selectbox(
        "Subject",
        LEARNING_SUBJECTS,
        key="flashcard_subject"
    )

    topic = st.text_input(
        "Topic",
        key="flashcard_topic"
    )

    count = st.select_slider(
        "Number of Flashcards",
        options=[5, 10, 15, 20],
        value=10
    )

    if st.button(
        "Generate Flashcards",
        type="primary",
        use_container_width=True
    ):
        if not topic.strip():
            st.warning("Topic लिखो।")
            return

        with st.spinner("Flashcards बन रहे हैं..."):
            cards = generate_flashcards(
                level,
                subject,
                topic,
                count
            )

        st.session_state.flashcards_result = cards

    cards = st.session_state.get("flashcards_result", [])

    if cards:
        st.divider()

        for index, card in enumerate(cards):
            with st.expander(
                f"Flashcard {index + 1}: {card['front']}"
            ):
                st.markdown("**Answer:**")
                st.write(card["back"])


# ------------------------------------------------------------
# 5.10 CREATIVE SKILLS LEARNING
# ------------------------------------------------------------

def render_creative_skills():
    st.subheader("🎬 Creative Skills Academy")

    st.caption(
        "Creative skills सीखो—beginner से advanced concepts तक।"
    )

    skill = st.selectbox(
        "Choose a Skill",
        [
            "Mobile Cinematography",
            "Video Editing",
            "Photography",
            "AI Image Creation",
            "AI Video Creation",
            "Graphic Design",
            "Python Programming",
            "Website Development",
            "App Development"
        ]
    )

    experience = st.selectbox(
        "Your Experience",
        [
            "Complete Beginner",
            "Beginner",
            "Intermediate",
            "Advanced"
        ]
    )

    goal = st.text_area(
        "What do you want to learn?",
        placeholder=(
            "Example: I want to shoot cinematic product videos "
            "using only my phone."
        )
    )

    if st.button(
        "Build My Learning Roadmap",
        type="primary",
        use_container_width=True
    ):
        if not goal.strip():
            st.warning("अपना learning goal लिखो।")
            return

        prompt = f"""
Create a structured learning roadmap.

Skill: {skill}
Experience: {experience}
Goal: {goal}

Include:
- Beginner-friendly learning stages.
- Important concepts.
- Safe practice exercises.
- Small projects.
- Common mistakes.
- How to evaluate progress.
- Free or built-in tools where possible.

Make the roadmap practical and realistic.
"""

        with st.spinner("Roadmap तैयार हो रहा है..."):
            roadmap = learning_ai(prompt)

        st.session_state.creative_roadmap = roadmap

    if st.session_state.get("creative_roadmap"):
        st.divider()
        st.markdown(
            st.session_state.creative_roadmap
        )


# ------------------------------------------------------------
# 5.11 LEARNING HUB DASHBOARD
# ------------------------------------------------------------

def render_learning_dashboard():
    st.markdown("## 🎓 Universal Learning Hub")

    st.caption(
        "Learn anything with your personal AI-powered tutor."
    )

    cards = [
        ("AI Tutor", "📖", "Learn any topic step by step."),
        ("Smart Notes", "📝", "Generate organized study notes."),
        ("Quiz Generator", "🧠", "Practice with AI-generated questions."),
        ("Answer Solver", "✍️", "Understand solutions step by step."),
        ("Study Planner", "📅", "Build a realistic study timetable."),
        ("Flashcards", "🗂️", "Revise important concepts."),
        ("Creative Academy", "🎬", "Learn practical creative skills."),
        ("My Progress", "📊", "Track your learning progress.")
    ]

    cols = st.columns(4)

    for index, (name, emoji, description) in enumerate(cards):
        with cols[index % 4]:
            with st.container(border=True):
                st.markdown(f"### {emoji}")
                st.markdown(f"**{name}**")
                st.caption(description)

    st.divider()

    page = st.radio(
        "Learning Tools",
        [
            "AI Tutor",
            "Smart Notes",
            "Quiz Generator",
            "Answer Solver",
            "Study Planner",
            "Flashcards",
            "Creative Academy",
            "My Progress"
        ],
        horizontal=True,
        key="learning_current_page"
    )

    st.divider()

    if page == "AI Tutor":
        render_ai_tutor()

    elif page == "Smart Notes":
        render_notes_maker()

    elif page == "Quiz Generator":
        render_quiz_generator()

    elif page == "Answer Solver":
        render_answer_solver()

    elif page == "Study Planner":
        render_study_planner()

    elif page == "Flashcards":
        render_flashcards()

    elif page == "Creative Academy":
        render_creative_skills()

    elif page == "My Progress":
        render_learning_progress()


# ------------------------------------------------------------
# 5.12 MAIN LEARNING MODULE ENTRY
# ------------------------------------------------------------

def render_learning_module():
    initialize_learning_state()
    render_learning_dashboard()

# END OF SECTION 5
# ============================================================

# ================================================================
# SECTION 6 / 8
# NEXTGEN AI TRADEZONE MAX
# MARKET DASHBOARD + STOCK SCREENER + PORTFOLIO + AI RESEARCH
# ================================================================

import math
from datetime import datetime, date, timedelta


# ================================================================
# 6.1 TRADEZONE CONFIGURATION
# ================================================================

TRADEZONE_MARKETS = {
    "NIFTY 50": "^NSEI",
    "SENSEX": "^BSESN",
    "BANK NIFTY": "^NSEBANK",
    "NASDAQ": "^IXIC",
    "S&P 500": "^GSPC",
    "DOW JONES": "^DJI",
    "FTSE 100": "^FTSE",
    "NIKKEI 225": "^N225",
}

TRADEZONE_STOCKS = {
    "RELIANCE": "RELIANCE.NS",
    "TCS": "TCS.NS",
    "INFOSYS": "INFY.NS",
    "HDFC BANK": "HDFCBANK.NS",
    "ICICI BANK": "ICICIBANK.NS",
    "WIPRO": "WIPRO.NS",
    "ITC": "ITC.NS",
    "TATA MOTORS": "TATAMOTORS.NS",
    "AAPL": "AAPL",
    "MSFT": "MSFT",
    "NVDA": "NVDA",
    "GOOGL": "GOOGL",
    "AMZN": "AMZN",
    "META": "META",
    "TSLA": "TSLA",
}

TRADEZONE_PERIODS = {
    "1 Day": "1d",
    "5 Days": "5d",
    "1 Month": "1mo",
    "3 Months": "3mo",
    "6 Months": "6mo",
    "1 Year": "1y",
    "2 Years": "2y",
    "5 Years": "5y",
}

TRADEZONE_SESSION_KEY = "tradezone_"


def tz_state(key, default=None):
    return st.session_state.get(
        TRADEZONE_SESSION_KEY + key,
        default
    )


def tz_set(key, value):
    st.session_state[TRADEZONE_SESSION_KEY + key] = value


def tz_format_currency(value, currency="₹"):
    try:
        return f"{currency}{float(value):,.2f}"
    except Exception:
        return "N/A"


def tz_percent(value):
    try:
        return f"{float(value):+.2f}%"
    except Exception:
        return "N/A"


# ================================================================
# 6.2 MARKET DATA ENGINE
# ================================================================

@st.cache_data(ttl=180, show_spinner=False)
def tz_fetch_history(symbol, period="1mo", interval="1d"):
    try:
        import yfinance as yf

        data = yf.Ticker(symbol).history(
            period=period,
            interval=interval,
            auto_adjust=True
        )

        if data is None or data.empty:
            return None

        return data

    except Exception as e:
        logger.warning("TradeZone history error: %s", e)
        return None


def tz_get_quote(symbol):
    history = tz_fetch_history(symbol, "5d", "1d")

    if history is None or history.empty:
        return None

    try:
        latest = float(history["Close"].iloc[-1])

        if len(history) > 1:
            previous = float(history["Close"].iloc[-2])
        else:
            previous = latest

        change = latest - previous

        percent = (
            (change / previous) * 100
            if previous else 0
        )

        return {
            "symbol": symbol,
            "price": latest,
            "previous": previous,
            "change": change,
            "percent": percent,
            "volume": float(history["Volume"].iloc[-1]),
            "date": str(history.index[-1]),
        }

    except Exception as e:
        logger.warning("TradeZone quote error: %s", e)
        return None


def tz_get_stock_info(symbol):
    try:
        import yfinance as yf

        info = yf.Ticker(symbol).info

        if not isinstance(info, dict):
            return {}

        return info

    except Exception:
        return {}


# ================================================================
# 6.3 MARKET OVERVIEW DASHBOARD
# ================================================================

def render_tz_market_cards():
    st.markdown("### 🌍 Global Market Overview")

    market_items = list(TRADEZONE_MARKETS.items())

    for start in range(0, len(market_items), 4):
        group = market_items[start:start + 4]
        columns = st.columns(4)

        for index, (name, symbol) in enumerate(group):
            quote = tz_get_quote(symbol)

            with columns[index]:
                with st.container(border=True):
                    st.markdown(f"**{name}**")

                    if quote:
                        st.metric(
                            "Latest Available",
                            f"{quote['price']:,.2f}",
                            f"{quote['change']:+,.2f} "
                            f"({quote['percent']:+.2f}%)"
                        )
                    else:
                        st.caption("Data unavailable")

    st.caption(
        "Prices may be delayed or represent the latest available "
        "market session. Verify prices with your broker before "
        "making financial decisions."
    )


def render_tz_market_summary():
    st.markdown("### 📊 Market Summary")

    if st.button("Refresh Market Data", key="tz_refresh_market"):
        tz_fetch_history.clear()
        st.rerun()

    render_tz_market_cards()


# ================================================================
# 6.4 STOCK SEARCH
# ================================================================

def tz_resolve_symbol(name):
    value = str(name).strip().upper()

    if value in TRADEZONE_STOCKS:
        return TRADEZONE_STOCKS[value]

    if value in TRADEZONE_MARKETS:
        return TRADEZONE_MARKETS[value]

    return value


def render_tz_stock_search():
    st.markdown("### 🔎 Stock Search")

    query = st.text_input(
        "Enter Company Name or Symbol",
        placeholder="Example: TCS, RELIANCE.NS, AAPL",
        key="tz_stock_search"
    )

    if st.button(
        "Search Stock",
        key="tz_search_button",
        use_container_width=True
    ):
        if query.strip():
            symbol = tz_resolve_symbol(query)
            quote = tz_get_quote(symbol)

            if quote:
                tz_set("searched_symbol", symbol)
            else:
                st.error("Stock data नहीं मिला। Symbol check करो।")

    symbol = tz_state("searched_symbol")

    if symbol:
        quote = tz_get_quote(symbol)

        if quote:
            st.markdown(f"#### {symbol}")

            c1, c2, c3 = st.columns(3)

            c1.metric("Price", f"{quote['price']:,.2f}")
            c2.metric("Change", f"{quote['change']:+,.2f}")
            c3.metric("Change %", tz_percent(quote["percent"]))

            st.caption(f"Data timestamp: {quote['date']}")


# ================================================================
# 6.5 STOCK DETAILS
# ================================================================

def render_tz_stock_details():
    st.markdown("### 🏢 Company Fundamentals")

    names = list(TRADEZONE_STOCKS.keys())

    selected = st.selectbox(
        "Select Company",
        names,
        key="tz_fundamental_stock"
    )

    symbol = TRADEZONE_STOCKS[selected]

    if st.button(
        "Load Company Details",
        key="tz_load_fundamentals"
    ):
        info = tz_get_stock_info(symbol)
        tz_set("fundamental_info", info)
        tz_set("fundamental_symbol", symbol)

    info = tz_state("fundamental_info", {})

    if info and tz_state("fundamental_symbol") == symbol:
        fields = [
            ("Company", "longName"),
            ("Sector", "sector"),
            ("Industry", "industry"),
            ("Market Cap", "marketCap"),
            ("P/E Ratio", "trailingPE"),
            ("Forward P/E", "forwardPE"),
            ("Dividend Yield", "dividendYield"),
            ("52 Week High", "fiftyTwoWeekHigh"),
            ("52 Week Low", "fiftyTwoWeekLow"),
            ("Website", "website"),
        ]

        for label, key in fields:
            value = info.get(key, "N/A")

            if key == "marketCap" and isinstance(value, (int, float)):
                value = f"{value:,.0f}"

            st.write(f"**{label}:** {value}")

    elif not info:
        st.info("Company details load करने के लिए button दबाओ।")


# ================================================================
# 6.6 HISTORICAL STOCK CHART
# ================================================================

def render_tz_advanced_chart():
    st.markdown("### 📈 Advanced Stock Chart")

    all_symbols = {
        **TRADEZONE_MARKETS,
        **TRADEZONE_STOCKS
    }

    selected = st.selectbox(
        "Choose Market or Stock",
        list(all_symbols.keys()),
        key="tz_chart_symbol"
    )

    period_name = st.selectbox(
        "Select Time Period",
        list(TRADEZONE_PERIODS.keys()),
        key="tz_chart_period"
    )

    symbol = all_symbols[selected]
    period = TRADEZONE_PERIODS[period_name]

    history = tz_fetch_history(symbol, period, "1d")

    if history is None or history.empty:
        st.warning("Chart data currently unavailable.")
        return

    chart_type = st.radio(
        "Chart Data",
        ["Closing Price", "Volume"],
        horizontal=True
    )

    if chart_type == "Closing Price":
        st.line_chart(history["Close"])
    else:
        st.bar_chart(history["Volume"])

    with st.expander("Historical Data Table"):
        st.dataframe(
            history.tail(100),
            use_container_width=True
        )


# ================================================================
# 6.7 TECHNICAL INDICATORS
# ================================================================

def tz_calculate_indicators(history):
    if history is None or len(history) < 2:
        return None

    close = history["Close"]

    result = {
        "close": close,
        "sma_20": close.rolling(20).mean(),
        "sma_50": close.rolling(50).mean(),
        "ema_20": close.ewm(span=20, adjust=False).mean(),
    }

    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.rolling(14).mean()
    avg_loss = loss.rolling(14).mean()

    rs = avg_gain / avg_loss.replace(0, float("nan"))

    result["rsi"] = 100 - (100 / (1 + rs))

    result["daily_return"] = close.pct_change() * 100

    return result


def render_tz_indicators():
    st.markdown("### 📉 Technical Indicators")

    selected = st.selectbox(
        "Choose Stock",
        list(TRADEZONE_STOCKS.keys()),
        key="tz_indicator_stock"
    )

    symbol = TRADEZONE_STOCKS[selected]
    history = tz_fetch_history(symbol, "1y", "1d")

    indicators = tz_calculate_indicators(history)

    if not indicators:
        st.warning("Not enough historical data.")
        return

    latest = history["Close"].iloc[-1]

    rsi_series = indicators["rsi"].dropna()

    sma20 = indicators["sma_20"].dropna()
    sma50 = indicators["sma_50"].dropna()

    c1, c2, c3 = st.columns(3)

    c1.metric("Latest Close", f"{latest:,.2f}")

    if not rsi_series.empty:
        c2.metric("RSI (14)", f"{rsi_series.iloc[-1]:.2f}")

    if not sma20.empty:
        c3.metric("SMA 20", f"{sma20.iloc[-1]:,.2f}")

    chart_data = {
        "Close": indicators["close"],
        "SMA 20": indicators["sma_20"],
        "SMA 50": indicators["sma_50"],
        "EMA 20": indicators["ema_20"],
    }

    import pandas as pd

    st.line_chart(pd.DataFrame(chart_data))

    if not rsi_series.empty:
        st.markdown("#### RSI History")
        st.line_chart(indicators["rsi"])

    st.caption(
        "Technical indicators are educational tools, not "
        "reliable predictions or guaranteed trading signals."
    )


# ================================================================
# 6.8 STOCK SCREENER
# ================================================================

def render_tz_stock_screener():
    st.markdown("### 🧪 Stock Screener")

    minimum_change = st.slider(
        "Minimum absolute daily change (%)",
        min_value=0.0,
        max_value=10.0,
        value=1.0,
        step=0.5
    )

    direction = st.selectbox(
        "Filter",
        ["All", "Positive Change", "Negative Change"]
    )

    if st.button(
        "Run Stock Screener",
        key="tz_run_screener",
        use_container_width=True
    ):
        results = []

        for name, symbol in TRADEZONE_STOCKS.items():
            quote = tz_get_quote(symbol)

            if not quote:
                continue

            change = quote["percent"]

            if abs(change) < minimum_change:
                continue

            if direction == "Positive Change" and change <= 0:
                continue

            if direction == "Negative Change" and change >= 0:
                continue

            results.append({
                "Company": name,
                "Symbol": symbol,
                "Price": quote["price"],
                "Change %": change,
                "Volume": quote["volume"],
            })

        tz_set("screener_results", results)

    results = tz_state("screener_results", [])

    if results:
        st.dataframe(
            results,
            use_container_width=True
        )
    elif results == []:
        st.info("Screener चलाने के लिए button दबाओ।")


# ================================================================
# 6.9 WATCHLIST MANAGEMENT
# ================================================================

def tz_get_watchlist():
    return tz_state("watchlist", [
        "RELIANCE",
        "TCS",
        "AAPL",
        "MSFT",
        "NVDA"
    ])


def render_tz_watchlist():
    st.markdown("### ⭐ My Watchlist")

    watchlist = tz_get_watchlist()

    available = list(TRADEZONE_STOCKS.keys())

    new_stock = st.selectbox(
        "Add a Stock",
        available,
        key="tz_add_watchlist_stock"
    )

    if st.button("➕ Add to Watchlist"):
        if new_stock not in watchlist:
            watchlist.append(new_stock)
            tz_set("watchlist", watchlist)
            st.rerun()
        else:
            st.info("Stock पहले से watchlist में है।")

    for name in watchlist:
        symbol = TRADEZONE_STOCKS.get(name)

        if not symbol:
            continue

        quote = tz_get_quote(symbol)

        with st.container(border=True):
            left, right = st.columns([4, 1])

            with left:
                st.markdown(f"**{name}**")

                if quote:
                    st.metric(
                        "Latest Available Price",
                        f"{quote['price']:,.2f}",
                        tz_percent(quote["percent"])
                    )
                else:
                    st.caption("Data unavailable")

            with right:
                if st.button(
                    "Remove",
                    key=f"tz_remove_{name}"
                ):
                    watchlist.remove(name)
                    tz_set("watchlist", watchlist)
                    st.rerun()


# ================================================================
# 6.10 PORTFOLIO CALCULATOR
# ================================================================

def tz_calculate_holding(quantity, buy_price, current_price):
    invested = quantity * buy_price
    current_value = quantity * current_price

    profit_loss = current_value - invested

    percentage = (
        profit_loss / invested * 100
        if invested else 0
    )

    return {
        "invested": invested,
        "current": current_value,
        "profit_loss": profit_loss,
        "percentage": percentage
    }


def render_tz_portfolio():
    st.markdown("### 💼 Portfolio Tracker")

    holdings = tz_state("portfolio", [])

    with st.form("tz_add_portfolio_form"):
        stock_name = st.selectbox(
            "Stock",
            list(TRADEZONE_STOCKS.keys())
        )

        quantity = st.number_input(
            "Quantity",
            min_value=0.0,
            value=1.0
        )

        buy_price = st.number_input(
            "Average Buy Price",
            min_value=0.0,
            value=0.0
        )

        submitted = st.form_submit_button(
            "Add Holding",
            use_container_width=True
        )

    if submitted:
        if quantity <= 0 or buy_price <= 0:
            st.warning("Valid quantity और buy price डालो।")
        else:
            holdings.append({
                "name": stock_name,
                "symbol": TRADEZONE_STOCKS[stock_name],
                "quantity": quantity,
                "buy_price": buy_price
            })

            tz_set("portfolio", holdings)
            st.success("Holding added!")
            st.rerun()

    if not holdings:
        st.info("अभी portfolio खाली है।")
        return

    total_invested = 0
    total_current = 0
    portfolio_rows = []

    for index, holding in enumerate(holdings):
        quote = tz_get_quote(holding["symbol"])

        if not quote:
            continue

        result = tz_calculate_holding(
            holding["quantity"],
            holding["buy_price"],
            quote["price"]
        )

        total_invested += result["invested"]
        total_current += result["current"]

        portfolio_rows.append({
            "Stock": holding["name"],
            "Quantity": holding["quantity"],
            "Buy Price": holding["buy_price"],
            "Latest Price": quote["price"],
            "Invested": result["invested"],
            "Current Value": result["current"],
            "P/L": result["profit_loss"],
            "P/L %": result["percentage"],
        })

        if st.button(
            f"Remove {holding['name']} #{index + 1}",
            key=f"tz_remove_holding_{index}"
        ):
            holdings.pop(index)
            tz_set("portfolio", holdings)
            st.rerun()

    total_profit_loss = total_current - total_invested

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Total Invested",
        tz_format_currency(total_invested)
    )

    c2.metric(
        "Current Value",
        tz_format_currency(total_current)
    )

    c3.metric(
        "Total P/L",
        tz_format_currency(total_profit_loss),
        f"{(total_profit_loss / total_invested * 100):+.2f}%"
        if total_invested else None
    )

    st.dataframe(
        portfolio_rows,
        use_container_width=True
    )


# ================================================================
# 6.11 PRICE ALERTS
# ================================================================

def render_tz_price_alerts():
    st.markdown("### 🔔 Price Alerts")

    alerts = tz_state("price_alerts", [])

    with st.form("tz_price_alert_form"):
        stock = st.selectbox(
            "Select Stock",
            list(TRADEZONE_STOCKS.keys())
        )

        target_price = st.number_input(
            "Target Price",
            min_value=0.01,
            value=100.0
        )

        condition = st.radio(
            "Alert Condition",
            ["Above Target", "Below Target"]
        )

        submitted = st.form_submit_button("Create Alert")

    if submitted:
        alerts.append({
            "stock": stock,
            "symbol": TRADEZONE_STOCKS[stock],
            "target": target_price,
            "condition": condition
        })

        tz_set("price_alerts", alerts)
        st.success("Alert created!")
        st.rerun()

    if alerts:
        for index, alert in enumerate(alerts):
            quote = tz_get_quote(alert["symbol"])

            with st.container(border=True):
                st.write(
                    f"**{alert['stock']}** — "
                    f"{alert['condition']} "
                    f"{alert['target']:,.2f}"
                )

                if quote:
                    st.write(
                        f"Latest available: {quote['price']:,.2f}"
                    )

                    triggered = (
                        quote["price"] >= alert["target"]
                        if alert["condition"] == "Above Target"
                        else quote["price"] <= alert["target"]
                    )

                    if triggered:
                        st.warning(
                            "Target condition currently met. "
                            "This is a displayed check, not a background alert."
                        )

                if st.button(
                    "Delete Alert",
                    key=f"tz_delete_alert_{index}"
                ):
                    alerts.pop(index)
                    tz_set("price_alerts", alerts)
                    st.rerun()


# ================================================================
# 6.12 AI STOCK RESEARCH
# ================================================================

def render_tz_ai_research():
    st.markdown("### 🤖 AI Stock Research Assistant")

    stock = st.selectbox(
        "Choose Company",
        list(TRADEZONE_STOCKS.keys()),
        key="tz_ai_stock"
    )

    research_type = st.selectbox(
        "Research Type",
        [
            "Company Overview",
            "Business Model",
            "Fundamental Analysis",
            "Risk Analysis",
            "Industry Analysis",
            "Financial Concepts",
            "Compare Two Companies"
        ]
    )

    extra = st.text_area(
        "What do you want to know?",
        placeholder="Ask your research question..."
    )

    second_stock = None

    if research_type == "Compare Two Companies":
        second_stock = st.selectbox(
            "Compare With",
            list(TRADEZONE_STOCKS.keys()),
            key="tz_ai_compare_stock"
        )

    if st.button(
        "Generate AI Research",
        type="primary",
        use_container_width=True
    ):
        symbol = TRADEZONE_STOCKS[stock]
        quote = tz_get_quote(symbol)
        info = tz_get_stock_info(symbol)

        context = {
            "company": stock,
            "symbol": symbol,
            "latest_available_quote": quote,
            "company_information": {
                key: info.get(key)
                for key in [
                    "longName",
                    "sector",
                    "industry",
                    "marketCap",
                    "trailingPE",
                    "forwardPE",
                    "fiftyTwoWeekHigh",
                    "fiftyTwoWeekLow"
                ]
            }
        }

        if second_stock:
            second_symbol = TRADEZONE_STOCKS[second_stock]
            context["comparison_company"] = second_stock
            context["comparison_symbol"] = second_symbol
            context["comparison_data"] = tz_get_stock_info(
                second_symbol
            )

        prompt = f"""
You are NEXTGEN AI's educational financial research assistant.

Research type: {research_type}

Research question: {extra or "Provide an overview."}

Available data:
{json.dumps(context, default=str, indent=2)}

Prepare a structured educational report with:
1. Overview.
2. Important observations.
3. Business and industry context.
4. Possible risks.
5. Data limitations.
6. Questions a researcher should investigate next.

Important:
- Do not guarantee returns.
- Do not tell the student to buy or sell.
- Do not invent financial figures.
- Distinguish facts from interpretation.
- Explain technical financial terms simply.
- Mention that historical performance does not guarantee future results.
"""

        with st.spinner("AI research report तैयार हो रही है..."):
            report = learning_ai(prompt)

        tz_set("ai_research_result", report)

    report = tz_state("ai_research_result")

    if report:
        st.divider()
        st.markdown(report)

        st.download_button(
            "Download Research Report",
            data=report,
            file_name="TradeZone_AI_Research.md",
            mime="text/markdown"
        )


# ================================================================
# 6.13 MARKET NEWS SEARCH
# ================================================================

def render_tz_market_news():
    st.markdown("### 📰 Market News Research")

    query = st.text_input(
        "Enter Market News Topic",
        placeholder="Example: Indian stock market today"
    )

    if st.button("Research Market News"):
        if not query.strip():
            st.warning("Search topic लिखो।")
            return

        try:
            results = search_web_tavily(query)

            if results:
                formatted = format_search_results(results)
                st.session_state.tz_news_result = formatted
            else:
                st.info("कोई news result नहीं मिला।")

        except Exception as e:
            st.error(f"News search failed: {e}")

    news = st.session_state.get("tz_news_result")

    if news:
        st.markdown(news)


# ================================================================
# 6.14 TRADING JOURNAL
# ================================================================

def render_tz_trading_journal():
    st.markdown("### 📔 Trading & Research Journal")

    if not is_authenticated():
        st.info(
            "Journal database में save करने के लिए login करना जरूरी है।"
        )
        return

    with st.form("tz_journal_form"):
        title = st.text_input(
            "Entry Title",
            placeholder="Example: NIFTY market observation"
        )

        category = st.selectbox(
            "Entry Type",
            [
                "Market Observation",
                "Research",
                "Learning",
                "Risk Review",
                "Portfolio Note"
            ]
        )

        notes = st.text_area(
            "Your Notes",
            height=140
        )

        submitted = st.form_submit_button("Save Journal Entry")

    if submitted:
        if not title.strip() or not notes.strip():
            st.warning("Title और notes दोनों लिखो।")
        else:
            try:
                with get_db() as conn:
                    conn.execute(
                        """
                        INSERT INTO trade_journal
                        (user_id, title, category, notes, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            str(current_user_id()),
                            title,
                            category,
                            notes,
                            now_iso()
                        )
                    )
                    conn.commit()

                st.success("Journal entry saved!")

            except Exception as e:
                logger.exception("Journal save failed: %s", e)
                st.error(
                    "Journal save नहीं हुआ। "
                    "अपने database table schema को check करो।"
                )

    st.divider()
    st.markdown("#### Previous Journal Entries")

    try:
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT title, category, notes, created_at
                FROM trade_journal
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT 50
                """,
                (str(current_user_id()),)
            ).fetchall()

        for row in rows:
            with st.expander(row["title"]):
                st.caption(
                    f"{row['category']} | {row['created_at']}"
                )
                st.write(row["notes"])

    except Exception as e:
        logger.warning("Journal history error: %s", e)


# ================================================================
# 6.15 RISK EDUCATION CALCULATOR
# ================================================================

def render_tz_risk_calculator():
    st.markdown("### 🛡️ Risk Education Calculator")

    capital = st.number_input(
        "Example Portfolio Amount",
        min_value=0.0,
        value=10000.0
    )

    risk_percent = st.slider(
        "Illustrative Risk Percentage",
        min_value=0.5,
        max_value=10.0,
        value=1.0,
        step=0.5
    )

    hypothetical_loss = capital * risk_percent / 100

    st.metric(
        "Illustrative Loss Amount",
        tz_format_currency(hypothetical_loss)
    )

    st.caption(
        "यह केवल financial education calculator है। "
        "यह किसी वास्तविक trade या investment की सलाह नहीं है।"
    )


# ================================================================
# 6.16 TRADEZONE HOME DASHBOARD
# ================================================================

def render_tradezone_home():
    st.markdown("# 🚀 NEXTGEN TRADEZONE MAX")

    st.caption(
        "A unified market research, stock tracking "
        "and financial learning workspace."
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("**🌍 Global Markets**")
        st.caption("Indices and market overview")

    with col2:
        st.markdown("**📊 Analytics**")
        st.caption("Charts and technical indicators")

    with col3:
        st.markdown("**🤖 AI Research**")
        st.caption("Understand companies and financial data")

    st.divider()
    render_tz_market_summary()


# ================================================================
# 6.17 TRADEZONE MAIN INTERFACE
# ================================================================

def render_tradezone():
    st.markdown("# 📈 NEXTGEN AI TRADEZONE MAX")

    st.caption(
        "Markets • Analytics • Watchlists • Portfolio • AI Research"
    )

    tabs = st.tabs([
        "🏠 Dashboard",
        "🔎 Search",
        "📊 Charts",
        "🧪 Screener",
        "⭐ Watchlist",
        "💼 Portfolio",
        "🔔 Alerts",
        "🏢 Fundamentals",
        "📉 Indicators",
        "🤖 AI Research",
        "📰 News",
        "📔 Journal",
        "🛡️ Risk"
    ])

    with tabs[0]:
        render_tradezone_home()

    with tabs[1]:
        render_tz_stock_search()

    with tabs[2]:
        render_tz_advanced_chart()

    with tabs[3]:
        render_tz_stock_screener()

    with tabs[4]:
        render_tz_watchlist()

    with tabs[5]:
        render_tz_portfolio()

    with tabs[6]:
        render_tz_price_alerts()

    with tabs[7]:
        render_tz_stock_details()

    with tabs[8]:
        render_tz_indicators()

    with tabs[9]:
        render_tz_ai_research()

    with tabs[10]:
        render_tz_market_news()

    with tabs[11]:
        render_tz_trading_journal()

    with tabs[12]:
        render_tz_risk_calculator()


# ================================================================
# END OF SECTION 6 / 8
# ================================================================

# ================================================================
# SECTION 7 / 8
# NEXTGEN AI EDITING STUDIO MAX
# VIDEO EDITOR + TRIM + MERGE + FILTERS + TEXT + AUDIO + EXPORT
# ================================================================

import os
import io
import shutil
import tempfile
import subprocess
from pathlib import Path


# ================================================================
# 7.1 EDITOR CONFIGURATION
# ================================================================

VIDEO_FORMATS = ["mp4", "mov", "mkv", "avi", "webm"]
AUDIO_FORMATS = ["mp3", "wav", "aac", "m4a", "ogg"]

VIDEO_FILTER_PRESETS = {
    "Original": "null",
    "Cinematic": "eq=contrast=1.12:saturation=1.18:brightness=-0.02",
    "Warm": "colorbalance=rs=0.08:gs=0.02:bs=-0.05",
    "Cool": "colorbalance=rs=-0.04:gs=0.01:bs=0.08",
    "Black & White": "hue=s=0",
    "Vintage": "eq=contrast=0.95:saturation=0.75:brightness=0.03",
    "Bright": "eq=brightness=0.08:contrast=1.05",
    "High Contrast": "eq=contrast=1.35:saturation=1.12",
    "Soft": "gblur=sigma=0.5",
}

VIDEO_RESOLUTIONS = {
    "Original": None,
    "720p": "1280:720",
    "1080p": "1920:1080",
    "Vertical 9:16": "1080:1920",
    "Square 1:1": "1080:1080",
}

EDITOR_TEMP_DIR = Path(tempfile.gettempdir()) / "nextgen_ai_editor"
EDITOR_TEMP_DIR.mkdir(parents=True, exist_ok=True)


# ================================================================
# 7.2 FFmpeg AVAILABILITY
# ================================================================

def editor_ffmpeg_path():
    return shutil.which("ffmpeg")


def editor_ffprobe_path():
    return shutil.which("ffprobe")


def editor_check_environment():
    ffmpeg = editor_ffmpeg_path()
    ffprobe = editor_ffprobe_path()

    if not ffmpeg:
        st.error(
            "FFmpeg नहीं मिला। FFmpeg install करके PATH में add करो।"
        )
        return False

    if not ffprobe:
        st.warning(
            "FFprobe नहीं मिला। कुछ video information features "
            "काम नहीं कर सकते।"
        )

    return True


def editor_run_command(command, timeout=900):
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False
        )

        if result.returncode != 0:
            error = result.stderr[-2500:] if result.stderr else (
                "Unknown FFmpeg error"
            )
            return False, error

        return True, result.stderr

    except subprocess.TimeoutExpired:
        return False, "Video processing timeout हो गया।"

    except Exception as e:
        return False, str(e)


# ================================================================
# 7.3 FILE MANAGEMENT
# ================================================================

def editor_safe_filename(filename):
    name = Path(filename).name
    safe = "".join(
        char for char in name
        if char.isalnum() or char in "._- "
    )
    return safe[:100] or "video.mp4"


def editor_save_uploaded_file(uploaded_file):
    if uploaded_file is None:
        return None

    filename = editor_safe_filename(uploaded_file.name)
    suffix = Path(filename).suffix.lower()

    if suffix not in (
        [f".{x}" for x in VIDEO_FORMATS]
        + [f".{x}" for x in AUDIO_FORMATS]
    ):
        raise ValueError("Unsupported file format.")

    destination = EDITOR_TEMP_DIR / (
        f"{uuid.uuid4().hex}_{filename}"
    )

    with open(destination, "wb") as file:
        file.write(uploaded_file.getbuffer())

    return str(destination)


def editor_get_video_info(video_path):
    ffprobe = editor_ffprobe_path()

    if not ffprobe:
        return None

    command = [
        ffprobe,
        "-v", "error",
        "-show_entries",
        "format=duration,size:stream=codec_type,width,height,codec_name",
        "-of", "json",
        str(video_path)
    ]

    success, output = editor_run_command(
        command,
        timeout=60
    )

    if not success:
        return None

    try:
        data = json.loads(output)
        streams = data.get("streams", [])
        video_stream = next(
            (
                item for item in streams
                if item.get("codec_type") == "video"
            ),
            {}
        )

        audio_stream = next(
            (
                item for item in streams
                if item.get("codec_type") == "audio"
            ),
            {}
        )

        return {
            "duration": float(
                data.get("format", {}).get("duration", 0)
            ),
            "size": int(
                data.get("format", {}).get("size", 0)
            ),
            "width": video_stream.get("width"),
            "height": video_stream.get("height"),
            "video_codec": video_stream.get("codec_name"),
            "audio_codec": audio_stream.get("codec_name"),
            "has_audio": bool(audio_stream),
        }

    except Exception:
        return None


def editor_format_duration(seconds):
    try:
        seconds = max(0, int(seconds))
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        remaining = seconds % 60

        return f"{hours:02}:{minutes:02}:{remaining:02}"

    except Exception:
        return "00:00:00"


# ================================================================
# 7.4 VIDEO PREVIEW
# ================================================================

def editor_render_preview(video_path):
    if not video_path or not os.path.exists(video_path):
        return

    try:
        st.video(video_path)
    except Exception as e:
        st.warning(f"Preview unavailable: {e}")


def editor_render_video_details(video_path):
    info = editor_get_video_info(video_path)

    if not info:
        st.caption("Video information unavailable.")
        return

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Duration",
        editor_format_duration(info["duration"])
    )

    col2.metric(
        "Resolution",
        f"{info['width']} × {info['height']}"
        if info["width"] and info["height"]
        else "Unknown"
    )

    col3.metric(
        "File Size",
        f"{info['size'] / (1024 * 1024):.2f} MB"
    )


# ================================================================
# 7.5 VIDEO TRIMMING
# ================================================================

def editor_trim_video(
    input_path,
    start_seconds,
    end_seconds,
    output_path
):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    if start_seconds < 0 or end_seconds <= start_seconds:
        return False, "Invalid trim duration."

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-ss", str(start_seconds),
        "-i", input_path,
        "-t", str(end_seconds - start_seconds),
        "-map", "0:v:0",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]

    return editor_run_command(command)


# ================================================================
# 7.6 VIDEO SPEED CONTROL
# ================================================================

def editor_change_speed(
    input_path,
    speed,
    output_path
):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    speed = float(speed)

    if speed < 0.5 or speed > 2.0:
        return False, "Speed must be between 0.5x and 2x."

    video_factor = 1 / speed

    filters = [
        f"setpts={video_factor}*PTS"
    ]

    audio_filter = (
        f"atempo={speed}"
    )

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-i", input_path,
        "-vf", ",".join(filters),
        "-af", audio_filter,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]

    return editor_run_command(command)


# ================================================================
# 7.7 VIDEO FILTERS AND COLOR ADJUSTMENTS
# ================================================================

def editor_build_color_filter(
    preset,
    brightness=0.0,
    contrast=1.0,
    saturation=1.0
):
    base = VIDEO_FILTER_PRESETS.get(
        preset,
        VIDEO_FILTER_PRESETS["Original"]
    )

    custom = (
        f"eq=brightness={brightness}:"
        f"contrast={contrast}:"
        f"saturation={saturation}"
    )

    if base == "null":
        return custom

    return f"{base},{custom}"


def editor_apply_filter(
    input_path,
    preset,
    output_path,
    brightness=0.0,
    contrast=1.0,
    saturation=1.0
):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    video_filter = editor_build_color_filter(
        preset,
        brightness,
        contrast,
        saturation
    )

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-i", input_path,
        "-vf", video_filter,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-c:a", "copy",
        "-movflags", "+faststart",
        output_path
    ]

    return editor_run_command(command)


# ================================================================
# 7.8 VIDEO RESIZING AND ASPECT RATIO
# ================================================================

def editor_resize_video(
    input_path,
    resolution,
    output_path
):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    target = VIDEO_RESOLUTIONS.get(resolution)

    if not target:
        return False, "Choose a valid resolution."

    width, height = target.split(":")

    video_filter = (
        f"scale={width}:{height}:"
        "force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    )

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-i", input_path,
        "-vf", video_filter,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]

    return editor_run_command(command)


# ================================================================
# 7.9 TEXT OVERLAY IMAGE GENERATOR
# ================================================================

def editor_create_text_image(
    text_value,
    output_path,
    width=1080,
    height=250,
    font_size=64,
    text_color="white",
    background_color=(0, 0, 0, 0)
):
    try:
        from PIL import Image, ImageDraw, ImageFont

        canvas = Image.new(
            "RGBA",
            (width, height),
            background_color
        )

        draw = ImageDraw.Draw(canvas)

        try:
            font = ImageFont.truetype(
                "arial.ttf",
                font_size
            )
        except Exception:
            font = ImageFont.load_default()

        max_width = width - 80
        words = str(text_value).split()
        lines = []
        current_line = ""

        for word in words:
            candidate = (
                f"{current_line} {word}".strip()
            )

            box = draw.textbbox(
                (0, 0),
                candidate,
                font=font
            )

            if box[2] <= max_width:
                current_line = candidate
            else:
                if current_line:
                    lines.append(current_line)
                current_line = word

        if current_line:
            lines.append(current_line)

        line_heights = []

        for line in lines:
            box = draw.textbbox(
                (0, 0),
                line,
                font=font
            )
            line_heights.append(box[3] - box[1])

        total_height = sum(line_heights) + (
            max(0, len(lines) - 1) * 15
        )

        y = max(10, (height - total_height) // 2)

        for index, line in enumerate(lines):
            box = draw.textbbox(
                (0, 0),
                line,
                font=font
            )

            text_width = box[2] - box[0]
            x = (width - text_width) // 2

            draw.text(
                (x, y),
                line,
                font=font,
                fill=text_color,
                stroke_width=2,
                stroke_fill="black"
            )

            y += line_heights[index] + 15

        canvas.save(output_path, "PNG")
        return True

    except Exception as e:
        logger.warning("Text overlay generation failed: %s", e)
        return False


def editor_add_text_overlay(
    input_path,
    text_value,
    output_path,
    position="Bottom"
):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    if not text_value.strip():
        return False, "Text cannot be empty."

    overlay_path = str(
        EDITOR_TEMP_DIR / f"{uuid.uuid4().hex}_overlay.png"
    )

    if not editor_create_text_image(
        text_value,
        overlay_path
    ):
        return False, "Could not create text overlay."

    positions = {
        "Top": "(W-w)/2:40",
        "Center": "(W-w)/2:(H-h)/2",
        "Bottom": "(W-w)/2:H-h-40",
    }

    position_expression = positions.get(
        position,
        positions["Bottom"]
    )

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-i", input_path,
        "-i", overlay_path,
        "-filter_complex",
        f"[0:v][1:v]overlay={position_expression}",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-c:a", "aac",
        "-shortest",
        "-movflags", "+faststart",
        output_path
    ]

    success, message = editor_run_command(command)

    try:
        os.remove(overlay_path)
    except OSError:
        pass

    return success, message


# ================================================================
# 7.10 BACKGROUND MUSIC
# ================================================================

def editor_add_background_music(
    video_path,
    audio_path,
    output_path,
    music_volume=0.25
):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    music_volume = max(
        0.0,
        min(float(music_volume), 1.0)
    )

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-i", video_path,
        "-stream_loop", "-1",
        "-i", audio_path,
        "-filter_complex",
        (
            f"[1:a]volume={music_volume}[music];"
            "[0:a]volume=1[original];"
            "[original][music]amix="
            "inputs=2:duration=first:dropout_transition=2[audio]"
        ),
        "-map", "0:v:0",
        "-map", "[audio]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-shortest",
        "-movflags", "+faststart",
        output_path
    ]

    return editor_run_command(command)


# ================================================================
# 7.11 MUTE VIDEO
# ================================================================

def editor_mute_video(input_path, output_path):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-i", input_path,
        "-an",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-movflags", "+faststart",
        output_path
    ]

    return editor_run_command(command)


# ================================================================
# 7.12 AUDIO EXTRACTION
# ================================================================

def editor_extract_audio(input_path, output_path):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    command = [
        editor_ffmpeg_path(),
        "-y",
        "-i", input_path,
        "-vn",
        "-c:a", "libmp3lame",
        "-q:a", "2",
        output_path
    ]

    return editor_run_command(command)


# ================================================================
# 7.13 VIDEO MERGER
# ================================================================

def editor_merge_videos(video_paths, output_path):
    if not editor_check_environment():
        return False, "FFmpeg unavailable"

    if len(video_paths) < 2:
        return False, "At least two videos are required."

    # Re-encode each clip into a consistent format.
    normalized_files = []

    for index, source in enumerate(video_paths):
        normalized = str(
            EDITOR_TEMP_DIR /
            f"{uuid.uuid4().hex}_normalized_{index}.mp4"
        )

        command = [
            editor_ffmpeg_path(),
            "-y",
            "-i", source,
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2",
            "-r", "30",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "22",
            "-c:a", "aac",
            "-ar", "44100",
            "-ac", "2",
            "-movflags", "+faststart",
            normalized
        ]

        success, error = editor_run_command(command)

        if not success:
            return False, error

        normalized_files.append(normalized)

    concat_file = EDITOR_TEMP_DIR / (
        f"{uuid.uuid4().hex}_concat.txt"
    )

    try:
        with open(concat_file, "w", encoding="utf-8") as file:
            for path in normalized_files:
                escaped = path.replace("\\", "/").replace("'", "'\\''")
                file.write(f"file '{escaped}'\n")

        command = [
            editor_ffmpeg_path(),
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy",
            "-movflags", "+faststart",
            output_path
        ]

        return editor_run_command(command)

    finally:
        try:
            concat_file.unlink(missing_ok=True)
        except Exception:
            pass

        for path in normalized_files:
            try:
                os.remove(path)
            except OSError:
                pass


# ================================================================
# 7.14 EXPORT AND DOWNLOAD
# ================================================================

def editor_render_export(output_path):
    if not output_path or not os.path.exists(output_path):
        st.warning("Exported video अभी उपलब्ध नहीं है।")
        return

    st.success("Video export successful!")

    editor_render_preview(output_path)

    try:
        with open(output_path, "rb") as file:
            video_bytes = file.read()

        st.download_button(
            "⬇️ Download Edited Video",
            data=video_bytes,
            file_name="NEXTGEN_AI_EDITED_VIDEO.mp4",
            mime="video/mp4",
            use_container_width=True
        )

        if is_authenticated():
            try:
                save_creation_record(
                    title="Edited Video",
                    creation_type="video",
                    file_path=output_path,
                    metadata={
                        "source": "NEXTGEN AI Editing Studio"
                    }
                )
            except Exception as e:
                logger.warning(
                    "Video creation record not saved: %s",
                    e
                )

    except Exception as e:
        st.error(f"Export download error: {e}")


# ================================================================
# 7.15 EDITOR PROJECT STATE
# ================================================================

def editor_initialize_state():
    defaults = {
        "editor_source_path": None,
        "editor_output_path": None,
        "editor_last_error": None,
        "editor_project_name": "My Video Project",
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def editor_new_output_path():
    return str(
        EDITOR_TEMP_DIR /
        f"{uuid.uuid4().hex}_edited.mp4"
    )


# ================================================================
# 7.16 VIDEO UPLOAD PANEL
# ================================================================

def render_editor_upload():
    st.subheader("📁 Import Media")

    uploaded = st.file_uploader(
        "Upload your video",
        type=VIDEO_FORMATS,
        key="editor_video_upload"
    )

    if uploaded is not None:
        try:
            if (
                st.session_state.get("editor_uploaded_name")
                != uploaded.name
            ):
                saved_path = editor_save_uploaded_file(uploaded)

                st.session_state.editor_source_path = saved_path
                st.session_state.editor_output_path = None
                st.session_state.editor_uploaded_name = uploaded.name

                st.success("Video imported successfully!")

        except Exception as e:
            st.error(f"Upload error: {e}")

    source = st.session_state.editor_source_path

    if source and os.path.exists(source):
        editor_render_video_details(source)
        editor_render_preview(source)

        st.text_input(
            "Project Name",
            key="editor_project_name"
        )


# ================================================================
# 7.17 TRIM EDITOR INTERFACE
# ================================================================

def render_editor_trim():
    st.subheader("✂️ Video Trimmer")

    source = st.session_state.editor_source_path

    if not source or not os.path.exists(source):
        st.info("पहले एक video upload करो।")
        return

    info = editor_get_video_info(source)

    if not info or info["duration"] <= 0:
        st.error("Video duration read नहीं हो पाई।")
        return

    duration = info["duration"]

    start = st.number_input(
        "Start Time (seconds)",
        min_value=0.0,
        max_value=float(duration),
        value=0.0,
        step=0.5
    )

    end = st.number_input(
        "End Time (seconds)",
        min_value=0.1,
        max_value=float(duration),
        value=float(duration),
        step=0.5
    )

    st.caption(
        f"Original Duration: {editor_format_duration(duration)}"
    )

    if st.button(
        "✂️ Trim Video",
        type="primary",
        use_container_width=True
    ):
        if start >= end:
            st.error("End time, start time से आगे होना चाहिए।")
            return

        output = editor_new_output_path()

        with st.spinner("Video trimming हो रही है..."):
            success, error = editor_trim_video(
                source,
                start,
                end,
                output
            )

        if success:
            st.session_state.editor_output_path = output
            st.success("Trimming complete!")
        else:
            st.error(error)


# ================================================================
# 7.18 SPEED EDITOR INTERFACE
# ================================================================

def render_editor_speed():
    st.subheader("⚡ Speed Control")

    source = st.session_state.editor_source_path

    if not source or not os.path.exists(source):
        st.info("पहले video upload करो।")
        return

    speed = st.select_slider(
        "Playback Speed",
        options=[0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0],
        value=1.0
    )

    st.write(f"Selected Speed: **{speed}x**")

    if st.button(
        "Apply Speed",
        use_container_width=True
    ):
        output = editor_new_output_path()

        with st.spinner("Speed processing..."):
            success, error = editor_change_speed(
                source,
                speed,
                output
            )

        if success:
            st.session_state.editor_output_path = output
            st.success("Speed effect applied!")
        else:
            st.error(error)


# ================================================================
# 7.19 FILTER EDITOR INTERFACE
# ================================================================

def render_editor_filters():
    st.subheader("🎨 Color & Filters")

    source = st.session_state.editor_source_path

    if not source or not os.path.exists(source):
        st.info("पहले video upload करो।")
        return

    preset = st.selectbox(
        "Choose Filter",
        list(VIDEO_FILTER_PRESETS.keys())
    )

    brightness = st.slider(
        "Brightness",
        -0.20,
        0.20,
        0.0,
        0.01
    )

    contrast = st.slider(
        "Contrast",
        0.5,
        2.0,
        1.0,
        0.05
    )

    saturation = st.slider(
        "Saturation",
        0.0,
        2.0,
        1.0,
        0.05
    )

    if st.button(
        "Apply Color Grade",
        use_container_width=True
    ):
        output = editor_new_output_path()

        with st.spinner("Color grading..."):
            success, error = editor_apply_filter(
                source,
                preset,
                output,
                brightness,
                contrast,
                saturation
            )

        if success:
            st.session_state.editor_output_path = output
            st.success("Color grading complete!")
        else:
            st.error(error)


# ================================================================
# 7.20 TEXT OVERLAY INTERFACE
# ================================================================

def render_editor_text():
    st.subheader("🔤 Text Overlay")

    source = st.session_state.editor_source_path

    if not source or not os.path.exists(source):
        st.info("पहले video upload करो।")
        return

    text_value = st.text_area(
        "Enter Text",
        placeholder="Your title or caption..."
    )

    position = st.selectbox(
        "Text Position",
        ["Top", "Center", "Bottom"]
    )

    if st.button(
        "Add Text to Video",
        use_container_width=True
    ):
        if not text_value.strip():
            st.warning("Text लिखना जरूरी है।")
            return

        output = editor_new_output_path()

        with st.spinner("Text overlay लगाया जा रहा है..."):
            success, error = editor_add_text_overlay(
                source,
                text_value,
                output,
                position
            )

        if success:
            st.session_state.editor_output_path = output
            st.success("Text overlay complete!")
        else:
            st.error(error)


# ================================================================
# 7.21 AUDIO EDITOR INTERFACE
# ================================================================

def render_editor_audio():
    st.subheader("🎵 Audio Studio")

    source = st.session_state.editor_source_path

    if not source or not os.path.exists(source):
        st.info("पहले video upload करो।")
        return

    audio = st.file_uploader(
        "Upload Background Music",
        type=AUDIO_FORMATS,
        key="editor_music_upload"
    )

    volume = st.slider(
        "Background Music Volume",
        0.0,
        1.0,
        0.25,
        0.05
    )

    col1, col2 = st.columns(2)

    with col1:
        if st.button(
            "🎧 Add Background Music",
            use_container_width=True
        ):
            if audio is None:
                st.warning("पहले audio upload करो।")
            else:
                try:
                    audio_path = editor_save_uploaded_file(audio)
                    output = editor_new_output_path()

                    with st.spinner("Music mix हो रहा है..."):
                        success, error = editor_add_background_music(
                            source,
                            audio_path,
                            output,
                            volume
                        )

                    if success:
                        st.session_state.editor_output_path = output
                        st.success("Background music added!")
                    else:
                        st.error(error)

                except Exception as e:
                    st.error(str(e))

    with col2:
        if st.button(
            "🔇 Mute Original Audio",
            use_container_width=True
        ):
            output = editor_new_output_path()

            with st.spinner("Original audio remove हो रहा है..."):
                success, error = editor_mute_video(
                    source,
                    output
                )

            if success:
                st.session_state.editor_output_path = output
                st.success("Audio muted!")
            else:
                st.error(error)


# ================================================================
# 7.22 RESOLUTION EXPORT
# ================================================================

def render_editor_resolution():
    st.subheader("📐 Resize & Aspect Ratio")

    source = st.session_state.editor_source_path

    if not source or not os.path.exists(source):
        st.info("पहले video upload करो।")
        return

    resolution = st.selectbox(
        "Choose Output Format",
        list(VIDEO_RESOLUTIONS.keys())
    )

    st.caption(
        "Vertical 9:16 reels और shorts के लिए है। "
        "Original option में resolution नहीं बदलेगा।"
    )

    if st.button(
        "Apply Resolution",
        use_container_width=True
    ):
        if resolution == "Original":
            st.info("Original resolution already selected.")
            return

        output = editor_new_output_path()

        with st.spinner("Video resizing..."):
            success, error = editor_resize_video(
                source,
                resolution,
                output
            )

        if success:
            st.session_state.editor_output_path = output
            st.success("Resolution updated!")
        else:
            st.error(error)


# ================================================================
# 7.23 VIDEO MERGER INTERFACE
# ================================================================

def render_editor_merge():
    st.subheader("🎞️ Merge Multiple Videos")

    uploads = st.file_uploader(
        "Select two or more videos",
        type=VIDEO_FORMATS,
        accept_multiple_files=True,
        key="editor_merge_uploads"
    )

    if st.button(
        "Merge Videos",
        use_container_width=True
    ):
        if not uploads or len(uploads) < 2:
            st.warning("कम से कम दो videos upload करो।")
            return

        saved_paths = []

        try:
            for upload in uploads:
                saved_paths.append(
                    editor_save_uploaded_file(upload)
                )

            output = editor_new_output_path()

            with st.spinner("Videos merge हो रहे हैं..."):
                success, error = editor_merge_videos(
                    saved_paths,
                    output
                )

            if success:
                st.session_state.editor_output_path = output
                st.success("Videos merged successfully!")
            else:
                st.error(error)

        except Exception as e:
            st.error(f"Merge failed: {e}")


# ================================================================
# 7.24 AUDIO EXTRACTION INTERFACE
# ================================================================

def render_editor_audio_extract():
    st.subheader("🎼 Extract Audio from Video")

    source = st.session_state.editor_source_path

    if not source or not os.path.exists(source):
        st.info("पहले video upload करो।")
        return

    if st.button(
        "Extract MP3 Audio",
        use_container_width=True
    ):
        output = str(
            EDITOR_TEMP_DIR /
            f"{uuid.uuid4().hex}_audio.mp3"
        )

        with st.spinner("Audio extract हो रहा है..."):
            success, error = editor_extract_audio(
                source,
                output
            )

        if success:
            with open(output, "rb") as file:
                st.download_button(
                    "⬇️ Download MP3",
                    data=file.read(),
                    file_name="NEXTGEN_AUDIO.mp3",
                    mime="audio/mpeg"
                )
        else:
            st.error(error)


# ================================================================
# 7.25 FINAL EXPORT PANEL
# ================================================================

def render_editor_export():
    st.subheader("📤 Export Your Video")

    output = st.session_state.editor_output_path

    if output and os.path.exists(output):
        editor_render_export(output)
    else:
        st.info(
            "पहले कोई editing operation complete करो। "
            "उसके बाद final video यहाँ दिखाई देगा।"
        )

    source = st.session_state.editor_source_path

    if source and os.path.exists(source):
        if st.button(
            "Reset to Original Video",
            use_container_width=True
        ):
            st.session_state.editor_output_path = None
            st.success("Original video selected.")
            st.rerun()


# ================================================================
# 7.26 EDITING STUDIO DASHBOARD
# ================================================================

def render_editing_studio_dashboard():
    st.markdown("## 🎬 NEXTGEN AI EDITING STUDIO MAX")

    st.caption(
        "Create, edit, enhance and export your videos."
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("**✂️ Editing**")
        st.caption("Trim, speed and merge")

    with col2:
        st.markdown("**🎨 Visual Studio**")
        st.caption("Filters, color and text")

    with col3:
        st.markdown("**🎵 Audio Studio**")
        st.caption("Music and audio extraction")

    st.divider()

    render_editor_upload()


# ================================================================
# 7.27 EDITING STUDIO MAIN MODULE
# ================================================================

def render_editing_studio():
    editor_initialize_state()

    st.markdown("# 🎬 NEXTGEN AI EDITING STUDIO MAX")

    st.caption(
        "A practical video editing workspace powered by FFmpeg."
    )

    if not editor_ffmpeg_path():
        st.error(
            "FFmpeg install नहीं है। Editing शुरू करने से पहले "
            "FFmpeg install करो और PATH configure करो।"
        )
        st.code("winget install Gyan.FFmpeg")
        st.info(
            "Installation के बाद PowerShell और Streamlit restart करो।"
        )
        return

    tabs = st.tabs([
        "🏠 Studio",
        "✂️ Trim",
        "⚡ Speed",
        "🎨 Filters",
        "🔤 Text",
        "🎵 Audio",
        "📐 Resize",
        "🎞️ Merge",
        "🎼 Extract",
        "📤 Export"
    ])

    with tabs[0]:
        render_editing_studio_dashboard()

    with tabs[1]:
        render_editor_trim()

    with tabs[2]:
        render_editor_speed()

    with tabs[3]:
        render_editor_filters()

    with tabs[4]:
        render_editor_text()

    with tabs[5]:
        render_editor_audio()

    with tabs[6]:
        render_editor_resolution()

    with tabs[7]:
        render_editor_merge()

    with tabs[8]:
        render_editor_audio_extract()

    with tabs[9]:
        render_editor_export()


# ================================================================
# END OF SECTION 7 / 8
# ================================================================

# =================================================================
# SECTION 8 / 8
# NEXTGEN AI ULTIMATE CONTROL CENTER
# AUTH + DASHBOARD + VOICE + PDF + WEBSITE BUILDER + APP BUILDER
# SETTINGS + FEEDBACK + SIDEBAR + MAIN APPLICATION
# =================================================================

import inspect
import html
import json
import os
import re
import uuid
from datetime import datetime


# =================================================================
# 8.1 APPLICATION CONFIGURATION
# =================================================================

APP_NAME = "NEXTGEN AI"
APP_VERSION = "V15 ULTIMATE"
APP_TAGLINE = "One Platform. Unlimited Possibilities."

APP_PAGES = [
    "Dashboard",
    "AI Chat",
    "Image Studio",
    "Learning Hub",
    "TradeZone",
    "Editing Studio",
    "PDF Assistant",
    "Voice Studio",
    "Website Builder",
    "App Builder",
    "My Creations",
    "Settings",
    "About"
]

APP_PAGE_ICONS = {
    "Dashboard": "🏠",
    "AI Chat": "💬",
    "Image Studio": "🎨",
    "Learning Hub": "🎓",
    "TradeZone": "📈",
    "Editing Studio": "🎬",
    "PDF Assistant": "📄",
    "Voice Studio": "🎙️",
    "Website Builder": "🌐",
    "App Builder": "📱",
    "My Creations": "🗂️",
    "Settings": "⚙️",
    "About": "✨"
}


def app_initialize_state():
    defaults = {
        "app_page": "Dashboard",
        "guest_mode": False,
        "app_started": False,
        "app_theme": "Dark",
        "app_language": "English",
        "app_last_response": "",
        "app_feedback_status": "",
        "website_builder_result": "",
        "app_builder_result": "",
        "voice_text": "",
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


# =================================================================
# 8.2 AUTHENTICATION HELPERS
# =================================================================

def app_call_auth_function(function, values):
    """
    Adapt to the parameter names of existing authentication helpers.
    """
    signature = inspect.signature(function)
    kwargs = {}

    aliases = {
        "username": ["username", "name", "user_name"],
        "email": ["email", "user_email"],
        "password": ["password", "passwd", "user_password"],
    }

    for parameter in signature.parameters.values():
        if parameter.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD
        ):
            continue

        for key, possible_names in aliases.items():
            if parameter.name in possible_names and key in values:
                kwargs[parameter.name] = values[key]
                break

    return function(**kwargs)


def app_login_page():
    st.markdown("# NEXTGEN AI")
    st.caption(APP_TAGLINE)

    login_tab, signup_tab = st.tabs([
        "🔐 Login",
        "✨ Create Account"
    ])

    with login_tab:
        st.subheader("Welcome Back")

        with st.form("nextgen_login_form"):
            email = st.text_input("Email")
            password = st.text_input(
                "Password",
                type="password"
            )

            submitted = st.form_submit_button(
                "Login",
                type="primary",
                use_container_width=True
            )

        if submitted:
            if not email.strip() or not password:
                st.warning("Email और password दोनों भरें।")
            else:
                try:
                    result = app_call_auth_function(
                        authenticate_user,
                        {
                            "email": email.strip(),
                            "password": password
                        }
                    )

                    if result:
                        if isinstance(result, dict):
                            st.session_state["user"] = result

                        st.session_state["guest_mode"] = False
                        st.session_state["app_started"] = True
                        st.success("Login successful!")
                        st.rerun()
                    else:
                        st.error("Email या password गलत है।")

                except Exception as e:
                    st.error(f"Login error: {e}")

    with signup_tab:
        st.subheader("Create Your NEXTGEN AI Account")

        with st.form("nextgen_signup_form"):
            username = st.text_input("Your Name")
            email = st.text_input(
                "Email Address",
                key="signup_email"
            )
            password = st.text_input(
                "Create Password",
                type="password",
                key="signup_password"
            )
            confirm = st.text_input(
                "Confirm Password",
                type="password"
            )

            submitted = st.form_submit_button(
                "Create Account",
                type="primary",
                use_container_width=True
            )

        if submitted:
            if not username.strip() or not email.strip() or not password:
                st.warning("सभी जरूरी fields भरें।")
            elif password != confirm:
                st.error("Passwords match नहीं करते।")
            elif len(password) < 8:
                st.warning("कम से कम 8 characters का password रखें।")
            else:
                try:
                    result = app_call_auth_function(
                        create_account,
                        {
                            "username": username.strip(),
                            "email": email.strip(),
                            "password": password
                        }
                    )

                    if result:
                        st.success(
                            "Account created! अब login कर सकते हो।"
                        )
                    else:
                        st.error(
                            "Account create नहीं हुआ। "
                            "Email पहले से registered हो सकता है।"
                        )

                except Exception as e:
                    st.error(f"Signup error: {e}")

    st.divider()

    st.markdown("### Try NEXTGEN AI as Guest")

    if st.button(
        "Continue as Guest",
        use_container_width=True
    ):
        st.session_state["guest_mode"] = True
        st.session_state["app_started"] = True
        st.rerun()


# =================================================================
# 8.3 USER SESSION AND LOGOUT
# =================================================================

def app_logout():
    try:
        logout_user()
    except Exception as e:
        logger.warning("Logout helper error: %s", e)

    st.session_state["guest_mode"] = False
    st.session_state["app_started"] = False
    st.session_state["app_page"] = "Dashboard"

    st.rerun()


def app_user_label():
    if is_authenticated():
        user = st.session_state.get("user", {})

        if isinstance(user, dict):
            return (
                user.get("username")
                or user.get("name")
                or user.get("email")
                or "Account User"
            )

        return "Account User"

    if st.session_state.get("guest_mode"):
        return "Guest User"

    return "Not Logged In"


# =================================================================
# 8.4 DASHBOARD STATISTICS
# =================================================================

def app_get_dashboard_stats():
    stats = {
        "chats": 0,
        "creations": 0,
        "learning_topics": 0,
    }

    if not is_authenticated():
        return stats

    try:
        chats = get_user_chats()
        stats["chats"] = len(chats or [])
    except Exception:
        pass

    try:
        creations = get_user_creations()
        stats["creations"] = len(creations or [])
    except Exception:
        pass

    try:
        progress = get_learning_progress()
        stats["learning_topics"] = len(progress or [])
    except Exception:
        pass

    return stats


# =================================================================
# 8.5 MAIN DASHBOARD
# =================================================================

def render_main_dashboard():
    render_hero()

    st.markdown(
        f"### Welcome to {APP_NAME}!"
    )

    st.caption(
        "Your personal AI workspace for learning, "
        "creating, researching and building."
    )

    stats = app_get_dashboard_stats()

    col1, col2, col3 = st.columns(3)

    with col1:
        render_metric("AI Chats", stats["chats"])

    with col2:
        render_metric("My Creations", stats["creations"])

    with col3:
        render_metric("Learning Topics", stats["learning_topics"])

    st.divider()

    st.markdown("### ⚡ Explore NEXTGEN AI")

    dashboard_cards = [
        ("💬 AI Chat", "Ask questions and solve problems."),
        ("🎨 Image Studio", "Create AI-generated images."),
        ("🎓 Learning Hub", "Study with your AI tutor."),
        ("📈 TradeZone", "Explore market information."),
        ("🎬 Editing Studio", "Edit and export videos."),
        ("📄 PDF Assistant", "Understand your documents."),
        ("🎙️ Voice Studio", "Use browser voice features."),
        ("🌐 Website Builder", "Generate website code."),
        ("📱 App Builder", "Create application prototypes."),
    ]

    for start in range(0, len(dashboard_cards), 3):
        cols = st.columns(3)

        for index, item in enumerate(
            dashboard_cards[start:start + 3]
        ):
            title, description = item

            with cols[index]:
                with st.container(border=True):
                    st.markdown(f"### {title}")
                    st.caption(description)

                    page = title.split(" ", 1)[1]

                    if st.button(
                        "Open",
                        key=f"dashboard_open_{start}_{index}",
                        use_container_width=True
                    ):
                        st.session_state["app_page"] = page
                        st.rerun()

    st.divider()

    st.markdown("### 🧠 Quick AI Prompt")

    quick_prompt = st.text_area(
        "Ask NEXTGEN AI anything",
        placeholder="What would you like to do today?",
        key="dashboard_quick_prompt",
        height=100
    )

    if st.button(
        "Ask AI",
        type="primary",
        key="dashboard_quick_ask"
    ):
        if quick_prompt.strip():
            with st.spinner("NEXTGEN AI is thinking..."):
                result = smart_ai_response(
                    quick_prompt,
                    history=[],
                    auto_search=True
                )

            st.session_state["app_last_response"] = (
                response_as_text(result)
            )

    if st.session_state.get("app_last_response"):
        st.markdown("### AI Response")
        st.markdown(st.session_state["app_last_response"])


# =================================================================
# 8.6 PDF ASSISTANT
# =================================================================

def render_pdf_assistant_page():
    st.markdown("# 📄 PDF Assistant")

    st.caption(
        "Upload a document and ask NEXTGEN AI to explain it."
    )

    uploaded = st.file_uploader(
        "Upload PDF, DOCX, TXT, CSV or XLSX",
        type=["pdf", "docx", "txt", "csv", "xlsx"],
        key="ultimate_pdf_upload"
    )

    if uploaded:
        try:
            extracted_text = extract_uploaded_file(uploaded)

            if not extracted_text:
                st.warning("इस document से text नहीं मिला।")
                return

            st.success("Document text extracted!")

            st.text_area(
                "Extracted Content",
                value=extracted_text[:20000],
                height=220
            )

            question = st.text_area(
                "Ask a Question About This Document",
                placeholder=(
                    "Summarize this document, explain chapter 2..."
                )
            )

            if st.button(
                "Ask About Document",
                type="primary",
                use_container_width=True
            ):
                if not question.strip():
                    st.warning("अपना question लिखो।")
                    return

                prompt = f"""
Answer using the following document content.

DOCUMENT:
{extracted_text[:30000]}

USER QUESTION:
{question}

Rules:
- Prefer the supplied document as the source.
- Do not invent document facts.
- If the answer is not present, say so.
- Explain clearly with headings.
"""

                with st.spinner("Document analyze हो रहा है..."):
                    answer = learning_ai(prompt)

                st.markdown("### Document Answer")
                st.markdown(answer)

                st.download_button(
                    "Download Answer",
                    data=answer,
                    file_name="NEXTGEN_PDF_ANSWER.md",
                    mime="text/markdown"
                )

        except Exception as e:
            st.error(f"Document processing error: {e}")

    st.divider()

    st.markdown("### Advanced File Assistant")

    if st.button(
        "Open Advanced File Assistant",
        use_container_width=True
    ):
        render_file_assistant()


# =================================================================
# 8.7 VOICE STUDIO
# =================================================================

def render_voice_studio():
    st.markdown("# 🎙️ NEXTGEN AI Voice Studio")

    st.caption(
        "Generate spoken responses using your browser's "
        "available speech synthesis voices."
    )

    text_value = st.text_area(
        "Text to Speak",
        key="voice_text",
        height=180,
        placeholder="Enter text you want to hear..."
    )

    language = st.selectbox(
        "Voice Language",
        [
            "English",
            "Hindi",
            "English (India)"
        ]
    )

    voice_map = {
        "English": "en-US",
        "Hindi": "hi-IN",
        "English (India)": "en-IN"
    }

    rate = st.slider(
        "Speaking Speed",
        0.5,
        1.5,
        1.0,
        0.1
    )

    pitch = st.slider(
        "Voice Pitch",
        0.5,
        1.5,
        1.0,
        0.1
    )

    if st.button(
        "🔊 Speak Text",
        type="primary",
        use_container_width=True
    ):
        if not text_value.strip():
            st.warning("पहले text लिखो।")
        else:
            safe_text = json.dumps(text_value)
            lang = voice_map[language]

            voice_html = f"""
            <div style="
                background:#17152b;
                color:white;
                padding:18px;
                border-radius:14px;
                font-family:Arial;
                text-align:center;
            ">
                <h3>🔊 NEXTGEN AI Voice Player</h3>
                <button id="playVoice" style="
                    padding:12px 22px;
                    border:0;
                    border-radius:10px;
                    background:#7657ff;
                    color:white;
                    cursor:pointer;
                ">Play</button>
                <button id="stopVoice" style="
                    padding:12px 22px;
                    border:0;
                    border-radius:10px;
                    background:#444;
                    color:white;
                    cursor:pointer;
                ">Stop</button>
                <p id="voiceStatus">Ready</p>
            </div>

            <script>
            const speechText = {safe_text};
            const speechLanguage = {json.dumps(lang)};
            const speechRate = {rate};
            const speechPitch = {pitch};

            document.getElementById("playVoice")
                .addEventListener("click", function() {{
                    if (!window.speechSynthesis) {{
                        document.getElementById("voiceStatus").innerText =
                            "Speech synthesis is not supported.";
                        return;
                    }}

                    window.speechSynthesis.cancel();

                    const utterance = new SpeechSynthesisUtterance(
                        speechText
                    );

                    utterance.lang = speechLanguage;
                    utterance.rate = speechRate;
                    utterance.pitch = speechPitch;

                    utterance.onstart = () => {{
                        document.getElementById("voiceStatus").innerText =
                            "Speaking...";
                    }};

                    utterance.onend = () => {{
                        document.getElementById("voiceStatus").innerText =
                            "Finished";
                    }};

                    window.speechSynthesis.speak(utterance);
                }});

            document.getElementById("stopVoice")
                .addEventListener("click", function() {{
                    window.speechSynthesis.cancel();
                    document.getElementById("voiceStatus").innerText =
                        "Stopped";
                }});
            </script>
            """

            st.components.v1.html(
                voice_html,
                height=150
            )

    st.info(
        "Voice quality और उपलब्ध भाषाएँ आपके browser और operating "
        "system पर निर्भर करती हैं। यह browser TTS है, server-side "
        "natural voice generation नहीं।"
    )


# =================================================================
# 8.8 WEBSITE BUILDER
# =================================================================

def render_website_builder():
    st.markdown("# 🌐 NEXTGEN AI Website Builder")

    st.caption(
        "Describe your website and generate editable HTML/CSS code."
    )

    website_name = st.text_input(
        "Website Name",
        placeholder="My Portfolio Website"
    )

    website_type = st.selectbox(
        "Website Type",
        [
            "Personal Portfolio",
            "Business Website",
            "Landing Page",
            "Educational Website",
            "Blog Website",
            "Product Website",
            "Dashboard",
            "Other"
        ]
    )

    design_style = st.selectbox(
        "Design Style",
        [
            "Premium Dark",
            "Modern Minimal",
            "Glassmorphism",
            "Corporate",
            "Creative",
            "Colorful"
        ]
    )

    description = st.text_area(
        "Describe Your Website",
        height=130,
        placeholder=(
            "Describe sections, colors, layout, "
            "features and target audience..."
        )
    )

    if st.button(
        "🚀 Generate Website",
        type="primary",
        use_container_width=True
    ):
        if not description.strip():
            st.warning("Website description लिखो।")
            return

        prompt = f"""
Create a complete responsive single-file website.

Website Name: {website_name}
Type: {website_type}
Design: {design_style}

Requirements:
{description}

Return complete HTML code with embedded CSS and JavaScript.
Use semantic HTML and responsive design.
Use accessible labels and keyboard-friendly controls.
Do not include fake payment or login functionality.
Do not claim external services are connected.
Do not add unnecessary external dependencies.
Return code only, without Markdown fences.
"""

        with st.spinner("Website code बन रहा है..."):
            result = learning_ai(prompt)

        result = re.sub(
            r"^```(?:html)?",
            "",
            result.strip(),
            flags=re.IGNORECASE
        )
        result = re.sub(r"```$", "", result.strip())

        st.session_state["website_builder_result"] = result

    website_code = st.session_state.get(
        "website_builder_result",
        ""
    )

    if website_code:
        st.divider()
        st.markdown("### Generated Website Code")

        st.code(
            website_code,
            language="html"
        )

        st.download_button(
            "⬇️ Download index.html",
            data=website_code,
            file_name="index.html",
            mime="text/html",
            use_container_width=True
        )


# =================================================================
# 8.9 APP BUILDER
# =================================================================

def render_app_builder():
    st.markdown("# 📱 NEXTGEN AI App Builder")

    st.caption(
        "Generate starter code and project structure for your app."
    )

    project_name = st.text_input(
        "Project Name",
        placeholder="My New App"
    )

    platform = st.selectbox(
        "Target Platform",
        [
            "Streamlit Python App",
            "Web App (HTML/CSS/JS)",
            "React Web App",
            "Android App (Kotlin starter)",
            "Python Desktop App",
            "API Backend (FastAPI)"
        ]
    )

    complexity = st.selectbox(
        "Project Complexity",
        [
            "Beginner",
            "Intermediate",
            "Advanced"
        ]
    )

    features = st.text_area(
        "Describe App Features",
        height=150,
        placeholder=(
            "Example: login, dashboard, profile, "
            "search, database..."
        )
    )

    if st.button(
        "⚡ Build App Starter",
        type="primary",
        use_container_width=True
    ):
        if not features.strip():
            st.warning("App features बताओ।")
            return

        prompt = f"""
Act as a senior software engineer.

Project: {project_name}
Platform: {platform}
Complexity: {complexity}

Required features:
{features}

Create:
1. Architecture overview.
2. Folder structure.
3. Main source code.
4. Dependency list.
5. Setup instructions.
6. Run instructions.
7. Basic validation and error handling.

Important:
- Do not claim code was executed or tested.
- Do not hard-code API keys.
- Use environment variables for secrets.
- Avoid insecure authentication patterns.
- Explain any unfinished integrations.
- Keep the code compatible with the selected platform.
"""

        with st.spinner("App architecture और code तैयार हो रहा है..."):
            result = learning_ai(prompt)

        st.session_state["app_builder_result"] = result

    app_code = st.session_state.get(
        "app_builder_result",
        ""
    )

    if app_code:
        st.divider()
        st.markdown("### Generated App Blueprint")

        st.markdown(app_code)

        st.download_button(
            "⬇️ Download App Blueprint",
            data=app_code,
            file_name="NEXTGEN_APP_BLUEPRINT.md",
            mime="text/markdown",
            use_container_width=True
        )


# =================================================================
# 8.10 MY CREATIONS
# =================================================================

def render_my_creations_page():
    st.markdown("# 🗂️ My Creations")

    if not is_authenticated():
        st.info(
            "Saved creations देखने के लिए अपने account में login करो।"
        )
        return

    try:
        creations = get_user_creations()

        if not creations:
            render_empty_state(
                "No creations yet",
                "Start creating with NEXTGEN AI tools."
            )
            return

        for item in creations:
            if isinstance(item, dict):
                title = item.get("title", "Untitled")
                kind = item.get("creation_type", "Creation")
                created = item.get("created_at", "")

                with st.container(border=True):
                    st.markdown(f"**{title}**")
                    st.caption(f"{kind} | {created}")

                    path = item.get("file_path")

                    if path and os.path.isfile(path):
                        st.caption("Saved file is available locally.")

    except Exception as e:
        st.error(f"Could not load creations: {e}")


# =================================================================
# 8.11 SETTINGS PAGE
# =================================================================

def render_settings_page():
    st.markdown("# ⚙️ NEXTGEN AI Settings")

    st.markdown("### 👤 Account")

    st.write(f"Current User: **{app_user_label()}**")

    if is_authenticated():
        st.success("Account mode active.")
    else:
        st.info("Guest mode active. Guest history may not persist.")

    st.divider()

    st.markdown("### 🤖 AI Provider")

    providers = available_ai_providers()

    if providers:
        current_provider = st.session_state.get(
            "ai_provider",
            providers[0]
        )

        if current_provider not in providers:
            current_provider = providers[0]

        selected = st.selectbox(
            "Preferred AI Provider",
            providers,
            index=providers.index(current_provider)
        )

        st.session_state["ai_provider"] = selected

    else:
        st.warning(
            "No configured AI provider found. "
            "Check your API keys in Streamlit secrets."
        )

    st.divider()

    st.markdown("### 🎨 Appearance")

    theme = st.selectbox(
        "Interface Theme",
        ["Dark", "System"],
        index=0
    )

    st.session_state["app_theme"] = theme

    st.caption(
        "The current premium UI styling is retained. "
        "Theme switching may require additional CSS integration."
    )

    st.divider()

    st.markdown("### 🌐 Language Preference")

    language = st.selectbox(
        "Preferred Language",
        ["English", "Hindi", "Hinglish"]
    )

    st.session_state["app_language"] = language

    st.divider()

    st.markdown("### 🔧 AI System Diagnostics")

    if st.button("Run AI Health Check"):
        try:
            health = ai_engine_health()
            st.write(health)
        except Exception as e:
            st.error(f"Health check failed: {e}")

    if st.button(
        "Check Provider Configuration"
    ):
        try:
            st.write(
                get_provider_status()
            )
        except Exception as e:
            st.warning(str(e))


# =================================================================
# 8.12 FEEDBACK PAGE
# =================================================================

def render_feedback_page():
    st.markdown("# 💬 Feedback")

    st.caption(
        "Help improve NEXTGEN AI by sharing your feedback."
    )

    category = st.selectbox(
        "Feedback Category",
        [
            "Bug Report",
            "Feature Request",
            "UI Feedback",
            "AI Response Quality",
            "Other"
        ]
    )

    message = st.text_area(
        "Your Feedback",
        height=150
    )

    if st.button(
        "Submit Feedback",
        type="primary",
        use_container_width=True
    ):
        if not message.strip():
            st.warning("Feedback लिखो।")
            return

        try:
            with get_db() as conn:
                conn.execute(
                    """
                    INSERT INTO feedback
                    (user_id, category, message, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        str(current_user_id())
                        if is_authenticated()
                        else "guest",
                        category,
                        message.strip(),
                        now_iso()
                    )
                )
                conn.commit()

            st.success("Thank you! Feedback saved.")

        except Exception as e:
            logger.exception("Feedback save failed: %s", e)
            st.error(
                "Feedback save नहीं हुआ। "
                "अपने feedback table schema को check करो।"
            )


# =================================================================
# 8.13 ABOUT PAGE
# =================================================================

def render_about_page():
    st.markdown("# ✨ About NEXTGEN AI")

    st.markdown(
        f"""
        ## {APP_NAME} {APP_VERSION}

        **{APP_TAGLINE}**

        NEXTGEN AI is an all-in-one AI workspace designed to bring
        different productivity and creativity tools into one place.

        ### Main Modules

        - AI Chat and AI Provider Engine
        - Automatic Web Search
        - AI Image Studio
        - Universal Learning Hub
        - TradeZone Market Research
        - Video Editing Studio
        - PDF and Document Assistant
        - Voice Studio
        - Website Builder
        - App Builder
        - User Accounts and Chat History

        ### Important Information

        - Some features require API keys.
        - Some features require additional Python packages.
        - Market data may be delayed.
        - AI-generated code should be reviewed before use.
        - Generated content may contain errors.
        """
    )

    st.divider()

    st.write(f"Version: {APP_VERSION}")
    st.write("Platform: Streamlit")
    st.write("Database: SQLite")


# =================================================================
# 8.14 SIDEBAR NAVIGATION
# =================================================================

def render_app_sidebar():
    with st.sidebar:
        st.markdown("# 🚀 NEXTGEN AI")
        st.caption(APP_VERSION)

        st.divider()

        st.markdown("### 👤 Account")
        st.write(app_user_label())

        if is_authenticated():
            st.success("Logged in")
        else:
            st.info("Guest Session")

        st.divider()

        st.markdown("### Navigation")

        selected_page = st.radio(
            "Open Module",
            APP_PAGES,
            index=(
                APP_PAGES.index(st.session_state["app_page"])
                if st.session_state["app_page"] in APP_PAGES
                else 0
            ),
            format_func=lambda page: (
                f"{APP_PAGE_ICONS.get(page, '•')} {page}"
            ),
            label_visibility="collapsed",
            key="app_sidebar_navigation"
        )

        st.session_state["app_page"] = selected_page

        st.divider()

        if st.button(
            "➕ New Chat",
            use_container_width=True
        ):
            start_new_chat()
            st.session_state["app_page"] = "AI Chat"
            st.rerun()

        if st.button(
            "💬 Chat History",
            use_container_width=True
        ):
            st.session_state["app_page"] = "AI Chat"
            st.session_state["show_chat_history"] = True
            st.rerun()

        st.divider()

        if st.button(
            "💬 Feedback",
            use_container_width=True
        ):
            st.session_state["app_page"] = "About"
            st.session_state["show_feedback"] = True
            st.rerun()

        if st.button(
            "🚪 Logout / Exit",
            use_container_width=True
        ):
            app_logout()

        st.divider()

        st.caption(
            f"{APP_NAME} {APP_VERSION}"
        )


# =================================================================
# 8.15 MODULE ROUTER
# =================================================================

def render_selected_module():
    page = st.session_state.get(
        "app_page",
        "Dashboard"
    )

    if page == "Dashboard":
        render_main_dashboard()

    elif page == "AI Chat":
        render_chat_module()

    elif page == "Image Studio":
        render_image_module()

    elif page == "Learning Hub":
        render_learning_module()

    elif page == "TradeZone":
        render_tradezone()

    elif page == "Editing Studio":
        render_editing_studio()

    elif page == "PDF Assistant":
        render_pdf_assistant_page()

    elif page == "Voice Studio":
        render_voice_studio()

    elif page == "Website Builder":
        render_website_builder()

    elif page == "App Builder":
        render_app_builder()

    elif page == "My Creations":
        render_my_creations_page()

    elif page == "Settings":
        render_settings_page()

    elif page == "About":
        render_about_page()

    else:
        st.warning("Page not found.")
        st.session_state["app_page"] = "Dashboard"


# =================================================================
# 8.16 APPLICATION FOOTER
# =================================================================

def render_app_footer():
    st.divider()

    st.markdown(
        f"""
        <div style="
            text-align:center;
            padding:14px;
            color:#a7a5bd;
            font-size:12px;
        ">
            <b>{APP_NAME} {APP_VERSION}</b><br>
            {APP_TAGLINE}<br>
            Built with Streamlit and AI integrations.
        </div>
        """,
        unsafe_allow_html=True
    )


# =================================================================
# 8.17 MAIN APPLICATION ENTRY POINT
# =================================================================

def main():
    """
    Final NEXTGEN AI application entry point.
    This function should be called only once.
    """

    try:
        initialize_database()
    except Exception as e:
        st.error(f"Database initialization failed: {e}")
        logger.exception("Database initialization failed")
        return

    app_initialize_state()
    initialize_learning_state()
    editor_initialize_state()

    # Authentication screen
    if not is_authenticated() and not st.session_state.get(
        "guest_mode",
        False
    ):
        app_login_page()
        return

    # Main application shell
    render_app_sidebar()

    # Main content
    try:
        render_selected_module()

    except Exception as e:
        logger.exception("Application module error: %s", e)

        st.error(
            "इस module को खोलते समय error आया। "
            "नीचे error details दी गई हैं।"
        )

        with st.expander("Technical Error Details"):
            st.code(str(e))

    # Feedback shortcut
    if st.session_state.get("show_feedback"):
        st.divider()
        render_feedback_page()
        st.session_state["show_feedback"] = False

    render_app_footer()


# =================================================================
# 8.18 START APPLICATION
# =================================================================

if __name__ == "__main__":
    main()


# =================================================================
# END OF SECTION 8 / 8
# NEXTGEN AI ULTIMATE CONTROL CENTER
# =================================================================
