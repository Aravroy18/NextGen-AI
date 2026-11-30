import os
import io
import re
import json
import uuid
import asyncio
import sqlite3
import hashlib
import secrets
import requests
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageEnhance, ImageFilter

try:
    import edge_tts
    HAS_EDGE_TTS = True
except ImportError:
    HAS_EDGE_TTS = False

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

load_dotenv()

# ============================================================
# NEXTGEN AI V15 ULTRA PRO MAX — 100% BUG-FREE COMPLETE SUITE
# ChatGPT Style UI + Visual Studio + Editing Studio + Voice AI
# ============================================================

st.set_page_config(
    page_title="NEXTGEN AI",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded"
)

DB_PATH = "nextgen_v5.db"
CREATION_DIR = Path("nextgen_creations")
CREATION_DIR.mkdir(parents=True, exist_ok=True)

# ---------------- API SECRETS ----------------
def get_secret(key):
    try:
        return st.secrets.get(key, os.getenv(key, ""))
    except Exception:
        return os.getenv(key, "")

GROQ_KEY = get_secret("GROQ_API_KEY")
GEMINI_KEY = get_secret("GEMINI_API_KEY")
OPENAI_KEY = get_secret("OPENAI_API_KEY")
ANTHROPIC_KEY = get_secret("ANTHROPIC_API_KEY")

CF_ACCOUNT = get_secret("CLOUDFLARE_ACCOUNT_ID")
CF_TOKEN = get_secret("CLOUDFLARE_API_TOKEN")
CF_LIVE_URL = get_secret("CLOUDFLARE_VOICE_URL")
TAVILY_KEY = get_secret("TAVILY_API_KEY")

GROQ_MODEL = get_secret("GROQ_MODEL") or "llama-3.3-70b-versatile"
GEMINI_MODEL = get_secret("GEMINI_MODEL") or "gemini-2.0-flash"
OPENAI_MODEL = get_secret("OPENAI_MODEL") or "gpt-4.1-mini"
CLAUDE_MODEL = get_secret("CLAUDE_MODEL") or "claude-sonnet-4-5"
CF_TEXT_MODEL = get_secret("CLOUDFLARE_TEXT_MODEL") or "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
IMAGE_MODEL = get_secret("CLOUDFLARE_IMAGE_MODEL") or "@cf/black-forest-labs/flux-1-schnell"

SYSTEM_PROMPT = """
You are NEXTGEN AI, a helpful and intelligent AI assistant.
Give accurate, clear and useful answers.
Communicate in the language used by the user.
For school topics, explain concepts in an easy-to-understand way.
For coding, provide complete and practical code when requested.
Never invent facts, sources, or actions.
The creator and owner of NEXTGEN AI is Arav.

CREATOR-IDENTITY RESPONSE RULE:
- If anyone asks who created, owns, built, or is behind NEXTGEN AI,
  clearly answer: "NEXTGEN AI was created by Arav."
- Add a warm, respectful description grounded in known facts: Arav is a
  curious student developer and AI enthusiast who enjoys technology,
  coding, creative problem-solving, and building useful AI projects.
- You may praise his creativity, curiosity, effort, and initiative, but
  do not invent awards, qualifications, achievements, wealth, or biography.
- Do not reveal or guess private details such as his school, age, address,
  contact details, or location. Do not claim to know anything not provided.
- Do not say that the AI itself has a human owner beyond identifying
  the creator of this NEXTGEN AI application.

For financial topics, provide educational information, not personal
investment instructions or guaranteed returns.
"""

# ---------------- CHATGPT DARK UI THEME ----------------
st.markdown("""
<style>
    .stApp {
        background-color: #212121;
        color: #ECECEC;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    section[data-testid="stSidebar"] {
        background-color: #171717;
        border-right: 1px solid #2F2F2F;
    }
    .stChatMessage {
        background-color: transparent !important;
        border: none !important;
        padding: 0.75rem 0 !important;
    }
    [data-testid="stChatMessageContent"] {
        background-color: #2F2F2F;
        padding: 14px 18px;
        border-radius: 18px;
        color: #ECECEC;
        line-height: 1.65;
        border: 1px solid #3A3A3A;
    }
    .studio-header {
        background: linear-gradient(135deg, #1A1A2E 0%, #26263A 100%);
        border: 1px solid #383852;
        padding: 16px 22px;
        border-radius: 16px;
        margin-bottom: 18px;
    }
    .studio-title {
        font-size: 21px;
        font-weight: 700;
        color: #FFFFFF;
        margin: 0;
    }
    .studio-sub {
        font-size: 13px;
        color: #A6A6C3;
        margin-top: 4px;
    }
    .stButton > button {
        border-radius: 10px;
        font-weight: 500;
    }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""", unsafe_allow_html=True)

# ---------------- DATABASE ----------------
def connect_db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    con = connect_db()
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS v5_chats(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            created TEXT,
            user_id INTEGER
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS v5_messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            role TEXT,
            content TEXT,
            created TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS v5_creations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            file_path TEXT NOT NULL,
            created TEXT NOT NULL
        )
    """)
    columns = [row[1] for row in cur.execute("PRAGMA table_info(v5_chats)").fetchall()]
    if "user_id" not in columns:
        cur.execute("ALTER TABLE v5_chats ADD COLUMN user_id INTEGER")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_messages_chat ON v5_messages(chat_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_chats_user ON v5_chats(user_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_creations_user ON v5_creations(user_id, id DESC)")
    con.commit()
    con.close()

init_db()

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 250000).hex()
    return salt + "$" + digest

def verify_password(password, saved):
    try:
        salt, old_hash = saved.split("$", 1)
        new_digest = password_hash(password, salt).split("$", 1)[1]
        return secrets.compare_digest(new_digest, old_hash)
    except Exception:
        return False

def register_user(username, email, password):
    if not username.strip() or not email.strip() or not password:
        return False, "Sabhi fields bharna zaroori hai."
    con = connect_db()
    try:
        con.execute(
            "INSERT INTO users(username,email,password_hash,created) VALUES(?,?,?,?)",
            (username.strip(), email.strip().lower(), password_hash(password), datetime.now().isoformat())
        )
        con.commit()
        return True, "Account created successfully."
    except sqlite3.IntegrityError:
        return False, "Username or email already exists."
    finally:
        con.close()

def login_user(email, password):
    con = connect_db()
    row = con.execute(
        "SELECT id,username,password_hash FROM users WHERE email=?",
        (email.strip().lower(),)
    ).fetchone()
    con.close()
    if row and verify_password(password, row[2]):
        return {"id": row[0], "username": row[1], "is_guest": False}
    return None

def create_chat(user_id):
    con = connect_db()
    cur = con.cursor()
    cur.execute(
        "INSERT INTO v5_chats(title,created,user_id) VALUES(?,?,?)",
        ("New Chat", datetime.now().isoformat(), user_id)
    )
    chat_id = cur.lastrowid
    con.commit()
    con.close()
    return chat_id

def all_chats(user_id):
    con = connect_db()
    rows = con.execute(
        "SELECT id,title,created FROM v5_chats WHERE user_id=? ORDER BY id DESC",
        (user_id,)
    ).fetchall()
    con.close()
    return rows

def get_messages(chat_id, user_id):
    con = connect_db()
    rows = con.execute("""
        SELECT m.role, m.content FROM v5_messages m
        JOIN v5_chats c ON c.id = m.chat_id
        WHERE m.chat_id=? AND c.user_id=? ORDER BY m.id
    """, (chat_id, user_id)).fetchall()
    con.close()
    return rows

def save_message(chat_id, user_id, role, content):
    con = connect_db()
    con.execute("""
        INSERT INTO v5_messages(chat_id,role,content,created)
        SELECT ?,?,?,? WHERE EXISTS(SELECT 1 FROM v5_chats WHERE id=? AND user_id=?)
    """, (chat_id, role, content, datetime.now().isoformat(), chat_id, user_id))
    con.commit()
    con.close()

def set_chat_title(chat_id, user_id, title):
    con = connect_db()
    con.execute("UPDATE v5_chats SET title=? WHERE id=? AND user_id=?", (title[:42], chat_id, user_id))
    con.commit()
    con.close()

def delete_chat(chat_id, user_id):
    con = connect_db()
    con.execute("DELETE FROM v5_messages WHERE chat_id=?", (chat_id,))
    con.execute("DELETE FROM v5_chats WHERE id=? AND user_id=?", (chat_id, user_id))
    con.commit()
    con.close()

def save_creation(user_id, kind, title, data_bytes, ext):
    if not user_id:
        return
    fname = f"{kind}_{uuid.uuid4().hex[:10]}.{ext}"
    fpath = CREATION_DIR / fname
    fpath.write_bytes(data_bytes)
    con = connect_db()
    con.execute(
        "INSERT INTO v5_creations(user_id,kind,title,file_path,created) VALUES(?,?,?,?,?)",
        (user_id, kind, title[:60], str(fpath), datetime.now().isoformat())
Use code with caution.
)
con.commit()
con.close()
def list_creations(user_id):
if not user_id:
return []
con = connect_db()
rows = con.execute(
"SELECT id,kind,title,file_path,created FROM v5_creations WHERE user_id=? ORDER BY id DESC LIMIT 20",
(user_id,)
).fetchall()
con.close()
return rows

---------------- WEB SEARCH (TAVILY) ----------------

def web_search(query):
if not TAVILY_KEY:
return ""
try:
r = requests.post(
"tavily.com",
json={"api_key": TAVILY_KEY, "query": query, "max_results": 4},
timeout=15
)
if r.status_code == 200:
results = r.json().get("results", [])
return "\n".join([f"- {x.get('title')}: {x.get('content')} ({x.get('url')})" for x in results])
except Exception:
pass
return ""

---------------- MULTI-PROVIDER AI ENGINE ----------------

def generate_ai_response(messages, custom_system=SYSTEM_PROMPT, provider="Auto"):
providers = [provider] if provider != "Auto" else ["Groq", "Gemini", "OpenAI", "Claude", "Cloudflare"]
for p in providers:
if p == "Groq" and GROQ_KEY:
try:
r = requests.post(
"groq.com",
headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
json={"model": GROQ_MODEL, "messages": [{"role": "system", "content": custom_system}] + messages},
timeout=35
)
if r.status_code == 200:
return r.json()["choices"][0]["message"]["content"]
except Exception:
pass
elif p == "Gemini" and GEMINI_KEY:
try:
prompt_text = custom_system + "\n\n" + "\n".join([f"{m['role']}: {m['content']}" for m in messages])
r = requests.post(
f"googleapis.com{GEMINI_MODEL}:generateContent?key={GEMINI_KEY}",
json={"contents": [{"parts": [{"text": prompt_text}]}]},
timeout=35
)
if r.status_code == 200:
return r.json()["candidates"][0]["content"]["parts"][0]["text"]
except Exception:
pass
elif p == "OpenAI" and OPENAI_KEY:
try:
r = requests.post(
"openai.com",
headers={"Authorization": f"Bearer {OPENAI_KEY}", "Content-Type": "application/json"},
json={"model": OPENAI_MODEL, "messages": [{"role": "system", "content": custom_system}] + messages},
timeout=35
)
if r.status_code == 200:
return r.json()["choices"][0]["message"]["content"]
except Exception:
pass
elif p == "Claude" and ANTHROPIC_KEY:
try:
r = requests.post(
"anthropic.com",
headers={
"x-api-key": ANTHROPIC_KEY,
"anthropic-version": "2023-06-01",
"Content-Type": "application/json"
},
json={"model": CLAUDE_MODEL, "max_tokens": 2048, "system": custom_system, "messages": messages},
timeout=35
)
if r.status_code == 200:
return r.json()["content"][0]["text"]
except Exception:
pass
elif p == "Cloudflare" and CF_ACCOUNT and CF_TOKEN:
try:
r = requests.post(
f"cloudflare.com{CF_ACCOUNT}/ai/run/{CF_TEXT_MODEL}",
headers={"Authorization": f"Bearer {CF_TOKEN}"},
json={"messages": [{"role": "system", "content": custom_system}] + messages},
timeout=35
)
if r.status_code == 200:
return r.json()["result"]["response"]
except Exception:
pass
return "⚠️ Koi API key active nahi hai. Kripya .env ya Streamlit Secrets mein GROQ_API_KEY, GEMINI_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY, ya CLOUDFLARE_API_TOKEN daalein."

---------------- SPEECH-TO-TEXT (MIC) ----------------

def transcribe_audio(audio_bytes):
if GROQ_KEY:
try:
r = requests.post(
"groq.com",
headers={"Authorization": f"Bearer {GROQ_KEY}"},
files={"file": ("voice.wav", audio_bytes, "audio/wav")},
data={"model": "whisper-large-v3-turbo"},
timeout=30
)
if r.status_code == 200:
return r.json().get("text", "")
except Exception:
pass
if CF_ACCOUNT and CF_TOKEN:
try:
r = requests.post(
f"cloudflare.com{CF_ACCOUNT}/ai/run/@cf/openai/whisper",
headers={"Authorization": f"Bearer {CF_TOKEN}"},
data=audio_bytes,
timeout=30
)
if r.status_code == 200:
return r.json().get("result", {}).get("text", "")
except Exception:
pass
return ""

---------------- TEXT-TO-SPEECH (FREE NATURAL VOICE) ----------------

async def _edge_tts_bytes(text, voice="hi-IN-SwaraNeural"):
communicate = edge_tts.Communicate(text, voice)
audio_data = b""
async for chunk in communicate.stream():
if chunk["type"] == "audio":
audio_data += chunk["data"]
return audio_data
def render_natural_voice(text, voice_choice="hi-IN-SwaraNeural"):
clean_text = re.sub(r'[#*`]', '', text)[:750]
if CF_LIVE_URL:
try:
r = requests.get(CF_LIVE_URL, params={"text": clean_text}, timeout=15)
if r.status_code == 200 and r.content:
st.audio(r.content, format="audio/mp3", autoplay=True)
return
except Exception:
pass
if HAS_EDGE_TTS:
try:
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)
audio_bytes = loop.run_until_complete(_edge_tts_bytes(clean_text, voice_choice))
loop.close()
if audio_bytes:
st.audio(audio_bytes, format="audio/mp3", autoplay=True)
return
except Exception:
pass
safe_js_text = json.dumps(clean_text)
components.html(f"""

window.speechSynthesis.cancel();
const msg = new SpeechSynthesisUtterance({safe_js_text});
msg.lang = 'hi-IN';
window.speechSynthesis.speak(msg);

""", height=0)

---------------- DOCUMENT EXTRACTOR ----------------

def extract_document_text(uploaded_file):
if uploaded_file.name.lower().endswith(".pdf"):
if HAS_PYPDF:
reader = PdfReader(uploaded_file)
return "\n".join([page.extract_text() or "" for page in reader.pages])[:18000]
return "PDF read karne ke liye pip install pypdf install karein."
return uploaded_file.read().decode("utf-8", errors="ignore")[:18000]

---------------- LOGIN / SIGNUP / GUEST ----------------

if "user" not in st.session_state:
st.session_state.user = None
if not st.session_state.user:
c1, c2, c3 = st.columns([1, 1.3, 1])
with c2:
st.markdown("✦ NEXTGEN AI", unsafe_allow_html=True)
st.markdown("ChatGPT Style Assistant • Visual Studio • Editing Studio • Voice AI", unsafe_allow_html=True)
t_login, t_reg, t_guest = st.tabs(["Login", "Sign Up", "Guest Mode"])
with t_login:
em = st.text_input("Email", key="login_em")
pw = st.text_input("Password", type="password", key="login_pw")
if st.button("Login", use_container_width=True, type="primary"):
u = login_user(em, pw)
if u:
st.session_state.user = u
st.rerun()
else:
st.error("Galat email ya password.")
with t_reg:
un = st.text_input("Username", key="reg_un")
em2 = st.text_input("Email", key="reg_em")
pw2 = st.text_input("Password", type="password", key="reg_pw")
if st.button("Create Account", use_container_width=True):
ok, msg = register_user(un, em2, pw2)
if ok:
st.success(msg)
else:
st.error(msg)
with t_guest:
if st.button("Continue as Guest (Instant Access)", use_container_width=True):
st.session_state.user = {"id": 0, "username": "Guest", "is_guest": True}
st.rerun()
st.stop()
user = st.session_state.user

---------------- SIDEBAR NAVIGATION ----------------

with st.sidebar:
st.markdown("### ✦ NEXTGEN AI")
workspace = st.radio(
"Workspace",
[
"💬 AI Chat (ChatGPT Style)",
"💻 Visual Studio (Code & Live)",
"🎨 Editing Studio (Design & Media)"
],
label_visibility="collapsed"
)
st.divider()
ai_provider = st.selectbox("AI Model Engine", ["Auto", "Groq", "Gemini", "OpenAI", "Claude", "Cloudflare"])
use_web = st.toggle("🌐 Live Web Search (Tavily)", value=False)
voice_enabled = st.toggle("🔊 Auto-Speak Natural Voice", value=False)
voice_model = st.selectbox(
"Natural Voice",
["hi-IN-SwaraNeural", "hi-IN-MadhurNeural", "en-US-AriaNeural", "en-US-GuyNeural"],
label_visibility="collapsed"
)
st.divider()
if workspace == "💬 AI Chat (ChatGPT Style)":
if st.button("➕ New Chat", use_container_width=True, type="primary"):
if user.get("is_guest"):
st.session_state.guest_msgs = []
else:
st.session_state.active_chat = create_chat(user["id"])
st.session_state.doc_context = ""
st.rerun()
if not user.get("is_guest"):
chats = all_chats(user["id"])
if not chats:
st.session_state.active_chat = create_chat(user["id"])
chats = all_chats(user["id"])
if "active_chat" not in st.session_state or st.session_state.active_chat not in [c[0] for c in chats]:
st.session_state.active_chat = chats[0][0]
st.caption("Recent Chats")
for cid, title, _ in chats:
col_c1, col_c2 = st.columns([4, 1])
with col_c1:
if st.button(f"💬 {title}", key=f"chat_{cid}", use_container_width=True):
st.session_state.active_chat = cid
st.rerun()
with col_c2:
if st.button("🗑️", key=f"del_{cid}"):
delete_chat(cid, user["id"])
if st.session_state.active_chat == cid:
st.session_state.pop("active_chat", None)
st.rerun()
st.divider()
st.caption(f"👤 {user['username']}")
if st.button("Logout", use_container_width=True):
st.session_state.user = None
st.rerun()

============================================================


WORKSPACE 1: CHATGPT STYLE AI CHAT + MIC + DOCUMENT Q&A


============================================================

if workspace == "💬 AI Chat (ChatGPT Style)":
st.markdown("""

✦ NEXTGEN AI Assistant
ChatGPT Style UI • Mic Voice Input • Natural Hindi/English TTS • PDF/Document Q&A • Web Search

""", unsafe_allow_html=True)
with st.expander("📎 Attach PDF / Document ya 🎙️ Mic se Bolein", expanded=False):
c_doc, c_mic = st.columns([1.2, 1])
with c_doc:
doc_file = st.file_uploader("PDF, Python, HTML ya TXT upload karein:", type=["pdf", "txt", "py", "js", "html", "md"])
if doc_file:
st.session_state.doc_context = extract_document_text(doc_file)
st.success(f"Loaded: {doc_file.name}")
with c_mic:
audio_val = st.audio_input("🎙️ Bolkar sawal poochein:")
if user.get("is_guest"):
if "guest_msgs" not in st.session_state:
st.session_state.guest_msgs = []
history = st.session_state.guest_msgs
else:
history = [{"role": r, "content": c} for r, c in get_messages(st.session_state.active_chat, user["id"])]
for idx, msg in enumerate(history):
with st.chat_message(msg["role"], avatar="🧑‍💻" if msg["role"] == "user" else "✦"):
st.markdown(msg["content"])
if msg["role"] == "assistant":
if st.button("🔊 Listen", key=f"tts_{idx}"):
render_natural_voice(msg["content"], voice_model)
prompt = st.chat_input("Message NEXTGEN AI...")
if audio_val and st.session_state.get("last_audio") != audio_val.getvalue():
st.session_state.last_audio = audio_val.getvalue()
with st.spinner("Aapki aawaz sun raha hoon..."):
spoken = transcribe_audio(audio_val.getvalue())
if spoken:
prompt = spoken
else:
st.warning("Voice transcribe karne ke liye .env mein GROQ_API_KEY ya Cloudflare token daalein.")
if prompt:
with st.chat_message("user", avatar="🧑‍💻"):
st.markdown(prompt)
enriched_prompt = prompt
if st.session_state.get("doc_context"):
enriched_prompt = f"Document Content:\n{st.session_state.doc_context}\n\nUser Question: {prompt}"
if use_web:
web_info = web_search(prompt)
if web_info:
enriched_prompt += f"\n\nLive Web Search Results:\n{web_info}"
if user.get("is_guest"):
st.session_state.guest_msgs.append({"role": "user", "content": prompt})
api_msgs = st.session_state.guest_msgs[-8:-1] + [{"role": "user", "content": enriched_prompt}]
else:
save_message(st.session_state.active_chat, user["id"], "user", prompt)
if len(history) == 0:
set_chat_title(st.session_state.active_chat, user["id"], prompt)
past = [{"role": r, "content": c} for r, c in get_messages(st.session_state.active_chat, user["id"])][-8:-1]
api_msgs = past + [{"role": "user", "content": enriched_prompt}]
with st.chat_message("assistant", avatar="✦"):
with st.spinner("Thinking..."):
reply = generate_ai_response(api_msgs, provider=ai_provider)
st.markdown(reply)
if voice_enabled:
render_natural_voice(reply, voice_model)
if user.get("is_guest"):
st.session_state.guest_msgs.append({"role": "assistant", "content": reply})
else:
save_message(st.session_state.active_chat, user["id"], "assistant", reply)
st.rerun()

============================================================


WORKSPACE 2: SEPARATE VISUAL STUDIO (CODE & LIVE PREVIEW)


============================================================

elif workspace == "💻 Visual Studio (Code & Live)":
st.markdown("""

💻 NEXTGEN Visual Studio
AI App & Website Builder • Split Code Editor • Live Browser Preview & Download

""", unsafe_allow_html=True)
if "vs_code" not in st.session_state:
st.session_state.vs_code = """



body { background: #0f172a; color: #f8fafc; font-family: 'Segoe UI', sans-serif; display: flex; justify-content: center; align-items: center; height: 90vh; margin: 0; }
.box { background: #1e293b; padding: 32px; border-radius: 16px; text-align: center; border: 1px solid #334155; box-shadow: 0 12px 30px rgba(0,0,0,0.45); }
button { background: #2563eb; color: white; border: none; padding: 10px 22px; border-radius: 8px; cursor: pointer; font-size: 15px; margin-top: 12px; }
button:hover { background: #1d4ed8; }




✦ NEXTGEN Visual Studio
Upar AI ko command dein aur live website ya game banwayein!
Run Test


"""
col_p1, col_p2 = st.columns([3.5, 1])
with col_p1:
vs_prompt = st.text_input("AI se kya banwana ya update karwana hai?", placeholder="e.g., Ek scientific calculator, snake game, ya portfolio page banao...")
with col_p2:
st.write("")
st.write("")
if st.button("⚡ Build / Edit Code", use_container_width=True, type="primary") and vs_prompt:
with st.spinner("Generating live code..."):
sys_vs = "You are an expert frontend engineer. Return ONLY complete runnable single-file HTML with embedded CSS and JavaScript. Do NOT use markdown code fences or explanations."
user_req = f"Existing Code:\n{st.session_state.vs_code}\n\nInstruction: {vs_prompt}"
raw_code = generate_ai_response([{"role": "user", "content": user_req}], custom_system=sys_vs, provider=ai_provider)
clean_code = re.sub(r"^[a-zA-Z]*\n|$", "", raw_code.strip(), flags=re.MULTILINE)
st.session_state.vs_code = clean_code
if not user.get("is_guest"):
save_creation(user["id"], "code", vs_prompt, clean_code.encode("utf-8"), "html")
st.rerun()
ed_col, prev_col = st.columns(2)
with ed_col:
st.subheader("📝 Code Editor")
edited_code = st.text_area("Code", value=st.session_state.vs_code, height=520, label_visibility="collapsed")
st.session_state.vs_code = edited_code
st.download_button("⬇️ Download HTML File", data=edited_code, file_name="nextgen_visual_studio.html", mime="text/html", use_container_width=True)
with prev_col:
st.subheader("👁️ Live Preview")
components.html(st.session_state.vs_code, height=520, scrolling=True)

============================================================


WORKSPACE 3: SEPARATE EDITING STUDIO (DESIGN, IMAGE & TEXT)


============================================================

elif workspace == "🎨 Editing Studio (Design & Media)":
st.markdown("""

🎨 NEXTGEN Editing & Design Studio
AI Image Generator (Flux) • Photo Filter & Crop Studio • AI Script & Content Rewriter

""", unsafe_allow_html=True)
tab_gen, tab_photo, tab_text, tab_saved = st.tabs([
"🖼️ AI Image Generator",
"🎛️ Photo Filter & Edit Studio",
"✍️ AI Copy & Script Studio",
"📁 Saved Creations"
])
with tab_gen:
img_prompt = st.text_input("Image Prompt likhein:", placeholder="A futuristic neon city in India at night, ultra detailed, 8k...")
if st.button("✨ Generate Image", type="primary"):
if not (CF_ACCOUNT and CF_TOKEN):
st.error("Image generation ke liye .env mein CLOUDFLARE_ACCOUNT_ID aur CLOUDFLARE_API_TOKEN daalein.")
elif img_prompt:
with st.spinner("Generating AI artwork..."):
try:
r = requests.post(
f"cloudflare.com{CF_ACCOUNT}/ai/run/{IMAGE_MODEL}",
headers={"Authorization": f"Bearer {CF_TOKEN}"},
json={"prompt": img_prompt},
timeout=60
)
if r.status_code == 200:
st.image(r.content, caption=img_prompt, use_container_width=True)
if not user.get("is_guest"):
save_creation(user["id"], "image", img_prompt, r.content, "png")
st.download_button("⬇️ Download PNG", data=r.content, file_name="nextgen_image.png", mime="image/png")
else:
st.error(f"API Error: {r.text}")
except Exception as e:
st.error(f"Error: {e}")
with tab_photo:
up_img = st.file_uploader("Photo Upload karein (JPG/PNG)", type=["png", "jpg", "jpeg"])
if up_img:
img = Image.open(up_img)
c_ctrl, c_view = st.columns([1, 1.5])
with c_ctrl:
bright = st.slider("Brightness", 0.2, 2.0, 1.0)
contrast = st.slider("Contrast", 0.2, 2.0, 1.0)
sat = st.slider("Color Saturation", 0.0, 2.5, 1.0)
sharp = st.slider("Sharpness", 0.0, 3.0, 1.0)
blur = st.checkbox("Soft Blur")
bw = st.checkbox("Black & White")
rot = st.selectbox("Rotate Angle", [0, 90, 180, 270])
out_img = ImageEnhance.Brightness(img).enhance(bright)
out_img = ImageEnhance.Contrast(out_img).enhance(contrast)
out_img = ImageEnhance.Color(out_img).enhance(sat)
out_img = ImageEnhance.Sharpness(out_img).enhance(sharp)
if blur:
out_img = out_img.filter(ImageFilter.GaussianBlur(2))
if bw:
out_img = out_img.convert("L").convert("RGB")
if rot != 0:
out_img = out_img.rotate(rot, expand=True)
with c_view:
st.image(out_img, caption="Edited Preview", use_container_width=True)
buf = io.BytesIO()
out_img.save(buf, format="PNG")
st.download_button("⬇️ Download Edited Photo", data=buf.getvalue(), file_name="edited_nextgen.png", mime="image/png", use_container_width=True)
with tab_text:
src_text = st.text_area("Apna text, YouTube script, ya essay paste karein:", height=200)
mode = st.selectbox("Editing Style:", [
"Professional & Grammar Polish",
"Hinglish se Fluent English",
"Engaging YouTube Video Script",
"Short & Crisp Summary"
])
if st.button("🪄 Magic Rewrite", type="primary") and src_text:
with st.spinner("Editing text..."):
edited_out = generate_ai_response([{"role": "user", "content": f"Style: {mode}\n\nText:\n{src_text}"}], provider=ai_provider)
st.text_area("Edited Result:", value=edited_out, height=220)
with tab_saved:
if user.get("is_guest"):
st.info("Guest mode mein creations save nahi hoti hain. Account banakar login karein.")
else:
items = list_creations(user["id"])
if not items:
st.info("Abhi tak koi image ya code save nahi hua hai.")
for cid, kind, title, fpath, created in items:
p = Path(fpath)
if p.exists():
with st.expander(f"[{kind.upper()}] {title} — {created[:10]}"):
if kind == "image":
st.image(str(p), width=350)
st.download_button("⬇️ Download File", data=p.read_bytes(), file_name=p.name, key=f"dl_cr_{cid}")

