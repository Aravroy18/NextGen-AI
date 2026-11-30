
# ============================================================
# NEXTGEN AI
# Created by Arav
# A complete single-file Streamlit AI workspace
#
# Install:
# pip install streamlit requests pandas pypdf python-docx openpyxl
#
# Run:
# streamlit run app.py
#
# Add API keys in Streamlit Cloud -> App settings -> Secrets
# Never paste API key values into public code.
# ============================================================

import os
import io
import re
import json
import time
import base64
import hashlib
import hmac
import secrets
import sqlite3
from pathlib import Path
from datetime import datetime

import requests
import streamlit as st

try:
    import pandas as pd
except ImportError:
    pd = None

# ============================================================
# 1. BRAND CONFIGURATION
# ============================================================

APP_NAME = "NEXTGEN AI"
APP_VERSION = "1.0.0"
CREATOR = "Arav"
TAGLINE = "Think Beyond Limits."

DB_PATH = "nextgen_ai.db"
CREATION_DIR = Path("nextgen_creations")
CREATION_DIR.mkdir(exist_ok=True)

# ============================================================
# 2. SECRETS CONFIGURATION
# ============================================================

def get_secret(name, default=""):
    value = os.getenv(name)
    if value:
        return value

    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


GROQ_API_KEY = get_secret("GROQ_API_KEY")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
OPENAI_API_KEY = get_secret("OPENAI_API_KEY")

TAVILY_API_KEY = get_secret("TAVILY_API_KEY")

CLOUDFLARE_ACCOUNT_ID = get_secret("CLOUDFLARE_ACCOUNT_ID")
CLOUDFLARE_API_TOKEN = get_secret("CLOUDFLARE_API_TOKEN")

FINNHUB_API_KEY = get_secret("FINNHUB_API_KEY")

CUSTOM_API_KEY = get_secret("CUSTOM_API_KEY")
CUSTOM_API_BASE = get_secret("CUSTOM_API_BASE")
CUSTOM_MODEL = get_secret("CUSTOM_MODEL", "custom-model")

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

# ============================================================
# 3. DATABASE
# ============================================================

def database():
    connection = sqlite3.connect(
        DB_PATH,
        check_same_thread=False
    )
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with database() as conn:

        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS creations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            file_path TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)


def current_time():
    return datetime.now().astimezone().isoformat(
        timespec="seconds"
    )


def hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_bytes(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        260000
    )

    return hashed.hex(), salt.hex()


def check_password(password, stored_hash, salt):
    calculated, _ = hash_password(
        password,
        bytes.fromhex(salt)
    )

    return hmac.compare_digest(
        calculated,
        stored_hash
    )


def register_user(username, password):
    username = username.strip()

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,24}", username):
        return False, "Username 3 से 24 characters का होना चाहिए।"

    if len(password) < 8:
        return False, "Password कम-से-कम 8 characters का रखें।"

    hashed, salt = hash_password(password)

    try:
        with database() as conn:
            conn.execute(
                """
                INSERT INTO users
                (username,password_hash,salt,created_at)
                VALUES(?,?,?,?)
                """,
                (
                    username,
                    hashed,
                    salt,
                    current_time()
                )
            )

        return True, "Account successfully created."

    except sqlite3.IntegrityError:
        return False, "यह username पहले से मौजूद है।"


def authenticate_user(username, password):
    with database() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username=?",
            (username.strip(),)
        ).fetchone()

    if not user:
        return None

    if check_password(
        password,
        user["password_hash"],
        user["salt"]
    ):
        return {
            "id": user["id"],
            "username": user["username"],
            "guest": False
        }

    return None


def create_chat(user_id, title="New Chat"):
    with database() as conn:
        cursor = conn.execute(
            """
            INSERT INTO chats
            (user_id,title,created_at,updated_at)
            VALUES(?,?,?,?)
            """,
            (
                user_id,
                title,
                current_time(),
                current_time()
            )
        )

        return cursor.lastrowid


def save_message(chat_id, role, content):
    with database() as conn:
        conn.execute(
            """
            INSERT INTO messages
            (chat_id,role,content,created_at)
            VALUES(?,?,?,?)
            """,
            (
                chat_id,
                role,
                content,
                current_time()
            )
        )

        conn.execute(
            "UPDATE chats SET updated_at=? WHERE id=?",
            (current_time(), chat_id)
        )


def get_user_chats(user_id):
    with database() as conn:
        return conn.execute(
            """
            SELECT * FROM chats
            WHERE user_id=?
            ORDER BY updated_at DESC
            """,
            (user_id,)
        ).fetchall()


def get_chat_messages(chat_id):
    with database() as conn:
        return conn.execute(
            """
            SELECT role,content FROM messages
            WHERE chat_id=?
            ORDER BY id
            """,
            (chat_id,)
        ).fetchall()


def save_creation(user_id, kind, title, file_path):
    with database() as conn:
        conn.execute(
            """
            INSERT INTO creations
            (user_id,kind,title,file_path,created_at)
            VALUES(?,?,?,?,?)
            """,
            (
                user_id,
                kind,
                title[:100],
                str(file_path),
                current_time()
            )
        )


def get_creations(user_id):
    if user_id is None:
        return []

    with database() as conn:
        return conn.execute(
            """
            SELECT * FROM creations
            WHERE user_id=?
            ORDER BY id DESC
            """,
            (user_id,)
        ).fetchall()


# ============================================================
# 4. AI SYSTEM
# ============================================================

SYSTEM_PROMPT = f"""
You are {APP_NAME}, an intelligent and helpful AI assistant.

You were created by {CREATOR}.

Your goals:
- Give accurate and useful answers.
- Explain difficult topics step by step.
- Respond in the user's language.
- Be honest when information is uncertain.
- Do not invent facts, sources or capabilities.
- Help with education, coding, creativity and research.
- Keep answers clear and well structured.
"""


def groq_response(messages, temperature=0.6):

    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY missing")

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": GROQ_MODEL,
            "messages": messages,
            "temperature": temperature
        },
        timeout=90
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Groq error: {response.text[:400]}"
        )

    return response.json()["choices"][0]["message"]["content"]


def openai_response(messages, temperature=0.6):

    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY missing")

    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": OPENAI_MODEL,
            "messages": messages,
            "temperature": temperature
        },
        timeout=90
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"OpenAI error: {response.text[:400]}"
        )

    return response.json()["choices"][0]["message"]["content"]


def gemini_response(messages, temperature=0.6):

    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY missing")

    system_parts = []
    contents = []

    for message in messages:

        role = message["role"]
        content = message["content"]

        if role == "system":
            system_parts.append(content)
        else:
            contents.append({
                "role": (
                    "model"
                    if role == "assistant"
                    else "user"
                ),
                "parts": [{"text": content}]
            })

    url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        f"models/{GEMINI_MODEL}:generateContent"
        f"?key={GEMINI_API_KEY}"
    )

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 8192
        }
    }

    if system_parts:
        payload["systemInstruction"] = {
            "parts": [{"text": "\n".join(system_parts)}]
        }

    response = requests.post(
        url,
        json=payload,
        timeout=90
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Gemini error: {response.text[:400]}"
        )

    data = response.json()

    return (
        data["candidates"][0]
        ["content"]["parts"][0]["text"]
    )


def custom_response(messages, temperature=0.6):

    if not CUSTOM_API_KEY or not CUSTOM_API_BASE:
        raise RuntimeError(
            "Custom API key या endpoint configure नहीं है।"
        )

    base = CUSTOM_API_BASE.rstrip("/")

    url = (
        base
        if base.endswith("/chat/completions")
        else base + "/chat/completions"
    )

    response = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {CUSTOM_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": CUSTOM_MODEL,
            "messages": messages,
            "temperature": temperature
        },
        timeout=90
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Custom provider error: {response.text[:400]}"
        )

    return response.json()["choices"][0]["message"]["content"]


AI_PROVIDERS = {
    "Groq": groq_response,
    "Gemini": gemini_response,
    "OpenAI": openai_response,
    "Custom API": custom_response
}


def ask_ai(messages, provider_order, temperature=0.6):

    full_messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ] + messages[-24:]

    errors = []

    for provider in provider_order:

        function = AI_PROVIDERS.get(provider)

        if not function:
            continue

        try:
            answer = function(
                full_messages,
                temperature
            )

            return answer, provider

        except Exception as error:
            errors.append(
                f"{provider}: {str(error)[:250]}"
            )

    raise RuntimeError(
        "कोई configured AI provider सफल नहीं हुआ:\n"
        + "\n".join(errors)
    )


# ============================================================
# 5. AUTOMATIC WEB SEARCH
# ============================================================

def search_web(query):

    if not TAVILY_API_KEY:
        return []

    response = requests.post(
        "https://api.tavily.com/search",
        json={
            "api_key": TAVILY_API_KEY,
            "query": query,
            "search_depth": "basic",
            "max_results": 5,
            "include_answer": True
        },
        timeout=35
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Tavily error: {response.text[:300]}"
        )

    data = response.json()

    results = data.get("results", [])

    if data.get("answer"):
        results.insert(
            0,
            {
                "title": "Search summary",
                "content": data["answer"],
                "url": ""
            }
        )

    return results


def search_context(results):

    if not results:
        return ""

    output = [
        "Relevant web search information:"
    ]

    for number, item in enumerate(results, 1):

        output.append(
            f"""
Source {number}: {item.get('title', '')}
Information: {item.get('content', '')}
URL: {item.get('url', '')}
"""
        )

    return "\n".join(output)


def should_search(query):

    patterns = [
        r"\btoday\b",
        r"\blatest\b",
        r"\bcurrent\b",
        r"\bnow\b",
        r"\bnews\b",
        r"\bprice\b",
        r"\bweather\b",
        r"\b2026\b",
        r"आज",
        r"अभी",
        r"ताजा",
        r"लेटेस्ट",
        r"वर्तमान",
        r"सर्च",
        r"वेब पर",
        r"internet"
    ]

    return any(
        re.search(pattern, query, re.I)
        for pattern in patterns
    )


# ============================================================
# 6. DOCUMENT READER
# ============================================================

def read_document(uploaded_file):

    filename = uploaded_file.name.lower()
    content = uploaded_file.getvalue()

    if filename.endswith(".pdf"):

        from pypdf import PdfReader

        reader = PdfReader(
            io.BytesIO(content)
        )

        return "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )[:50000]

    if filename.endswith(".docx"):

        from docx import Document

        document = Document(
            io.BytesIO(content)
        )

        return "\n".join(
            paragraph.text
            for paragraph in document.paragraphs
        )[:50000]

    if filename.endswith((".txt", ".md")):

        return content.decode(
            "utf-8",
            errors="replace"
        )[:50000]

    if filename.endswith(".csv"):

        if pd is None:
            raise RuntimeError("pandas install करें।")

        frame = pd.read_csv(
            io.BytesIO(content)
        )

        return frame.head(300).to_string(
            index=False
        )[:50000]

    if filename.endswith((".xlsx", ".xls")):

        if pd is None:
            raise RuntimeError("pandas install करें।")

        workbook = pd.ExcelFile(
            io.BytesIO(content)
        )

        output = []

        for sheet in workbook.sheet_names[:8]:

            frame = pd.read_excel(
                io.BytesIO(content),
                sheet_name=sheet
            ).head(150)

            output.append(
                f"Sheet: {sheet}\n"
                + frame.to_string(index=False)
            )

        return "\n\n".join(output)[:50000]

    raise ValueError(
        "PDF, DOCX, TXT, MD, CSV या XLSX file दें।"
    )


# ============================================================
# 7. IMAGE GENERATION
# ============================================================

def generate_image(prompt, ratio):

    if not CLOUDFLARE_ACCOUNT_ID or not CLOUDFLARE_API_TOKEN:
        raise RuntimeError(
            "Cloudflare Account ID और API Token configure करें।"
        )

    dimensions = {
        "1:1": (1024, 1024),
        "16:9": (1344, 768),
        "9:16": (768, 1344)
    }

    width, height = dimensions[ratio]

    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/"
        "@cf/black-forest-labs/flux-1-schnell"
    )

    response = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}"
        },
        json={
            "prompt": prompt,
            "width": width,
            "height": height,
            "num_steps": 4
        },
        timeout=120
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Image API error: {response.text[:400]}"
        )

    try:
        data = response.json()

        if data.get("success") is False:
            raise RuntimeError(str(data.get("errors")))

        image_data = data.get("result", {}).get("image")

        if image_data:
            return base64.b64decode(image_data)

    except ValueError:
        pass

    return response.content


# ============================================================
# 8. STOCK MARKET
# ============================================================

def get_stock_quote(symbol):

    if not FINNHUB_API_KEY:
        raise RuntimeError(
            "FINNHUB_API_KEY configure नहीं है।"
        )

    response = requests.get(
        "https://finnhub.io/api/v1/quote",
        params={
            "symbol": symbol.upper().strip(),
            "token": FINNHUB_API_KEY
        },
        timeout=25
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Finnhub error: {response.text[:300]}"
        )

    data = response.json()

    if not data.get("c"):
        raise RuntimeError(
            "इस symbol के लिए quote नहीं मिला।"
        )

    return data


# ============================================================
# 9. PAGE DESIGN
# ============================================================

st.set_page_config(
    page_title=APP_NAME,
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
@import url(
'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap'
);

html, body, [class*="css"] {
    font-family: Inter, sans-serif;
}

.stApp {
    background:
        radial-gradient(
            ellipse at 10% 0%,
            rgba(105,70,225,.24),
            transparent 38%
        ),
        radial-gradient(
            ellipse at 90% 10%,
            rgba(35,115,220,.18),
            transparent 34%
        ),
        #080a14;
    color: #f5f6ff;
}

[data-testid="stSidebar"] {
    background: linear-gradient(
        180deg,
        #111329,
        #090d1b
    );
    border-right: 1px solid rgba(150,140,255,.16);
}

[data-testid="stSidebar"] * {
    color: #f0efff;
}

h1, h2, h3 {
    color: white !important;
    letter-spacing: -.035em;
}

p, label, .stMarkdown {
    color: #e7e9f7;
}

.stTextInput input,
.stTextArea textarea,
.stSelectbox div[data-baseweb="select"] {
    background: #12162a !important;
    color: white !important;
    border: 1px solid #34385f !important;
    border-radius: 12px !important;
}

.stButton button,
.stDownloadButton button {
    border-radius: 12px;
    border: 1px solid rgba(160,140,255,.35);
    background: linear-gradient(
        100deg,
        #6546db,
        #3567d8
    );
    color: white;
    font-weight: 700;
    min-height: 42px;
}

.stButton button:hover,
.stDownloadButton button:hover {
    border-color: #b2a5ff;
    color: white;
    filter: brightness(1.12);
}

div[data-testid="stChatMessage"] {
    background: rgba(22,25,47,.78);
    border: 1px solid rgba(145,130,255,.16);
    border-radius: 18px;
    padding: 14px 16px;
    margin-bottom: 12px;
}

div[data-testid="stMetric"] {
    background: rgba(22,25,47,.78);
    border: 1px solid #292d50;
    padding: 16px;
    border-radius: 16px;
}

.hero {
    padding: 30px;
    border-radius: 24px;
    margin: 8px 0 25px;
    background: linear-gradient(
        115deg,
        rgba(101,70,219,.32),
        rgba(37,104,207,.17)
    );
    border: 1px solid rgba(164,146,255,.26);
}

.hero-kicker {
    color: #bcb0ff;
    font-weight: 800;
    letter-spacing: .16em;
    font-size: 11px;
}

.hero-title {
    font-size: clamp(32px,4vw,49px);
    line-height: 1.08;
    font-weight: 900;
    color: white;
}

.hero-sub {
    color: #c6c9e2;
    font-size: 15px;
    margin-top: 10px;
}

.feature-card {
    background: rgba(20,24,46,.85);
    border: 1px solid rgba(140,130,230,.18);
    border-radius: 17px;
    padding: 18px;
    min-height: 125px;
}

.feature-icon {
    font-size: 25px;
}

.feature-title {
    color: white;
    font-weight: 800;
    margin-top: 8px;
}

.feature-description {
    color: #aeb4d2;
    font-size: 12px;
    margin-top: 5px;
}

.small-muted {
    color: #969bbd;
    font-size: 12px;
}
</style>
""", unsafe_allow_html=True)


def show_hero():

    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-kicker">
                YOUR CREATIVE INTELLIGENCE WORKSPACE
            </div>

            <div class="hero-title">
                {APP_NAME}<br>
                <span style="color:#aa9aff">
                    Think Beyond Limits.
                </span>
            </div>

            <div class="hero-sub">
                {TAGLINE} &nbsp; • &nbsp; Built by {CREATOR}
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )


# ============================================================
# 10. SESSION STATE
# ============================================================

initialize_database()

DEFAULTS = {
    "user": None,
    "messages": [],
    "chat_id": None,
    "page": "Home",
    "primary_provider": "Groq",
    "fallbacks": ["Gemini", "OpenAI"],
    "temperature": 0.6,
    "auto_search": True
}

for key, value in DEFAULTS.items():

    if key not in st.session_state:
        st.session_state[key] = value


def get_user_id():

    user = st.session_state.user

    if user and not user.get("guest"):
        return user["id"]

    return None


def get_provider_order():

    primary = st.session_state.primary_provider

    fallbacks = st.session_state.fallbacks

    return list(dict.fromkeys(
        [primary] + [
            provider
            for provider in fallbacks
            if provider != primary
        ]
    ))


def start_new_chat():

    user_id = get_user_id()

    if user_id is not None:
        st.session_state.chat_id = create_chat(user_id)
    else:
        st.session_state.chat_id = None

    st.session_state.messages = []
    st.session_state.page = "Chat"


# ============================================================
# 11. SIDEBAR NAVIGATION
# ============================================================

with st.sidebar:

    st.markdown(f"## ✦ {APP_NAME}")

    st.caption("Your intelligent creative workspace.")

    user = st.session_state.user

    if user:
        st.success(
            "Guest session"
            if user.get("guest")
            else f"Welcome, {user['username']}"
        )

    st.markdown("---")

    navigation = {
        "⌂  Home": "Home",
        "✦  AI Chat": "Chat",
        "▧  Image Studio": "Image Studio",
        "▤  Document AI": "Document AI",
        "↗  Stock Market": "Stock Market",
        "◈  My Creations": "My Creations",
        "⚙  Settings": "Settings",
        "ⓘ  About": "About"
    }

    for label, page_name in navigation.items():

        if st.button(
            label,
            key=f"nav_{page_name}",
            use_container_width=True
        ):
            st.session_state.page = page_name
            st.rerun()

    st.markdown("---")

    if st.button(
        "＋  New Chat",
        use_container_width=True
    ):
        start_new_chat()
        st.rerun()

    if user and not user.get("guest"):

        with st.expander("Chat History"):

            chats = get_user_chats(user["id"])

            for chat in chats[:20]:

                if st.button(
                    chat["title"][:32],
                    key=f"history_{chat['id']}",
                    use_container_width=True
                ):

                    st.session_state.chat_id = chat["id"]

                    rows = get_chat_messages(chat["id"])

                    st.session_state.messages = [
                        {
                            "role": row["role"],
                            "content": row["content"]
                        }
                        for row in rows
                    ]

                    st.session_state.page = "Chat"

                    st.rerun()

    st.markdown("---")

    if st.button(
        "Log Out",
        use_container_width=True
    ):

        st.session_state.user = None
        st.session_state.messages = []
        st.session_state.chat_id = None
        st.rerun()

    st.markdown("---")

    st.markdown(
        f"""
        <div class="small-muted">
            Version {APP_VERSION}<br>
            © {datetime.now().year} {APP_NAME}
        </div>
        """,
        unsafe_allow_html=True
    )


# ============================================================
# 12. LOGIN AND SIGNUP
# ============================================================

if not st.session_state.user:

    show_hero()

    st.markdown("### Welcome to NEXTGEN AI")

    st.write(
        "अपने account से login करें, नया account बनाएँ "
        "या Guest Mode में शुरुआत करें।"
    )

    login_tab, signup_tab = st.tabs([
        "Login",
        "Create Account"
    ])

    with login_tab:

        with st.form("login_form"):

            username = st.text_input("Username")

            password = st.text_input(
                "Password",
                type="password"
            )

            login = st.form_submit_button(
                "Login",
                use_container_width=True
            )

        if login:

            result = authenticate_user(
                username,
                password
            )

            if result:

                st.session_state.user = result
                st.session_state.messages = []
                st.session_state.chat_id = None

                st.success("Login successful.")

                st.rerun()

            else:

                st.error(
                    "Username या password सही नहीं है।"
                )

    with signup_tab:

        with st.form("signup_form"):

            new_username = st.text_input(
                "Choose username"
            )

            new_password = st.text_input(
                "Choose password",
                type="password"
            )

            confirm_password = st.text_input(
                "Confirm password",
                type="password"
            )

            signup = st.form_submit_button(
                "Create Account",
                use_container_width=True
            )

        if signup:

            if new_password != confirm_password:

                st.error("Passwords match नहीं करते।")

            else:

                success, message = register_user(
                    new_username,
                    new_password
                )

                if success:
                    st.success(message)
                else:
                    st.error(message)

    if st.button(
        "Continue as Guest",
        use_container_width=True
    ):

        st.session_state.user = {
            "id": None,
            "username": "Guest",
            "guest": True
        }

        st.session_state.messages = []
        st.session_state.chat_id = None

        st.rerun()

    st.stop()


# ============================================================
# 13. HOME DASHBOARD
# ============================================================

page = st.session_state.page

if page == "Home":

    show_hero()

    st.markdown("### Your AI Workspace")

    st.write(
        "एक ही जगह पर सवाल पूछें, documents समझें, "
        "images बनाएँ और market data देखें।"
    )

    columns = st.columns(4)

    features = [
        ("✦", "AI Chat", "Ask, learn and solve."),
        ("▧", "Image Studio", "Create visual ideas."),
        ("▤", "Document AI", "Understand your files."),
        ("↗", "Stock Market", "Explore stock quotes.")
    ]

    for column, feature in zip(columns, features):

        icon, title, description = feature

        with column:

            st.markdown(
                f"""
                <div class="feature-card">
                    <div class="feature-icon">{icon}</div>
                    <div class="feature-title">{title}</div>
                    <div class="feature-description">
                        {description}
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

    st.markdown("### Start something")

    quick_prompt = st.text_input(
        "What would you like to ask?",
        placeholder="Ask NEXTGEN AI anything..."
    )

    if st.button("Start Chatting") and quick_prompt.strip():

        st.session_state.page = "Chat"

        st.session_state.pending_prompt = quick_prompt.strip()

        st.rerun()


# ============================================================
# 14. AI CHAT
# ============================================================

elif page == "Chat":

    show_hero()

    if (
        st.session_state.chat_id is None
        and get_user_id() is not None
    ):

        st.session_state.chat_id = create_chat(
            get_user_id()
        )

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):

            st.markdown(message["content"])

    prompt = st.session_state.pop(
        "pending_prompt",
        None
    )

    typed_prompt = st.chat_input(
        "Message NEXTGEN AI..."
    )

    if typed_prompt:
        prompt = typed_prompt

    if prompt:

        prompt = prompt.strip()

        if not prompt:
            st.stop()

        st.session_state.messages.append({
            "role": "user",
            "content": prompt
        })

        chat_id = st.session_state.chat_id

        if chat_id:

            save_message(
                chat_id,
                "user",
                prompt
            )

            if len(st.session_state.messages) == 1:

                with database() as conn:

                    conn.execute(
                        """
                        UPDATE chats
                        SET title=?,updated_at=?
                        WHERE id=?
                        """,
                        (
                            prompt[:55],
                            current_time(),
                            chat_id
                        )
                    )

        with st.chat_message("user"):
            st.markdown(prompt)

        history = list(
            st.session_state.messages
        )

        # Automatic web search for current or time-sensitive questions.
        if (
            st.session_state.auto_search
            and should_search(prompt)
            and TAVILY_API_KEY
        ):

            try:

                results = search_web(prompt)

                if results:

                    history[-1] = {
                        "role": "user",
                        "content": (
                            prompt
                            + "\n\n"
                            + search_context(results)
                        )
                    }

            except Exception as error:

                st.warning(
                    f"Web search उपलब्ध नहीं हुआ: {error}"
                )

        with st.chat_message("assistant"):

            with st.spinner(
                "NEXTGEN AI is thinking..."
            ):

                try:

                    answer, provider = ask_ai(
                        history,
                        get_provider_order(),
                        st.session_state.temperature
                    )

                    st.markdown(answer)

                    st.caption(
                        f"AI Provider: {provider}"
                    )

                except Exception as error:

                    answer = (
                        "AI response नहीं मिल पाया। "
                        "Settings में API configuration जाँचें।\n\n"
                        f"Technical detail: {str(error)[:700]}"
                    )

                    st.error(answer)

        st.session_state.messages.append({
            "role": "assistant",
            "content": answer
        })

        if chat_id:
            save_message(
                chat_id,
                "assistant",
                answer
            )

        st.rerun()

    if st.session_state.messages:

        latest_answer = next(
            (
                item["content"]
                for item in reversed(st.session_state.messages)
                if item["role"] == "assistant"
            ),
            None
        )

        if latest_answer:

            st.markdown("---")

            st.download_button(
                "Download Latest Answer",
                latest_answer,
                file_name="nextgen_answer.txt",
                mime="text/plain"
            )


# ============================================================
# 15. IMAGE STUDIO
# ============================================================

elif page == "Image Studio":

    show_hero()

    st.markdown("### NEXTGEN Image Studio")

    image_prompt = st.text_area(
        "Describe the image you want",
        placeholder=(
            "A cinematic futuristic city at sunset, "
            "dramatic lighting, ultra detailed..."
        ),
        height=140
    )

    ratio = st.selectbox(
        "Aspect Ratio",
        ["1:1", "16:9", "9:16"]
    )

    st.caption(
        "Image generation uses the configured Cloudflare FLUX endpoint."
    )

    if st.button(
        "Generate Image",
        use_container_width=True
    ):

        if not image_prompt.strip():

            st.warning("पहले image prompt लिखें।")

        else:

            with st.spinner("Creating your image..."):

                try:

                    image_bytes = generate_image(
                        image_prompt.strip(),
                        ratio
                    )

                    filename = (
                        f"nextgen_image_{int(time.time())}.png"
                    )

                    file_path = (
                        CREATION_DIR / filename
                    )

                    file_path.write_bytes(image_bytes)

                    st.image(
                        image_bytes,
                        caption=f"Generated image • {ratio}"
                    )

                    save_creation(
                        get_user_id(),
                        "image",
                        image_prompt,
                        file_path
                    )

                    st.download_button(
                        "Download Image",
                        image_bytes,
                        file_name=filename,
                        mime="image/png"
                    )

                except Exception as error:

                    st.error(str(error))


# ============================================================
# 16. DOCUMENT AI
# ============================================================

elif page == "Document AI":

    show_hero()

    st.markdown("### NEXTGEN Document Intelligence")

    uploaded_file = st.file_uploader(
        "Upload your document",
        type=[
            "pdf",
            "docx",
            "txt",
            "md",
            "csv",
            "xlsx",
            "xls"
        ]
    )

    task = st.selectbox(
        "Choose an operation",
        [
            "Summarize",
            "Explain simply",
            "Create study notes",
            "Extract key points",
            "Answer questions about this file"
        ]
    )

    extra_question = st.text_input(
        "Additional instruction",
        placeholder="Explain this in simple Hinglish..."
    )

    if uploaded_file and st.button(
        "Analyze Document",
        use_container_width=True
    ):

        try:

            document_text = read_document(
                uploaded_file
            )

            if not document_text.strip():

                st.warning(
                    "इस file से readable text नहीं मिला।"
                )

            else:

                task_message = f"""
Task: {task}

Additional instruction:
{extra_question or "None"}

Document:
{document_text}
"""

                with st.spinner(
                    "Reading and analyzing your document..."
                ):

                    answer, provider = ask_ai(
                        [
                            {
                                "role": "user",
                                "content": task_message
                            }
                        ],
                        get_provider_order(),
                        st.session_state.temperature
                    )

                st.markdown(answer)

                st.caption(
                    f"Analyzed using {provider}"
                )

                st.download_button(
                    "Download Analysis",
                    answer,
                    file_name="nextgen_document_analysis.txt",
                    mime="text/plain"
                )

        except Exception as error:

            st.error(
                f"Document analysis failed: {error}"
            )


# ============================================================
# 17. STOCK MARKET
# ============================================================

elif page == "Stock Market":

    show_hero()

    st.markdown("### NEXTGEN Market Watch")

    symbol = st.text_input(
        "Enter stock symbol",
        value="AAPL",
        help="Example: AAPL, MSFT, NVDA. Symbol availability depends on Finnhub."
    )

    if st.button(
        "Get Stock Quote",
        use_container_width=True
    ):

        try:

            quote = get_stock_quote(symbol)

            current = quote.get("c", 0)
            change = quote.get("d", 0)
            percent = quote.get("dp", 0)

            a, b, c, d = st.columns(4)

            a.metric(
                "Current Price",
                f"{current:,.2f}"
            )

            b.metric(
                "Change",
                f"{change:,.2f}",
                f"{percent:.2f}%"
            )

            c.metric(
                "Day High",
                f"{quote.get('h', 0):,.2f}"
            )

            d.metric(
                "Day Low",
                f"{quote.get('l', 0):,.2f}"
            )

            st.caption(
                "Quote data provided by Finnhub. "
                "Availability and delay depend on your API plan."
            )

        except Exception as error:

            st.error(str(error))


# ============================================================
# 18. MY CREATIONS
# ============================================================

elif page == "My Creations":

    show_hero()

    st.markdown("### Your Saved Creations")

    creations = get_creations(
        get_user_id()
    )

    if not creations:

        st.info(
            "अभी कोई saved creation नहीं है। "
            "Image Studio से शुरुआत करें।"
        )

    for creation in creations:

        with st.container(border=True):

            st.markdown(
                f"**{creation['kind'].title()}**"
            )

            st.write(
                creation["title"]
            )

            st.caption(
                creation["created_at"]
            )

            path = Path(
                creation["file_path"]
            )

            if path.exists():

                if creation["kind"] == "image":

                    st.image(
                        str(path),
                        width=320
                    )

                st.download_button(
                    "Download",
                    path.read_bytes(),
                    file_name=path.name,
                    key=f"creation_{creation['id']}"
                )

            else:

                st.caption(
                    "इस deployment में original file उपलब्ध नहीं है।"
                )


# ============================================================
# 19. SETTINGS
# ============================================================

elif page == "Settings":

    show_hero()

    st.markdown("### AI Settings")

    providers = [
        "Groq",
        "Gemini",
        "OpenAI",
        "Custom API"
    ]

    current_primary = st.session_state.primary_provider

    st.session_state.primary_provider = st.selectbox(
        "Primary AI Provider",
        providers,
        index=providers.index(current_primary)
    )

    st.session_state.fallbacks = st.multiselect(
        "Fallback Providers",
        providers,
        default=st.session_state.fallbacks
    )

    st.session_state.temperature = st.slider(
        "Creativity",
        0.0,
        1.0,
        float(st.session_state.temperature),
        0.1
    )

    st.session_state.auto_search = st.toggle(
        "Automatic Web Search",
        value=st.session_state.auto_search
    )

    st.markdown("---")

    st.markdown("### API Connection Status")

    statuses = {
        "Groq": bool(GROQ_API_KEY),
        "Gemini": bool(GEMINI_API_KEY),
        "OpenAI": bool(OPENAI_API_KEY),
        "Tavily Search": bool(TAVILY_API_KEY),
        "Cloudflare Image": bool(
            CLOUDFLARE_ACCOUNT_ID
            and CLOUDFLARE_API_TOKEN
        ),
        "Finnhub": bool(FINNHUB_API_KEY),
        "Custom API": bool(
            CUSTOM_API_KEY
            and CUSTOM_API_BASE
        )
    }

    for name, configured in statuses.items():

        icon = "🟢" if configured else "⚪"

        status = (
            "Configured"
            if configured
            else "Not configured"
        )

        st.write(
            f"{icon} **{name}:** {status}"
        )

    st.info(
        "API keys को app.py में hard-code न करें। "
        "Streamlit Cloud के App settings → Secrets में रखें।"
    )

    with st.expander("Example Streamlit Secrets"):

        st.code(
            """
GROQ_API_KEY = "your-key"
GEMINI_API_KEY = "your-key"
OPENAI_API_KEY = "your-key"

TAVILY_API_KEY = "your-key"

CLOUDFLARE_ACCOUNT_ID = "your-account-id"
CLOUDFLARE_API_TOKEN = "your-token"

FINNHUB_API_KEY = "your-key"

# Optional custom OpenAI-compatible API
CUSTOM_API_KEY = "your-key"
CUSTOM_API_BASE = "https://provider.example/v1"
CUSTOM_MODEL = "model-name"
            """,
            language="toml"
        )


# ============================================================
# 20. ABOUT NEXTGEN AI
# ============================================================

elif page == "About":

    show_hero()

    st.markdown(
        f"""
        ## About {APP_NAME}

        **{APP_NAME}** is an AI workspace designed to bring
        useful AI tools into one simple experience.

        ### Created by

        **{CREATOR}**

        ### Our Vision

        Make AI more useful for learning, creativity,
        research and everyday problem-solving.

        ### Our Features

        - AI Chat
        - Multiple AI providers
        - Automatic web search
        - Image generation
        - Document understanding
        - Stock quote lookup
        - Personal chat history
        - Saved creations

        ### Brand

        **{APP_NAME} — {TAGLINE}**
        """
    )


# ============================================================
# 21. FOOTER
# ============================================================

st.markdown("---")

st.markdown(
    f"""
    <div style="
        text-align:center;
        color:#858ba9;
        font-size:11px;
        padding:12px;
    ">
        ✦ {APP_NAME}
        &nbsp; • &nbsp;
        {TAGLINE}
        &nbsp; • &nbsp;
        Created by {CREATOR}
        &nbsp; • &nbsp;
        Version {APP_VERSION}
    </div>
    """,
    unsafe_allow_html=True
)
