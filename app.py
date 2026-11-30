
import os
import io
import re
import json
import uuid
import base64
import sqlite3
import hashlib
import secrets
import subprocess
import tempfile
import shutil
from pathlib import Path
from datetime import datetime

import requests
import streamlit as st
from dotenv import load_dotenv
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

# ============================================================
# NEXTGEN AI — Complete Streamlit Application
# ============================================================

load_dotenv()

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "nextgen_data"
CREATION_DIR = DATA_DIR / "creations"

DATA_DIR.mkdir(exist_ok=True)
CREATION_DIR.mkdir(exist_ok=True)

DB_PATH = DATA_DIR / "nextgen.db"

st.set_page_config(
    page_title="NEXTGEN AI",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# -------------------- API CONFIGURATION --------------------

def secret(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name, os.getenv(name, default))
    except Exception:
        value = os.getenv(name, default)
    return str(value or default).strip()


GROQ_KEY = secret("GROQ_API_KEY")
GEMINI_KEY = secret("GEMINI_API_KEY")
OPENAI_KEY = secret("OPENAI_API_KEY")
TAVILY_KEY = secret("TAVILY_API_KEY")

CF_ACCOUNT = secret("CLOUDFLARE_ACCOUNT_ID")
CF_TOKEN = secret("CLOUDFLARE_API_TOKEN")

GROQ_MODEL = secret(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)

GEMINI_MODEL = secret(
    "GEMINI_MODEL",
    "gemini-2.5-flash"
)

OPENAI_MODEL = secret(
    "OPENAI_MODEL",
    "gpt-4.1-mini"
)

IMAGE_MODEL = secret(
    "CLOUDFLARE_IMAGE_MODEL",
    "@cf/black-forest-labs/flux-1-schnell"
)

SYSTEM_PROMPT = """
You are NEXTGEN AI, a helpful and intelligent AI assistant.

Answer accurately, clearly, and in the language used by the user.
Explain school topics simply and step by step when useful.
For coding requests, provide complete practical code when requested.
Never invent facts, sources, or actions.

NEXTGEN AI was created by Arav, a curious student developer
and AI enthusiast interested in technology, coding,
creative problem-solving and building useful AI projects.

Do not invent private details, awards, qualifications,
or biography about the creator.
"""

# -------------------- DATABASE --------------------

def db():
    con = sqlite3.connect(
        DB_PATH,
        check_same_thread=False
    )
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_db():

    with db() as con:

        con.execute("""
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS chats(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id)
                REFERENCES users(id)
                ON DELETE CASCADE
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(chat_id)
                REFERENCES chats(id)
                ON DELETE CASCADE
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS creations(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                file_path TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id)
                REFERENCES users(id)
                ON DELETE CASCADE
            )
        """)

        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_chats_user
            ON chats(user_id)
        """)

        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_chat
            ON messages(chat_id)
        """)

        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_creations_user
            ON creations(user_id)
        """)


init_db()

# ============================================================
# PART 2/10 — USER ACCOUNTS, CHAT HISTORY AND DATABASE HELPERS
# ============================================================

def hash_password(password: str, salt: str = None) -> str:
    """Securely hash a password using PBKDF2."""
    salt = salt or secrets.token_hex(16)

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        250000
    ).hex()

    return f"{salt}${digest}"


def check_password(password: str, saved_hash: str) -> bool:
    """Verify a password against its stored hash."""
    try:
        salt, old_digest = saved_hash.split("$", 1)
        new_digest = hash_password(password, salt).split("$", 1)[1]

        return secrets.compare_digest(new_digest, old_digest)

    except Exception:
        return False


def register_user(username: str, email: str, password: str):
    """Create a new registered account."""

    username = username.strip()
    email = email.strip().lower()

    if len(username) < 3:
        return False, "Username must contain at least 3 characters."

    if "@" not in email or "." not in email:
        return False, "Please enter a valid email address."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    con = db()

    try:
        con.execute(
            """
            INSERT INTO users(
                username,
                email,
                password_hash,
                created_at
            )
            VALUES(?,?,?,?)
            """,
            (
                username,
                email,
                hash_password(password),
                datetime.now().isoformat()
            )
        )

        con.commit()
        return True, "Your account has been created successfully."

    except sqlite3.IntegrityError:
        return False, "This username or email is already registered."

    except Exception as error:
        return False, f"Account creation failed: {error}"

    finally:
        con.close()


def authenticate_user(email: str, password: str):
    """Authenticate a registered user."""

    con = db()

    try:
        row = con.execute(
            """
            SELECT id, username, email, password_hash
            FROM users
            WHERE email=?
            """,
            (email.strip().lower(),)
        ).fetchone()

    finally:
        con.close()

    if not row:
        return None

    if not check_password(password, row[3]):
        return None

    return {
        "id": row[0],
        "username": row[1],
        "email": row[2],
        "is_guest": False
    }


def create_guest_user():
    """Create a temporary guest identity."""

    return {
        "id": -secrets.randbelow(900000000) - 1,
        "username": "Guest",
        "email": "",
        "is_guest": True
    }


# -------------------- CHAT MANAGEMENT --------------------

def create_chat(user_id: int, title: str = "New Chat"):
    """Create a persistent chat for a registered user."""

    con = db()

    try:
        cursor = con.cursor()

        cursor.execute(
            """
            INSERT INTO chats(
                user_id,
                title,
                created_at
            )
            VALUES(?,?,?)
            """,
            (
                int(user_id),
                title[:80],
                datetime.now().isoformat()
            )
        )

        chat_id = cursor.lastrowid
        con.commit()

        return chat_id

    finally:
        con.close()


def get_user_chats(user_id: int):
    """Return all chats belonging to a registered user."""

    if not user_id or int(user_id) < 0:
        return []

    con = db()

    try:
        return con.execute(
            """
            SELECT id, title, created_at
            FROM chats
            WHERE user_id=?
            ORDER BY id DESC
            """,
            (int(user_id),)
        ).fetchall()

    finally:
        con.close()


def get_chat_messages(chat_id: int, user_id: int):
    """Load messages only if the chat belongs to the user."""

    if not user_id or int(user_id) < 0:
        return []

    con = db()

    try:
        return con.execute(
            """
            SELECT m.role, m.content, m.created_at
            FROM messages AS m
            INNER JOIN chats AS c
                ON c.id = m.chat_id
            WHERE m.chat_id=?
              AND c.user_id=?
            ORDER BY m.id ASC
            """,
            (int(chat_id), int(user_id))
        ).fetchall()

    finally:
        con.close()


def save_chat_message(
    chat_id: int,
    user_id: int,
    role: str,
    content: str
):
    """Save one message to the user's chat history."""

    if not user_id or int(user_id) < 0:
        return False

    if role not in ("user", "assistant"):
        return False

    if not str(content).strip():
        return False

    con = db()

    try:
        cursor = con.execute(
            """
            INSERT INTO messages(
                chat_id,
                role,
                content,
                created_at
            )
            SELECT ?,?,?,?
            WHERE EXISTS(
                SELECT 1
                FROM chats
                WHERE id=?
                  AND user_id=?
            )
            """,
            (
                int(chat_id),
                role,
                str(content),
                datetime.now().isoformat(),
                int(chat_id),
                int(user_id)
            )
        )

        con.commit()
        return cursor.rowcount > 0

    finally:
        con.close()


def update_chat_title(chat_id: int, user_id: int, title: str):
    """Update a chat title without affecting another user's chats."""

    if not user_id or int(user_id) < 0:
        return False

    con = db()

    try:
        cursor = con.execute(
            """
            UPDATE chats
            SET title=?
            WHERE id=? AND user_id=?
            """,
            (
                str(title).strip()[:80] or "New Chat",
                int(chat_id),
                int(user_id)
            )
        )

        con.commit()
        return cursor.rowcount > 0

    finally:
        con.close()


def delete_chat(chat_id: int, user_id: int):
    """Delete a chat and its messages."""

    if not user_id or int(user_id) < 0:
        return False

    con = db()

    try:
        owns_chat = con.execute(
            """
            SELECT id FROM chats
            WHERE id=? AND user_id=?
            """,
            (int(chat_id), int(user_id))
        ).fetchone()

        if not owns_chat:
            return False

        con.execute(
            "DELETE FROM messages WHERE chat_id=?",
            (int(chat_id),)
        )

        con.execute(
            "DELETE FROM chats WHERE id=? AND user_id=?",
            (int(chat_id), int(user_id))
        )

        con.commit()
        return True

    finally:
        con.close()


# -------------------- SESSION INITIALIZATION --------------------

def initialize_session():
    """Prepare application session variables."""

    defaults = {
        "user": None,
        "page": "AI Chat",
        "active_chat_id": None,
        "guest_messages": {},
        "chat_input": "",
        "uploaded_files": [],
        "last_error": None,
        "provider_used": None,
        "image_ratio": "1:1",
        "editing_file": None
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


initialize_session()


def start_new_chat():
    """Start a new chat for the current account."""

    user = st.session_state.user

    if not user:
        return None

    if user.get("is_guest"):
        chat_id = -secrets.randbelow(900000000) - 1

        st.session_state.guest_messages[chat_id] = []

    else:
        chat_id = create_chat(user["id"])

    st.session_state.active_chat_id = chat_id

    return chat_id


def load_active_messages():
    """Load the currently selected conversation."""

    user = st.session_state.user
    chat_id = st.session_state.active_chat_id

    if not user or chat_id is None:
        return []

    if user.get("is_guest"):
        return st.session_state.guest_messages.get(chat_id, [])

    rows = get_chat_messages(chat_id, user["id"])

    return [
        {
            "role": role,
            "content": content,
            "created_at": created_at
        }
        for role, content, created_at in rows
    ]


def store_message(role: str, content: str):
    """Store a message in the active conversation."""

    user = st.session_state.user
    chat_id = st.session_state.active_chat_id

    if not user or chat_id is None:
        return False

    message = {
        "role": role,
        "content": str(content),
        "created_at": datetime.now().isoformat()
    }

    if user.get("is_guest"):
        st.session_state.guest_messages.setdefault(
            chat_id,
            []
        ).append(message)

        return True

    return save_chat_message(
        chat_id,
        user["id"],
        role,
        content
    )


def ensure_active_chat():
    """Create a chat automatically when none is selected."""

    if st.session_state.active_chat_id is None:
        start_new_chat()

    return st.session_state.active_chat_id


# End of Part 2/10

# ============================================================
# PART 3/10 — AI PROVIDERS AND AUTOMATIC WEB SEARCH
# ============================================================

def groq_request(messages):
    if not GROQ_KEY:
        raise RuntimeError("Groq API key is missing.")

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={
            "model": GROQ_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                *messages
            ],
            "temperature": 0.6,
            "max_completion_tokens": 4096
        },
        timeout=60
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def gemini_request(messages):
    if not GEMINI_KEY:
        raise RuntimeError("Gemini API key is missing.")

    contents = []
    for item in messages:
        contents.append({
            "role": "model" if item["role"] == "assistant" else "user",
            "parts": [{"text": item["content"]}]
        })

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + GEMINI_MODEL
        + ":generateContent?key="
        + GEMINI_KEY
    )

    response = requests.post(
        url,
        json={
            "system_instruction": {
                "parts": [{"text": SYSTEM_PROMPT}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": 0.6,
                "maxOutputTokens": 4096
            }
        },
        timeout=60
    )
    response.raise_for_status()

    candidates = response.json().get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini did not return an answer.")

    parts = candidates[0].get("content", {}).get("parts", [])
    answer = "\n".join(
        part.get("text", "")
        for part in parts
        if isinstance(part, dict)
    ).strip()

    if not answer:
        raise RuntimeError("Gemini returned an empty answer.")

    return answer


def openai_request(messages):
    if not OPENAI_KEY:
        raise RuntimeError("OpenAI API key is missing.")

    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENAI_KEY}"},
        json={
            "model": OPENAI_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                *messages
            ],
            "temperature": 0.6
        },
        timeout=60
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def ask_ai(messages):
    """Try configured providers in sequence."""

    providers = [
        ("Groq", groq_request),
        ("Gemini", gemini_request),
        ("OpenAI", openai_request)
    ]

    errors = []

    for name, provider in providers:
        try:
            answer = provider(messages)

            if answer and answer.strip():
                st.session_state.provider_used = name
                return answer.strip()

        except Exception as error:
            errors.append(f"{name}: {str(error)[:250]}")

    raise RuntimeError(
        "No AI provider could answer. Check your API keys and model names.\n"
        + "\n".join(errors)
    )


# -------------------- AUTOMATIC WEB SEARCH --------------------

def needs_web_search(text):
    """Detect questions that are likely to need fresh information."""

    query = str(text).lower()

    keywords = [
        "today", "latest", "current", "now", "news",
        "weather", "price today", "live score", "this week",
        "2026", "2027", "recent", "right now",
        "आज", "अभी", "ताजा", "लेटेस्ट", "न्यूज",
        "मौसम", "कीमत", "कितना है", "कौन जीता",
        "वर्तमान", "आज का", "इस सप्ताह"
    ]

    return any(word in query for word in keywords)


def web_search(query):
    if not TAVILY_KEY:
        return ""

    try:
        response = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": TAVILY_KEY,
                "query": query,
                "search_depth": "basic",
                "max_results": 5,
                "include_answer": True
            },
            timeout=25
        )
        response.raise_for_status()

        data = response.json()
        output = []

        if data.get("answer"):
            output.append("Search summary: " + data["answer"])

        for item in data.get("results", []):
            output.append(
                "Title: " + str(item.get("title", "")) +
                "\nURL: " + str(item.get("url", "")) +
                "\nInformation: " + str(item.get("content", ""))[:1200]
            )

        return "\n\n".join(output)

    except Exception:
        return ""


def prepare_ai_messages(messages):
    """Add search context only when useful and configured."""

    prepared = [
        {
            "role": item["role"],
            "content": item["content"]
        }
        for item in messages
    ]

    if not prepared:
        return prepared

    latest = prepared[-1]

    if latest["role"] == "user" and needs_web_search(latest["content"]):
        results = web_search(latest["content"])

        if results:
            prepared[-1] = {
                "role": "user",
                "content": (
                    latest["content"]
                    + "\n\nRelevant web search information:\n"
                    + results
                    + "\n\nUse this information carefully. "
                    "Mention uncertainty and do not invent facts."
                )
            }

    return prepared


# End of Part 3/10

# ============================================================
# PART 4/10 — DOCUMENT READING AND FILE PROCESSING
# ============================================================

def extract_file_text(uploaded_file):
    """Read supported text, PDF and DOCX documents."""

    filename = uploaded_file.name.lower()
    raw = uploaded_file.getvalue()

    if filename.endswith((".txt", ".md", ".csv", ".py", ".json")):
        return raw.decode("utf-8", errors="replace")[:30000]

    if filename.endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            pages = []

            for page in reader.pages[:40]:
                pages.append(page.extract_text() or "")

            return "\n\n".join(pages)[:30000]

        except ImportError:
            return "PDF reading requires pypdf. Install it using pip."
        except Exception as error:
            return f"Could not read this PDF: {error}"

    if filename.endswith(".docx"):
        try:
            from docx import Document

            document = Document(io.BytesIO(raw))
            return "\n".join(
                paragraph.text for paragraph in document.paragraphs
            )[:30000]

        except ImportError:
            return "DOCX reading requires python-docx. Install it using pip."
        except Exception as error:
            return f"Could not read this document: {error}"

    return (
        "This file type is not supported for text extraction. "
        "Try TXT, PDF, DOCX, CSV, JSON or Python files."
    )


def make_file_context(uploaded_files):
    """Extract uploaded document contents for the current question."""

    context_parts = []

    for uploaded_file in uploaded_files or []:
        text_content = extract_file_text(uploaded_file)

        context_parts.append(
            f"FILE: {uploaded_file.name}\n{text_content}"
        )

    if not context_parts:
        return ""

    return "\n\n".join(context_parts)


def safe_filename(name):
    cleaned = re.sub(
        r"[^a-zA-Z0-9._-]+",
        "_",
        str(name)
    )
    return cleaned.strip("._")[:80] or "nextgen_file"


def save_uploaded_creation(user, uploaded_file, kind="upload"):
    """Save an uploaded file to the user's creations."""

    if not user or user.get("is_guest"):
        return False

    extension = Path(uploaded_file.name).suffix.lower().lstrip(".")
    extension = extension or "bin"

    creation_id = save_creation(
        user["id"],
        kind,
        uploaded_file.name,
        uploaded_file.getvalue(),
        extension
    )

    return bool(creation_id)


def get_download_data(file_path):
    try:
        path = Path(file_path)

        if path.exists() and path.is_file():
            return path.read_bytes()

    except Exception:
        pass

    return None


def format_file_size(size):
    size = float(size)

    if size < 1024:
        return f"{size:.0f} B"

    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"

    return f"{size / (1024 * 1024):.1f} MB"


# End of Part 4/10

# ============================================================
# PART 5/10 — IMAGE GENERATION AND IMAGE EDITING
# ============================================================

def cloudflare_generate_image(prompt, width=1024, height=1024):
    """Generate an image through Cloudflare Workers AI."""

    if not CF_ACCOUNT or not CF_TOKEN:
        raise RuntimeError(
            "Add CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN "
            "to enable image generation."
        )

    endpoint = (
        "https://api.cloudflare.com/client/v4/accounts/"
        + CF_ACCOUNT
        + "/ai/run/"
        + IMAGE_MODEL
    )

    response = requests.post(
        endpoint,
        headers={"Authorization": f"Bearer {CF_TOKEN}"},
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
        return response.content

    data = response.json()
    result = data.get("result", {})

    image_data = (
        result.get("image")
        or result.get("b64_json")
        or data.get("image")
    )

    if image_data:
        return base64.b64decode(image_data)

    raise RuntimeError(
        "The image provider did not return an image. "
        + str(data)[:400]
    )


def image_dimensions(ratio):
    dimensions = {
        "1:1": (1024, 1024),
        "16:9": (1280, 720),
        "9:16": (720, 1280),
        "4:3": (1200, 900),
        "3:4": (900, 1200)
    }

    return dimensions.get(ratio, (1024, 1024))


def edit_photo(
    image_bytes,
    brightness=1.0,
    contrast=1.0,
    saturation=1.0,
    sharpness=1.0
):
    """Apply basic photo adjustments."""

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    image = ImageEnhance.Brightness(image).enhance(brightness)
    image = ImageEnhance.Contrast(image).enhance(contrast)
    image = ImageEnhance.Color(image).enhance(saturation)
    image = ImageEnhance.Sharpness(image).enhance(sharpness)

    output = io.BytesIO()
    image.save(output, format="JPEG", quality=95)

    return output.getvalue()


def crop_photo(image_bytes, ratio):
    """Center-crop an image to the selected aspect ratio."""

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    ratios = {
        "1:1": 1,
        "16:9": 16 / 9,
        "9:16": 9 / 16,
        "4:3": 4 / 3,
        "3:4": 3 / 4
    }

    target = ratios.get(ratio, 1)
    width, height = image.size
    current = width / height

    if current > target:
        new_width = int(height * target)
        left = (width - new_width) // 2
        image = image.crop((left, 0, left + new_width, height))
    else:
        new_height = int(width / target)
        top = (height - new_height) // 2
        image = image.crop((0, top, width, top + new_height))

    output = io.BytesIO()
    image.save(output, format="JPEG", quality=95)

    return output.getvalue()


def make_thumbnail(image_bytes, max_size=(700, 700)):
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    image.thumbnail(max_size)

    output = io.BytesIO()
    image.save(output, format="JPEG", quality=88)

    return output.getvalue()


def image_to_bytes(image):
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


# End of Part 5/10

# ============================================================
# PART 6/10 — LOGIN AND SIGNUP SCREEN
# ============================================================

def render_auth_screen():
    st.markdown(
        """
        <div class="ng-hero">
            <h1>✦ NEXTGEN AI</h1>
            <p>Your intelligent creative workspace.</p>
            <span class="ng-pill">AI Assistant</span>
            <span class="ng-pill">Creative Studio</span>
            <span class="ng-pill">Smart Tools</span>
        </div>
        """,
        unsafe_allow_html=True
    )

    left, center, right = st.columns([1, 1.2, 1])

    with center:
        mode = st.radio(
            "Choose account option",
            ["Login", "Create Account"],
            horizontal=True,
            key="auth_choice"
        )

        if mode == "Login":
            with st.form("login_form"):
                email = st.text_input("Email address")
                password = st.text_input(
                    "Password",
                    type="password"
                )

                submitted = st.form_submit_button(
                    "Login",
                    use_container_width=True
                )

            if submitted:
                user = authenticate_user(email, password)

                if user:
                    st.session_state.user = user
                    st.session_state.active_chat_id = None
                    st.session_state.page = "AI Chat"
                    st.rerun()
                else:
                    st.error("Incorrect email or password.")

        else:
            with st.form("signup_form"):
                username = st.text_input("Username")
                email = st.text_input("Email address")
                password = st.text_input(
                    "Create password",
                    type="password"
                )
                confirm = st.text_input(
                    "Confirm password",
                    type="password"
                )

                submitted = st.form_submit_button(
                    "Create Account",
                    use_container_width=True
                )

            if submitted:
                if password != confirm:
                    st.error("Passwords do not match.")
                else:
                    success, message = register_user(
                        username,
                        email,
                        password
                    )

                    if success:
                        st.success(message)
                        st.info("You can now log in.")
                    else:
                        st.error(message)

        st.divider()

        st.markdown("**Want to explore first?**")

        if st.button(
            "Continue as Guest",
            use_container_width=True
        ):
            st.session_state.user = create_guest_user()
            st.session_state.active_chat_id = None
            st.session_state.page = "AI Chat"
            st.rerun()

        st.caption(
            "Guest conversations are temporary and are not saved "
            "to a registered account."
        )


def logout_user():
    st.session_state.user = None
    st.session_state.active_chat_id = None
    st.session_state.guest_messages = {}
    st.session_state.page = "AI Chat"
    st.rerun()


# End of Part 6/10

# ============================================================
# PART 7/10 — SIDEBAR AND NAVIGATION
# ============================================================

def render_sidebar():
    user = st.session_state.user

    with st.sidebar:
        st.markdown(
            """
            <div style="padding:8px 4px 18px 4px;">
                <div style="font-size:25px;font-weight:900;">
                    ✦ NEXTGEN AI
                </div>
                <div class="ng-muted">
                    Your creative workspace
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

        if st.button(
            "＋ New Chat",
            use_container_width=True
        ):
            start_new_chat()
            st.session_state.page = "AI Chat"
            st.rerun()

        st.divider()

        pages = [
            "AI Chat",
            "Editing Studio",
            "My Creations",
            "Settings"
        ]

        for page_name in pages:
            if st.button(
                page_name,
                key="nav_" + page_name,
                use_container_width=True
            ):
                st.session_state.page = page_name
                st.rerun()

        st.divider()

        st.markdown("**Recent Chats**")

        if user.get("is_guest"):
            chats = []
            active_id = st.session_state.active_chat_id

            for chat_id, messages in st.session_state.guest_messages.items():
                title = "New Chat"

                if messages:
                    title = truncate_text(
                        messages[0]["content"],
                        26
                    )

                chats.append((chat_id, title, ""))

            if active_id and not any(
                item[0] == active_id for item in chats
            ):
                chats.insert(0, (active_id, "New Chat", ""))

        else:
            chats = get_user_chats(user["id"])

        for chat_id, title, created in chats[:12]:
            if st.button(
                "💬 " + truncate_text(title, 28),
                key=f"chat_{chat_id}",
                use_container_width=True
            ):
                st.session_state.active_chat_id = chat_id
                st.session_state.page = "AI Chat"
                st.rerun()

        st.divider()

        st.caption(
            "Signed in as " + str(user.get("username", "Guest"))
        )

        if user.get("is_guest"):
            st.caption("Guest mode")
        else:
            st.caption("Registered account")

        if st.button(
            "Log out",
            use_container_width=True
        ):
            logout_user()


def render_dashboard_header():
    st.markdown(
        """
        <div class="ng-hero">
            <h1>Welcome to NEXTGEN AI</h1>
            <p>
                Ask questions, explore ideas, create images
                and work on your creative projects.
            </p>
            <span class="ng-pill">Intelligent Assistant</span>
            <span class="ng-pill">Image Creator</span>
            <span class="ng-pill">Editing Studio</span>
        </div>
        """,
        unsafe_allow_html=True
    )


def render_dashboard_cards():
    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            """
            <div class="ng-card">
                <h3>✦ AI Chat</h3>
                <p>Ask questions, learn, brainstorm and write.</p>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col2:
        st.markdown(
            """
            <div class="ng-card">
                <h3>🎨 Image Creator</h3>
                <p>Turn creative ideas into generated images.</p>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col3:
        st.markdown(
            """
            <div class="ng-card">
                <h3>🎬 Editing Studio</h3>
                <p>Make basic photo edits and video trims.</p>
            </div>
            """,
            unsafe_allow_html=True
        )


# End of Part 7/10

# ============================================================
# PART 8/10 — MAIN AI CHAT INTERFACE
# ============================================================

def render_chat_page():
    user = st.session_state.user

    if st.session_state.active_chat_id is None:
        start_new_chat()

    st.markdown("## ✦ AI Chat")
    st.caption(
        "Ask anything, upload a document or describe an idea."
    )

    messages = load_active_messages()

    if not messages:
        render_dashboard_header()
        render_dashboard_cards()

        st.markdown("### What would you like to explore?")

        suggestions = [
            "Explain a difficult school topic",
            "Help me write Python code",
            "Give me creative project ideas"
        ]

        cols = st.columns(3)

        for index, suggestion in enumerate(suggestions):
            with cols[index]:
                if st.button(
                    suggestion,
                    key=f"suggestion_{index}",
                    use_container_width=True
                ):
                    st.session_state.pending_prompt = suggestion
                    st.rerun()

    for index, message in enumerate(messages):
        role = message["role"]

        with st.chat_message(role):
            st.markdown(message["content"])

            if role == "assistant":
                render_answer_controls(
                    message["content"],
                    f"{st.session_state.active_chat_id}_{index}"
                )

    uploaded_files = st.file_uploader(
        "Attach documents for the AI to read",
        type=["txt", "md", "pdf", "docx", "csv", "json", "py"],
        accept_multiple_files=True,
        key="chat_file_upload"
    )

    prompt = st.chat_input("Message NEXTGEN AI...")

    if not prompt and st.session_state.get("pending_prompt"):
        prompt = st.session_state.pending_prompt
        st.session_state.pending_prompt = None

    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)

        store_message("user", prompt)

        current_messages = load_active_messages()

        file_context = make_file_context(uploaded_files)

        if file_context:
            current_messages.append({
                "role": "user",
                "content": (
                    "Please consider these uploaded documents "
                    "when answering my question:\n\n"
                    + file_context
                )
            })

        prepared_messages = prepare_ai_messages(
            current_messages
        )

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    answer = ask_ai(prepared_messages)

                    st.markdown(answer)

                    st.caption(
                        "Provider: "
                        + str(st.session_state.provider_used or "AI")
                    )

                    render_answer_controls(
                        answer,
                        f"new_{uuid.uuid4().hex[:10]}"
                    )

                    store_message("assistant", answer)

                    if len(messages) == 0 and not user.get("is_guest"):
                        update_chat_title(
                            st.session_state.active_chat_id,
                            user["id"],
                            truncate_text(prompt, 55)
                        )

                except Exception as error:
                    st.error(str(error))


# End of Part 8/10

# ============================================================
# PART 9/10 — EDITING STUDIO AND MY CREATIONS
# ============================================================

def render_editing_studio():
    st.markdown("## 🎨 Editing Studio")
    st.caption(
        "Basic photo editing, image generation and video trimming."
    )

    tab1, tab2, tab3 = st.tabs([
        "Image Generator",
        "Photo Editor",
        "Video Trimmer"
    ])

    with tab1:
        st.markdown("### Generate an Image")

        prompt = st.text_area(
            "Describe the image you want",
            placeholder=(
                "Example: A cinematic futuristic city "
                "at sunset, highly detailed..."
            ),
            height=120
        )

        ratio = st.selectbox(
            "Aspect Ratio",
            ["1:1", "16:9", "9:16", "4:3", "3:4"],
            index=0
        )

        if st.button(
            "Generate Image",
            type="primary",
            use_container_width=True
        ):
            if not prompt.strip():
                st.warning("Please enter an image description.")
            else:
                width, height = image_dimensions(ratio)

                with st.spinner("Creating your image..."):
                    try:
                        image_bytes = cloudflare_generate_image(
                            prompt,
                            width,
                            height
                        )

                        st.image(
                            image_bytes,
                            caption="Generated with NEXTGEN AI",
                            use_container_width=True
                        )

                        st.download_button(
                            "Download Image",
                            data=image_bytes,
                            file_name="nextgen_image.png",
                            mime="image/png"
                        )

                        if not user_is_guest():
                            save_creation(
                                st.session_state.user["id"],
                                "image",
                                truncate_text(prompt, 80),
                                image_bytes,
                                "png"
                            )

                    except Exception as error:
                        st.error(str(error))

    with tab2:
        st.markdown("### Photo Editor")

        photo = st.file_uploader(
            "Upload a photo",
            type=["png", "jpg", "jpeg", "webp"],
            key="photo_editor_upload"
        )

        if photo:
            original = photo.getvalue()

            st.image(
                original,
                caption="Original photo",
                use_container_width=True
            )

            brightness = st.slider(
                "Brightness",
                0.2,
                2.0,
                1.0,
                0.05
            )

            contrast = st.slider(
                "Contrast",
                0.2,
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

            sharpness = st.slider(
                "Sharpness",
                0.0,
                3.0,
                1.0,
                0.05
            )

            crop_ratio = st.selectbox(
                "Crop Ratio",
                ["Original", "1:1", "16:9", "9:16", "4:3", "3:4"]
            )

            if st.button("Apply Photo Edits"):
                try:
                    edited = edit_photo(
                        original,
                        brightness,
                        contrast,
                        saturation,
                        sharpness
                    )

                    if crop_ratio != "Original":
                        edited = crop_photo(edited, crop_ratio)

                    st.session_state.edited_photo = edited

                except Exception as error:
                    st.error(str(error))

            if st.session_state.get("edited_photo"):
                edited = st.session_state.edited_photo

                st.image(
                    edited,
                    caption="Edited photo",
                    use_container_width=True
                )

                st.download_button(
                    "Download Edited Photo",
                    data=edited,
                    file_name="nextgen_edited.jpg",
                    mime="image/jpeg"
                )

                if st.button("Save to My Creations"):
                    if user_is_guest():
                        st.info(
                            "Log in to save creations permanently."
                        )
                    else:
                        save_creation(
                            st.session_state.user["id"],
                            "edited photo",
                            photo.name,
                            edited,
                            "jpg"
                        )
                        st.success("Saved to My Creations.")

    with tab3:
        st.markdown("### Basic Video Trimmer")

        st.caption(
            "This tool trims video files using FFmpeg. "
            "It is not a full professional video editor."
        )

        video = st.file_uploader(
            "Upload a video",
            type=["mp4", "mov", "mkv", "webm"],
            key="video_trim_upload"
        )

        if video:
            start_time = st.number_input(
                "Start time in seconds",
                min_value=0.0,
                value=0.0,
                step=1.0
            )

            duration = st.number_input(
                "Clip duration in seconds",
                min_value=1.0,
                value=10.0,
                step=1.0
            )

            if st.button("Trim Video"):
                temp_dir = Path(tempfile.mkdtemp())
                input_path = temp_dir / safe_filename(video.name)
                output_path = temp_dir / "nextgen_trimmed.mp4"

                input_path.write_bytes(video.getvalue())

                try:
                    result = subprocess.run(
                        [
                            "ffmpeg",
                            "-y",
                            "-ss", str(start_time),
                            "-i", str(input_path),
                            "-t", str(duration),
                            "-c:v", "libx264",
                            "-c:a", "aac",
                            str(output_path)
                        ],
                        capture_output=True,
                        text=True,
                        timeout=300
                    )

                    if result.returncode != 0:
                        raise RuntimeError(
                            result.stderr[-1200:]
                        )

                    trimmed = output_path.read_bytes()

                    st.video(trimmed)

                    st.download_button(
                        "Download Trimmed Video",
                        data=trimmed,
                        file_name="nextgen_trimmed.mp4",
                        mime="video/mp4"
                    )

                except FileNotFoundError:
                    st.error(
                        "FFmpeg was not found. Install FFmpeg "
                        "and add it to your Windows PATH."
                    )

                except Exception as error:
                    st.error(f"Video trimming failed: {error}")

                finally:
                    shutil.rmtree(temp_dir, ignore_errors=True)


def user_is_guest():
    user = st.session_state.get("user")
    return not user or user.get("is_guest", False)


def render_creations_page():
    st.markdown("## 🗂 My Creations")

    user = st.session_state.user

    if user_is_guest():
        st.info(
            "My Creations is available for registered accounts. "
            "Guest creations are not stored permanently."
        )
        return

    creations = get_user_creations(user["id"])

    if not creations:
        st.info(
            "You have not saved any creations yet. "
            "Use the Editing Studio to create something."
        )
        return

    for creation_id, kind, title, file_path, created in creations:
        with st.container(border=True):
            col1, col2 = st.columns([4, 1])

            with col1:
                st.markdown(f"**{title}**")
                st.caption(
                    f"{kind} · {created}"
                )

            with col2:
                if st.button(
                    "Delete",
                    key=f"delete_creation_{creation_id}"
                ):
                    delete_creation(
                        user["id"],
                        creation_id
                    )
                    st.rerun()

            data = get_download_data(file_path)

            if data:
                extension = Path(file_path).suffix.lower()

                if extension in [".png", ".jpg", ".jpeg", ".webp"]:
                    st.image(data, use_container_width=True)

                st.download_button(
                    "Download",
                    data=data,
                    file_name=Path(file_path).name,
                    key=f"download_creation_{creation_id}"
                )
            else:
                st.warning("The saved file could not be found.")


# End of Part 9/10

# ============================================================
# PART 10/10 — SETTINGS AND APPLICATION LAUNCH
# ============================================================

def render_settings_page():
    st.markdown("## ⚙️ Settings")

    user = st.session_state.user

    st.markdown("### Account")

    st.write("Username:", user.get("username", "Guest"))

    if user.get("is_guest"):
        st.info(
            "You are using a temporary guest session. "
            "Create an account to keep chat history."
        )
    else:
        st.success("You are using a registered account.")

    st.divider()

    st.markdown("### AI Provider Configuration")

    provider_status = [
        ("Groq", bool(GROQ_KEY)),
        ("Gemini", bool(GEMINI_KEY)),
        ("OpenAI", bool(OPENAI_KEY)),
        ("Cloudflare", bool(CF_ACCOUNT and CF_TOKEN)),
        ("Web Search", bool(TAVILY_KEY))
    ]

    for provider, configured in provider_status:
        if configured:
            st.success(provider + " — API key configured")
        else:
            st.warning(provider + " — API key not configured")

    st.caption(
        "Provider availability also depends on valid API keys, "
        "model access, network connectivity and provider limits."
    )

    st.divider()

    st.markdown("### Current Session")

    if st.button("Start a New Chat"):
        start_new_chat()
        st.session_state.page = "AI Chat"
        st.rerun()

    if st.button("Log Out"):
        logout_user()

    st.divider()

    st.markdown("### About NEXTGEN AI")

    st.write(
        "NEXTGEN AI was created by Arav, a student developer "
        "and AI enthusiast interested in technology, Python, "
        "software development, creative problem-solving and "
        "building useful AI projects."
    )


def main():
    user = st.session_state.get("user")

    if not user:
        render_auth_screen()
        return

    render_sidebar()

    page = st.session_state.get("page", "AI Chat")

    if page == "AI Chat":
        render_chat_page()

    elif page == "Editing Studio":
        render_editing_studio()

    elif page == "My Creations":
        render_creations_page()

    elif page == "Settings":
        render_settings_page()

    else:
        st.session_state.page = "AI Chat"
        render_chat_page()


if __name__ == "__main__":
    main()


# ============================================================
# END OF NEXTGEN AI
# ============================================================
