import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox, simpledialog

try:
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False

DB_FILE = "mindbridge.db"
KEY_FILE = ".mb.key"
MAX_FAILED_LOGINS = 5
PBKDF2_ROUNDS = 100000
CRYPTO_MISSING_MESSAGE = "Encryption support is not installed.\nRun: pip install cryptography"

ROOMS = ["Exam Stress & Burnout", "Loneliness & Homesickness", "General Check-In"]

CRISIS_TERMS = [
    "hopeless", "worthless", "end my life", "ending my life", "want to die", "wanna die",
    "suicide", "suicidal", "self-harm", "self harm", "hurt myself", "kill myself",
    "can't go on", "cant go on", "end it all", "better off dead",
    "magpakamatay", "gusto ko nang mamatay", "ayoko na mabuhay",
]

ADJECTIVES = ["Calm", "Steady", "Quiet", "Bright", "Gentle", "Brave", "Clear", "Kind"]
NOUNS = ["Harbor", "Lantern", "Cedar", "River", "Horizon", "Meadow", "Spark", "Pine"]

HOTLINES = [
    "CIT-U College Guidance Center | guidance@cit.edu | +63 32 411-2000 loc 132 | Mon-Fri 8-12 & 1:30-5, Sat mornings",
    "NCMH Crisis Hotline | 1553 | 0917-899-8727 (verify) | 24/7",
    "Hopeline Philippines | (02) 8804-4673 | 0917-558-4673 (verify) | 24/7",
]

BG = "#f4f7f6"
CARD = "#ffffff"
ACCENT = "#2f7d6d"
ACCENT_DARK = "#235e52"
TEXT = "#1f2d2a"
MUTED = "#6b7b77"
DANGER = "#b3392f"
BORDER = "#dbe4e1"


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def has_crisis_term(text):
    lower = (text or "").lower()
    return any(term in lower for term in CRISIS_TERMS)


class Crypto:
    enc_key = b""
    mac_key = b""

    @classmethod
    def init(cls):
        if not CRYPTO_AVAILABLE:
            return
        if os.path.exists(KEY_FILE):
            with open(KEY_FILE, "r") as f:
                material = base64.b64decode(f.read().strip())
        else:
            material = secrets.token_bytes(64)
            with open(KEY_FILE, "w") as f:
                f.write(base64.b64encode(material).decode())
        cls.enc_key, cls.mac_key = material[:32], material[32:64]

    @staticmethod
    def hash_password(password):
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS, 32)
        return base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()

    @staticmethod
    def verify_password(password, stored):
        parts = stored.split("$")
        if len(parts) != 2:
            return False
        try:
            salt = base64.b64decode(parts[0])
            expected = base64.b64decode(parts[1])
        except ValueError:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS, len(expected))
        return hmac.compare_digest(actual, expected)

    @classmethod
    def encrypt(cls, plain):
        if not CRYPTO_AVAILABLE:
            raise RuntimeError(CRYPTO_MISSING_MESSAGE)
        iv = secrets.token_bytes(16)
        padder = padding.PKCS7(128).padder()
        data = padder.update(plain.encode()) + padder.finalize()
        encryptor = Cipher(algorithms.AES(cls.enc_key), modes.CBC(iv)).encryptor()
        cipher = encryptor.update(data) + encryptor.finalize()
        tag = hmac.new(cls.mac_key, iv + cipher, hashlib.sha256).digest()
        return base64.b64encode(iv + tag + cipher).decode()

    @classmethod
    def decrypt(cls, stored):
        if not stored:
            return ""
        if not CRYPTO_AVAILABLE:
            return "[encryption unavailable]"
        try:
            packed = base64.b64decode(stored)
            iv, tag, cipher = packed[:16], packed[16:48], packed[48:]
            expected = hmac.new(cls.mac_key, iv + cipher, hashlib.sha256).digest()
            if not hmac.compare_digest(expected, tag):
                return "[tampered]"
            decryptor = Cipher(algorithms.AES(cls.enc_key), modes.CBC(iv)).decryptor()
            data = decryptor.update(cipher) + decryptor.finalize()
            unpadder = padding.PKCS7(128).unpadder()
            return (unpadder.update(data) + unpadder.finalize()).decode()
        except Exception:
            return "[unreadable]"


class Database:
    SCHEMA = """
    CREATE TABLE IF NOT EXISTS accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        login_id TEXT NOT NULL UNIQUE COLLATE NOCASE,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('student', 'counselor', 'admin')),
        alias TEXT UNIQUE
    );
    CREATE TABLE IF NOT EXISTS moods (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL REFERENCES accounts(id),
        score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
        note TEXT NOT NULL DEFAULT '',
        crisis INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS slots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        counselor_id INTEGER NOT NULL REFERENCES accounts(id),
        label TEXT NOT NULL,
        booked INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL REFERENCES accounts(id),
        slot_id INTEGER NOT NULL REFERENCES slots(id),
        reason TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'cancelled', 'completed')),
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor_id INTEGER NOT NULL,
        event TEXT NOT NULL,
        target TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        room TEXT NOT NULL,
        alias TEXT NOT NULL,
        body TEXT NOT NULL,
        flagged INTEGER NOT NULL DEFAULT 0,
        reason TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'visible' CHECK (state IN ('visible', 'hidden', 'dismissed')),
        created_at TEXT NOT NULL
    );
    """

    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(self.SCHEMA)
        self.conn.commit()

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def run(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def scalar(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return row[0] if row else None

    def seed(self):
        if self.scalar("SELECT COUNT(*) FROM accounts"):
            return
        password_hash = Crypto.hash_password("pass123")
        accounts = [
            ("18-3374-28", "Synthetic Student 1", "student1@cit.edu", "student", "Calm-Harbor-412"),
            ("21-0589-617", "Synthetic Student 2", "student2@cit.edu", "student", "Steady-Cedar-809"),
            ("GC-001", "Guidance Counselor", "counselor1@cit.edu", "counselor", None),
            ("GC-ADMIN-01", "Guidance Admin", "admin1@cit.edu", "admin", None),
        ]
        slots = ["Mon 09:00 AM - 09:45 AM", "Mon 10:00 AM - 10:45 AM", "Tue 02:00 PM - 02:45 PM",
                 "Wed 09:00 AM - 09:45 AM", "Sat 09:00 AM - 09:45 AM"]
        with self.conn:
            for login_id, name, email, role, alias in accounts:
                self.conn.execute(
                    "INSERT INTO accounts (login_id, full_name, email, password_hash, role, alias) VALUES (?, ?, ?, ?, ?, ?)",
                    (login_id, name, email, password_hash, role, alias))
            counselor_id = self.scalar("SELECT id FROM accounts WHERE login_id = 'GC-001'")
            for label in slots:
                self.conn.execute("INSERT INTO slots (counselor_id, label) VALUES (?, ?)", (counselor_id, label))
            self.conn.execute(
                "INSERT INTO messages (room, alias, body, created_at) VALUES (?, ?, ?, ?)",
                (ROOMS[0], "Calm-Harbor-412", "Midterms week is heavy, short breaks help.", now()))
            self.conn.execute(
                "INSERT INTO messages (room, alias, body, created_at) VALUES (?, ?, ?, ?)",
                (ROOMS[2], "Steady-Cedar-809", "Checking in for the week.", now()))


class MindBridgeService:
    def __init__(self, db_path=DB_FILE):
        Crypto.init()
        self.db = Database(db_path)
        self.db.seed()
        self.me = None
        self.failed_logins = {}
        self.last_post = 0.0

    def log(self, actor_id, event, target="", detail=""):
        self.db.run("INSERT INTO audit (actor_id, event, target, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                    (actor_id, event, target, detail, now()))

    def new_alias(self):
        for _ in range(200):
            candidate = "%s-%s-%d" % (secrets.choice(ADJECTIVES), secrets.choice(NOUNS), 100 + secrets.randbelow(900))
            if not self.db.one("SELECT 1 FROM accounts WHERE alias = ?", (candidate,)):
                return candidate
        return "Peer-%d" % (10000 + secrets.randbelow(90000))

    def login(self, staff, login_id, password):
        key = login_id.lower()
        fails = self.failed_logins.get(key, 0)
        if fails >= MAX_FAILED_LOGINS:
            return False, "Too many failed attempts. Restart the program to try again."
        role_clause = "role != 'student'" if staff else "role = 'student'"
        row = self.db.one("SELECT * FROM accounts WHERE login_id = ? AND " + role_clause, (login_id,))
        if row is None or not Crypto.verify_password(password, row["password_hash"]):
            self.failed_logins[key] = fails + 1
            self.log(0, "LOGIN_FAILED", login_id)
            return False, "Invalid ID or password."
        self.failed_logins.pop(key, None)
        if row["role"] == "student" and not row["alias"]:
            self.db.run("UPDATE accounts SET alias = ? WHERE id = ?", (self.new_alias(), row["id"]))
            row = self.db.one("SELECT * FROM accounts WHERE id = ?", (row["id"],))
        self.me = row
        self.log(row["id"], "LOGIN", row["login_id"], row["role"])
        return True, "Welcome, %s (%s)" % (row["full_name"], row["role"])

    def register(self, login_id, name, email, password):
        email = email.lower()
        if not login_id or not name or not email:
            return False, "All fields are required."
        if len(password) < 8:
            return False, "Password must be at least 8 characters."
        if self.db.one("SELECT 1 FROM accounts WHERE login_id = ?", (login_id,)):
            return False, "That ID is already registered."
        if self.db.one("SELECT 1 FROM accounts WHERE email = ?", (email,)):
            return False, "That email is already registered."
        alias = self.new_alias()
        cur = self.db.run(
            "INSERT INTO accounts (login_id, full_name, email, password_hash, role, alias) VALUES (?, ?, ?, ?, 'student', ?)",
            (login_id, name, email, Crypto.hash_password(password), alias))
        self.me = self.db.one("SELECT * FROM accounts WHERE id = ?", (cur.lastrowid,))
        self.log(self.me["id"], "REGISTER", alias, "Student " + login_id)
        return True, "Registered. Your anonymous chat alias is: " + alias

    def logout(self):
        if self.me:
            self.log(self.me["id"], "LOGOUT", self.me["login_id"])
        self.me = None

    def log_mood(self, score, note):
        note = note.strip()
        if score < 1 or score > 5:
            return False, "Score must be 1 to 5.", False
        if len(note) > 500:
            return False, "Notes are limited to 500 characters.", False
        if note and not CRYPTO_AVAILABLE:
            return False, CRYPTO_MISSING_MESSAGE, False
        crisis = score <= 2 or has_crisis_term(note)
        self.db.run("INSERT INTO moods (student_id, score, note, crisis, created_at) VALUES (?, ?, ?, ?, ?)",
                    (self.me["id"], score, Crypto.encrypt(note) if note else "", int(crisis), now()))
        return True, "Mood saved.", crisis

    def mood_history(self):
        rows = self.db.query("SELECT * FROM moods WHERE student_id = ? ORDER BY id DESC LIMIT 14", (self.me["id"],))
        return [(r["created_at"], r["score"], Crypto.decrypt(r["note"])) for r in rows]

    def active_booking_count(self):
        return self.db.scalar("SELECT COUNT(*) FROM bookings WHERE student_id = ? AND status = 'booked'",
                              (self.me["id"],))

    def open_slots(self):
        rows = self.db.query(
            "SELECT s.id, s.label, COALESCE(a.full_name, 'Counselor') AS who "
            "FROM slots s LEFT JOIN accounts a ON a.id = s.counselor_id WHERE s.booked = 0 ORDER BY s.id")
        return [(r["id"], r["label"], r["who"]) for r in rows]

    def book(self, slot_id, reason):
        reason = reason.strip()
        if self.active_booking_count() >= 2:
            return False, "You already have 2 upcoming appointments. Cancel one first."
        if len(reason) < 3 or len(reason) > 300:
            return False, "Please give a reason of 3-300 characters."
        if not CRYPTO_AVAILABLE:
            return False, CRYPTO_MISSING_MESSAGE
        slot = self.db.one("SELECT * FROM slots WHERE id = ? AND booked = 0", (slot_id,))
        if slot is None:
            return False, "That slot is not available."
        with self.db.conn:
            self.db.conn.execute("UPDATE slots SET booked = 1 WHERE id = ?", (slot_id,))
            cur = self.db.conn.execute(
                "INSERT INTO bookings (student_id, slot_id, reason, status, created_at) VALUES (?, ?, ?, 'booked', ?)",
                (self.me["id"], slot_id, Crypto.encrypt(reason), now()))
        self.log(self.me["id"], "BOOK", "booking:%d" % cur.lastrowid, "slot:%d" % slot_id)
        return True, "Appointment booked: " + slot["label"]

    def my_bookings(self):
        rows = self.db.query(
            "SELECT b.id, COALESCE(s.label, 'slot ' || b.slot_id) AS label, b.status, b.reason "
            "FROM bookings b LEFT JOIN slots s ON s.id = b.slot_id WHERE b.student_id = ? ORDER BY b.id DESC",
            (self.me["id"],))
        return [(r["id"], r["label"], r["status"], Crypto.decrypt(r["reason"])) for r in rows]

    def cancel_booking(self, booking_id):
        row = self.db.one("SELECT * FROM bookings WHERE id = ? AND student_id = ? AND status = 'booked'",
                          (booking_id, self.me["id"]))
        if row is None:
            return False, "That appointment cannot be cancelled."
        with self.db.conn:
            self.db.conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
            self.db.conn.execute("UPDATE slots SET booked = 0 WHERE id = ?", (row["slot_id"],))
        self.log(self.me["id"], "CANCEL", "booking:%d" % booking_id)
        return True, "Appointment cancelled."

    def chat_messages(self, room):
        rows = self.db.query(
            "SELECT id, alias, body FROM messages WHERE room = ? AND state != 'hidden' ORDER BY id DESC LIMIT 15",
            (room,))
        return [(r["id"], r["alias"], r["body"]) for r in reversed(rows)]

    def post_message(self, room, text):
        text = text.strip()
        if not text:
            return False, "Type a message first.", False
        if time.time() - self.last_post < 3:
            return False, "Please wait a few seconds between messages.", False
        if len(text) > 500:
            return False, "Messages are limited to 500 characters.", False
        flagged = has_crisis_term(text)
        self.db.run(
            "INSERT INTO messages (room, alias, body, flagged, reason, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (room, self.me["alias"], text, int(flagged), "Crisis keyword" if flagged else "", now()))
        self.last_post = time.time()
        return True, "Posted.", flagged

    def report_message(self, message_id):
        row = self.db.one("SELECT * FROM messages WHERE id = ? AND state = 'visible'", (message_id,))
        if row is None:
            return False, "Message not found."
        reason = row["reason"]
        if not reason:
            reason = "Peer report"
        elif "Peer report" not in reason:
            reason += "; Peer report"
        self.db.run("UPDATE messages SET flagged = 1, reason = ? WHERE id = ?", (reason, message_id))
        return True, "Reported. A counselor will review it."

    def stats(self):
        booked = self.db.scalar("SELECT COUNT(*) FROM bookings WHERE status = 'booked'")
        open_slots = self.db.scalar("SELECT COUNT(*) FROM slots WHERE booked = 0")
        flags = self.db.scalar("SELECT COUNT(*) FROM messages WHERE flagged = 1 AND state = 'visible'")
        return booked, open_slots, flags

    def queue(self):
        rows = self.db.query(
            "SELECT b.id, COALESCE(s.label, 'slot ' || b.slot_id) AS label, "
            "COALESCE(a.login_id || ' ' || a.full_name, 'student ' || b.student_id) AS who, b.status, b.reason "
            "FROM bookings b LEFT JOIN slots s ON s.id = b.slot_id LEFT JOIN accounts a ON a.id = b.student_id "
            "ORDER BY CASE b.status WHEN 'booked' THEN 0 ELSE 1 END, b.id DESC")
        return [(r["id"], r["label"], r["who"], r["status"], Crypto.decrypt(r["reason"])) for r in rows]

    def complete_booking(self, booking_id):
        row = self.db.one("SELECT 1 FROM bookings WHERE id = ? AND status = 'booked'", (booking_id,))
        if row is None:
            return False, "Only booked appointments can be completed."
        self.db.run("UPDATE bookings SET status = 'completed' WHERE id = ?", (booking_id,))
        self.log(self.me["id"], "COMPLETE", "booking:%d" % booking_id)
        return True, "Marked completed."

    def all_slots(self):
        rows = self.db.query(
            "SELECT s.id, s.label, COALESCE(a.full_name, 'Counselor') AS who, s.booked "
            "FROM slots s LEFT JOIN accounts a ON a.id = s.counselor_id ORDER BY s.id")
        return [(r["id"], r["label"], r["who"], "Booked" if r["booked"] else "Open") for r in rows]

    def add_slot(self, label):
        label = label.strip()
        if len(label) < 3:
            return False, "Enter a slot label, e.g. Thu 10:00 AM - 10:45 AM."
        self.db.run("INSERT INTO slots (counselor_id, label) VALUES (?, ?)", (self.me["id"], label))
        return True, "Slot added."

    def flagged(self):
        rows = self.db.query(
            "SELECT id, room, alias, body, reason FROM messages WHERE flagged = 1 AND state = 'visible' ORDER BY id DESC")
        return [(r["id"], r["room"], r["alias"], r["body"], r["reason"]) for r in rows]

    def moderate(self, message_id, action):
        row = self.db.one("SELECT 1 FROM messages WHERE id = ? AND flagged = 1", (message_id,))
        if row is None:
            return False, "Flagged message not found."
        state = "hidden" if action == "hide" else "dismissed"
        self.db.run("UPDATE messages SET state = ? WHERE id = ?", (state, message_id))
        self.log(self.me["id"], "FLAG_" + action.upper(), "message:%d" % message_id)
        return True, "Message " + state + "."

    def reveal(self, message_id, reason):
        reason = reason.strip()
        if len(reason) < 10:
            return False, "Reveal cancelled: a reason of at least 10 characters is required."
        message = self.db.one("SELECT * FROM messages WHERE id = ? AND flagged = 1", (message_id,))
        if message is None:
            return False, "Flagged message not found."
        student = self.db.one("SELECT * FROM accounts WHERE role = 'student' AND alias = ?", (message["alias"],))
        self.log(self.me["id"], "ALIAS_REVEAL", "message:%d alias:%s" % (message_id, message["alias"]), reason)
        if student is None:
            return False, "No account matches that alias."
        return True, "%s = %s | %s | %s" % (message["alias"], student["login_id"], student["full_name"], student["email"])

    def audit(self):
        rows = self.db.query("SELECT * FROM audit ORDER BY id DESC LIMIT 25")
        return [(r["created_at"], r["event"], r["target"], r["detail"]) for r in rows]

    def students(self):
        rows = self.db.query("SELECT login_id, full_name, email FROM accounts WHERE role = 'student' ORDER BY id")
        return [(r["login_id"], r["full_name"], r["email"]) for r in rows]

    def create_counselor(self, login_id, name, email, password):
        if self.me["role"] != "admin":
            return False, "Only admins can create counselor accounts."
        if not login_id or not name or len(password) < 8:
            return False, "ID, name and a password of 8+ characters are required."
        if self.db.one("SELECT 1 FROM accounts WHERE login_id = ?", (login_id,)):
            return False, "That ID already exists."
        if email and self.db.one("SELECT 1 FROM accounts WHERE email = ?", (email.lower(),)):
            return False, "That email is already registered."
        cur = self.db.run(
            "INSERT INTO accounts (login_id, full_name, email, password_hash, role) VALUES (?, ?, ?, ?, 'counselor')",
            (login_id, name, email.lower() or login_id.lower() + "@staff.local", Crypto.hash_password(password)))
        self.log(self.me["id"], "COUNSELOR_CREATE", "account:%d" % cur.lastrowid, login_id)
        return True, "Counselor account created."


def make_tree(parent, columns, widths, height=10):
    wrap = ttk.Frame(parent)
    tree = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings", height=height, selectmode="browse")
    for (cid, head), width in zip(columns, widths):
        tree.heading(cid, text=head)
        tree.column(cid, width=width, anchor="w", stretch=True)
    scrollbar = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    return wrap, tree


def fill_tree(tree, rows):
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=row)


def selected_value(tree, index=0):
    selection = tree.selection()
    if not selection:
        return None
    return tree.item(selection[0], "values")[index]


def notify(ok, title, message, parent):
    (messagebox.showinfo if ok else messagebox.showerror)(title, message, parent=parent)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.svc = MindBridgeService()
        self.title("MindBridge Portal")
        self.geometry("960x640")
        self.minsize(820, 560)
        self.configure(bg=BG)
        self.apply_style()

        self.header = tk.Frame(self, bg=ACCENT, height=56)
        self.header.pack(fill="x")
        tk.Label(self.header, text="MindBridge", bg=ACCENT, fg="white",
                 font=("Segoe UI", 18, "bold")).pack(side="left", padx=18, pady=10)
        self.user_label = tk.Label(self.header, text="", bg=ACCENT, fg="white", font=("Segoe UI", 10))
        self.logout_btn = tk.Button(self.header, text="Logout", command=self.logout, bg="white", fg=ACCENT,
                                    relief="flat", padx=12, font=("Segoe UI", 10, "bold"), cursor="hand2")

        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.show_role()
        if not CRYPTO_AVAILABLE:
            self.after(300, lambda: messagebox.showwarning(
                "Encryption unavailable",
                CRYPTO_MISSING_MESSAGE + "\n\nMood notes and appointment reasons are disabled until it is installed.",
                parent=self))

    def apply_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("H1.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 16, "bold"))
        style.configure("TButton", font=("Segoe UI", 10), padding=6)
        style.configure("Accent.TButton", background=ACCENT, foreground="white", font=("Segoe UI", 10, "bold"),
                        padding=8)
        style.map("Accent.TButton", background=[("active", ACCENT_DARK)])
        style.configure("Danger.TButton", foreground=DANGER, font=("Segoe UI", 10, "bold"), padding=6)
        style.configure("TNotebook", background=BG)
        style.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 10))
        style.configure("Treeview", rowheight=26, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.configure("TRadiobutton", background=CARD, font=("Segoe UI", 10))

    def clear(self):
        for widget in self.body.winfo_children():
            widget.destroy()

    def set_user_header(self, text=None):
        if text:
            self.user_label.configure(text=text)
            self.user_label.pack(side="right", padx=(0, 18))
            self.logout_btn.pack(side="right", padx=8)
        else:
            self.user_label.pack_forget()
            self.logout_btn.pack_forget()

    def card(self):
        outer = tk.Frame(self.body, bg=BG)
        outer.pack(expand=True)
        card = tk.Frame(outer, bg=CARD, padx=32, pady=28, highlightthickness=1, highlightbackground=BORDER)
        card.pack()
        return card

    def field(self, parent, label, show=None):
        tk.Label(parent, text=label, bg=CARD, fg=MUTED, anchor="w").pack(fill="x", pady=(8, 2))
        entry = ttk.Entry(parent, width=36, show=show or "")
        entry.pack(fill="x")
        return entry

    def show_role(self):
        self.clear()
        self.set_user_header(None)
        card = self.card()
        tk.Label(card, text="Who are you?", bg=CARD, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(pady=(0, 4))
        tk.Label(card, text="Choose how you want to sign in.", bg=CARD, fg=MUTED).pack(pady=(0, 18))
        ttk.Button(card, text="Student / Patient", style="Accent.TButton", width=34,
                   command=self.show_student_auth).pack(pady=6)
        ttk.Button(card, text="Guidance Counselor / Admin", style="Accent.TButton", width=34,
                   command=lambda: self.show_login(True)).pack(pady=6)
        ttk.Button(card, text="Exit", width=34, command=self.destroy).pack(pady=(14, 0))

    def show_student_auth(self):
        self.clear()
        card = self.card()
        tk.Label(card, text="Student / Patient", bg=CARD, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(pady=(0, 16))
        ttk.Button(card, text="Login", style="Accent.TButton", width=30,
                   command=lambda: self.show_login(False)).pack(pady=6)
        ttk.Button(card, text="Register", width=30, command=self.show_register).pack(pady=6)
        ttk.Button(card, text="Back", width=30, command=self.show_role).pack(pady=(14, 0))

    def show_login(self, staff):
        self.clear()
        card = self.card()
        title = "Guidance Staff Login" if staff else "Student Login"
        tk.Label(card, text=title, bg=CARD, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(pady=(0, 6))
        if staff:
            tk.Label(card, text="Counselors and admins sign in here.", bg=CARD, fg=MUTED).pack()
        id_entry = self.field(card, "Staff ID" if staff else "Student ID")
        pw_entry = self.field(card, "Password", show="*")
        id_entry.focus_set()

        def submit(event=None):
            ok, message = self.svc.login(staff, id_entry.get().strip(), pw_entry.get().strip())
            if not ok:
                messagebox.showerror("Access denied", message, parent=self)
                pw_entry.delete(0, "end")
                return
            self.after_auth()

        pw_entry.bind("<Return>", submit)
        id_entry.bind("<Return>", lambda event: pw_entry.focus_set())
        ttk.Button(card, text="Login", style="Accent.TButton", command=submit).pack(fill="x", pady=(18, 6))
        ttk.Button(card, text="Back", command=self.show_role if staff else self.show_student_auth).pack(fill="x")

    def show_register(self):
        self.clear()
        card = self.card()
        tk.Label(card, text="Student Registration", bg=CARD, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(pady=(0, 6))
        id_entry = self.field(card, "Student ID")
        name_entry = self.field(card, "Full name")
        email_entry = self.field(card, "Email")
        pw_entry = self.field(card, "Password (min 8 characters)", show="*")

        def submit():
            ok, message = self.svc.register(id_entry.get().strip(), name_entry.get().strip(),
                                            email_entry.get().strip(), pw_entry.get().strip())
            if not ok:
                messagebox.showerror("Registration", message, parent=self)
                return
            messagebox.showinfo("Registered", message, parent=self)
            self.after_auth()

        ttk.Button(card, text="Create account", style="Accent.TButton", command=submit).pack(fill="x", pady=(18, 6))
        ttk.Button(card, text="Back", command=self.show_student_auth).pack(fill="x")

    def after_auth(self):
        me = self.svc.me
        self.set_user_header("%s  |  %s" % (me["full_name"], me["role"].upper()))
        if me["role"] == "student":
            self.show_student_home()
        else:
            self.show_staff_home()

    def logout(self):
        self.svc.logout()
        self.show_role()

    def show_hotlines_popup(self, intro=None):
        text = (intro + "\n\n" if intro else "") + "\n".join(HOTLINES) + \
            "\n\nEmergency: 911. MindBridge is not a clinical or emergency service."
        messagebox.showwarning("Crisis & support resources", text, parent=self)

    def notebook(self, tabs):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=14, pady=14)
        refreshers = []
        for title, builder in tabs:
            frame = ttk.Frame(nb, padding=14)
            nb.add(frame, text=title)
            refreshers.append(builder(frame))

        def on_change(event=None):
            refresh = refreshers[nb.index(nb.select())]
            if refresh:
                refresh()

        nb.bind("<<NotebookTabChanged>>", on_change)
        on_change()
        return nb

    def show_student_home(self):
        self.clear()
        self.notebook([
            ("Log mood", self.tab_mood),
            ("Mood history", self.tab_history),
            ("Book appointment", self.tab_book),
            ("My appointments", self.tab_my_bookings),
            ("Peer chat", self.tab_chat),
            ("Hotlines", self.tab_hotlines),
        ])

    def tab_mood(self, frame):
        ttk.Label(frame, text="How are you feeling?", style="H1.TLabel").pack(anchor="w")
        ttk.Label(frame, text="1 = very low ... 5 = great. Notes are stored encrypted.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 10))
        score = tk.IntVar(value=3)
        row = ttk.Frame(frame, style="Card.TFrame", padding=10)
        row.pack(anchor="w")
        for value, label in enumerate(["1 Very low", "2 Low", "3 Okay", "4 Good", "5 Great"], start=1):
            ttk.Radiobutton(row, text=label, value=value, variable=score).pack(side="left", padx=8)
        ttk.Label(frame, text="Optional note (max 500 characters)").pack(anchor="w", pady=(14, 4))
        note = tk.Text(frame, height=6, width=70, font=("Segoe UI", 10), relief="solid", borderwidth=1)
        note.pack(anchor="w")

        def save():
            ok, message, crisis = self.svc.log_mood(score.get(), note.get("1.0", "end-1c"))
            if not ok:
                messagebox.showerror("Mood", message, parent=self)
                return
            note.delete("1.0", "end")
            score.set(3)
            if crisis:
                self.show_hotlines_popup("You are not alone. If things feel heavy, please reach out now.")
            else:
                messagebox.showinfo("Mood", message, parent=self)

        ttk.Button(frame, text="Save mood", style="Accent.TButton", command=save).pack(anchor="w", pady=14)
        return None

    def tab_history(self, frame):
        ttk.Label(frame, text="Recent moods (newest first)", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("at", "When"), ("score", "Score"), ("note", "Note")], [170, 80, 560])
        wrap.pack(fill="both", expand=True)
        average = ttk.Label(frame, text="", style="Muted.TLabel")
        average.pack(anchor="w", pady=(8, 0))

        def refresh():
            rows = self.svc.mood_history()
            fill_tree(tree, [(at, "%d/5" % score, note) for at, score, note in rows])
            average.configure(
                text="Average of shown entries: %.1f/5" % (sum(r[1] for r in rows) / len(rows))
                if rows else "No entries yet.")

        return refresh

    def tab_book(self, frame):
        ttk.Label(frame, text="Open appointment slots", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("id", "ID"), ("label", "Time"), ("who", "Counselor")],
                               [60, 320, 260], height=8)
        wrap.pack(fill="x")
        ttk.Label(frame, text="Reason for visit (3-300 characters)").pack(anchor="w", pady=(12, 4))
        reason = ttk.Entry(frame, width=80)
        reason.pack(anchor="w")
        info = ttk.Label(frame, text="", style="Muted.TLabel")
        info.pack(anchor="w", pady=(6, 0))

        def refresh():
            fill_tree(tree, self.svc.open_slots())
            info.configure(text="Active appointments: %d / 2" % self.svc.active_booking_count())

        def book():
            slot_id = selected_value(tree)
            if slot_id is None:
                messagebox.showinfo("Book", "Select a slot first.", parent=self)
                return
            ok, message = self.svc.book(int(slot_id), reason.get())
            notify(ok, "Book", message, self)
            if ok:
                reason.delete(0, "end")
            refresh()

        ttk.Button(frame, text="Book selected slot", style="Accent.TButton", command=book).pack(anchor="w", pady=12)
        return refresh

    def tab_my_bookings(self, frame):
        ttk.Label(frame, text="My appointments", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("id", "#"), ("label", "Time"), ("status", "Status"), ("reason", "Reason")],
                               [50, 220, 100, 400])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.my_bookings())

        def cancel():
            booking_id = selected_value(tree)
            if booking_id is None:
                messagebox.showinfo("Cancel", "Select an appointment first.", parent=self)
                return
            if not messagebox.askyesno("Cancel", "Cancel appointment #%s?" % booking_id, parent=self):
                return
            ok, message = self.svc.cancel_booking(int(booking_id))
            notify(ok, "Cancel", message, self)
            refresh()

        ttk.Button(frame, text="Cancel selected", style="Danger.TButton", command=cancel).pack(anchor="w", pady=10)
        return refresh

    def tab_chat(self, frame):
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text="Anonymous peer chat", style="H1.TLabel").pack(side="left")
        room = tk.StringVar(value=ROOMS[0])
        combo = ttk.Combobox(top, textvariable=room, values=ROOMS, state="readonly", width=30)
        combo.pack(side="right")
        ttk.Label(frame, text="You appear as: %s" % self.svc.me["alias"],
                  style="Muted.TLabel").pack(anchor="w", pady=(4, 8))
        wrap, tree = make_tree(frame, [("id", "#"), ("alias", "Alias"), ("body", "Message")], [50, 180, 560])
        wrap.pack(fill="both", expand=True)
        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=(10, 0))
        entry = ttk.Entry(bar)
        entry.pack(side="left", fill="x", expand=True)

        def refresh(event=None):
            fill_tree(tree, self.svc.chat_messages(room.get()))
            children = tree.get_children()
            if children:
                tree.see(children[-1])

        def send(event=None):
            ok, message, crisis = self.svc.post_message(room.get(), entry.get())
            if not ok:
                messagebox.showinfo("Chat", message, parent=self)
                return
            entry.delete(0, "end")
            refresh()
            if crisis:
                self.show_hotlines_popup("If you are struggling, please reach out now.")

        def report():
            message_id = selected_value(tree)
            if message_id is None:
                messagebox.showinfo("Report", "Select a message to report.", parent=self)
                return
            if messagebox.askyesno("Report", "Report message #%s to a counselor?" % message_id, parent=self):
                ok, message = self.svc.report_message(int(message_id))
                notify(ok, "Report", message, self)

        entry.bind("<Return>", send)
        combo.bind("<<ComboboxSelected>>", refresh)
        ttk.Button(bar, text="Send", style="Accent.TButton", command=send).pack(side="left", padx=6)
        ttk.Button(bar, text="Report selected", command=report).pack(side="left")
        ttk.Button(bar, text="Refresh", command=refresh).pack(side="left", padx=6)
        return refresh

    def tab_hotlines(self, frame):
        ttk.Label(frame, text="Crisis & support resources", style="H1.TLabel").pack(anchor="w", pady=(0, 10))
        for line in HOTLINES:
            box = tk.Frame(frame, bg=CARD, padx=14, pady=10, highlightthickness=1, highlightbackground=BORDER)
            box.pack(fill="x", pady=5)
            tk.Label(box, text=line, bg=CARD, fg=TEXT, anchor="w", justify="left", wraplength=800).pack(fill="x")
        ttk.Label(frame, text="Emergency: 911. MindBridge is not a clinical or emergency service.",
                  style="Muted.TLabel").pack(anchor="w", pady=10)
        return None

    def show_staff_home(self):
        self.clear()
        tabs = [
            ("Appointments", self.tab_queue),
            ("Availability", self.tab_slots),
            ("Flagged chats", self.tab_flags),
            ("Audit log", self.tab_audit),
            ("Students", self.tab_students),
        ]
        if self.svc.me["role"] == "admin":
            tabs.append(("Create counselor", self.tab_create_counselor))
        self.notebook(tabs)

    def tab_queue(self, frame):
        ttk.Label(frame, text="Appointment queue", style="H1.TLabel").pack(anchor="w")
        stats = ttk.Label(frame, text="", style="Muted.TLabel")
        stats.pack(anchor="w", pady=(0, 6))
        wrap, tree = make_tree(
            frame, [("id", "#"), ("label", "Time"), ("who", "Student"), ("status", "Status"), ("reason", "Reason")],
            [50, 190, 210, 90, 260])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.queue())
            booked, open_slots, flags = self.svc.stats()
            stats.configure(text="%d booked  |  %d open slots  |  %d flagged chats" % (booked, open_slots, flags))

        def complete():
            booking_id = selected_value(tree)
            if booking_id is None:
                messagebox.showinfo("Appointments", "Select an appointment first.", parent=self)
                return
            ok, message = self.svc.complete_booking(int(booking_id))
            notify(ok, "Appointments", message, self)
            refresh()

        ttk.Button(frame, text="Mark selected completed", style="Accent.TButton",
                   command=complete).pack(anchor="w", pady=10)
        return refresh

    def tab_slots(self, frame):
        ttk.Label(frame, text="Availability slots", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("id", "ID"), ("label", "Time"), ("who", "Counselor"), ("state", "State")],
                               [60, 300, 220, 100], height=9)
        wrap.pack(fill="both", expand=True)
        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=10)
        ttk.Label(bar, text="New slot:").pack(side="left")
        entry = ttk.Entry(bar, width=40)
        entry.pack(side="left", padx=8)
        entry.insert(0, "Thu 10:00 AM - 10:45 AM")

        def refresh():
            fill_tree(tree, self.svc.all_slots())

        def add():
            ok, message = self.svc.add_slot(entry.get())
            notify(ok, "Availability", message, self)
            refresh()

        ttk.Button(bar, text="Add slot", style="Accent.TButton", command=add).pack(side="left")
        return refresh

    def tab_flags(self, frame):
        ttk.Label(frame, text="Flagged peer-chat messages", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(
            frame, [("id", "#"), ("room", "Room"), ("alias", "Alias"), ("body", "Message"), ("reason", "Reason")],
            [50, 170, 150, 300, 130])
        wrap.pack(fill="both", expand=True)
        result = ttk.Label(frame, text="", style="Muted.TLabel")
        result.pack(anchor="w", pady=(6, 0))

        def refresh():
            fill_tree(tree, self.svc.flagged())

        def moderate(action):
            message_id = selected_value(tree)
            if message_id is None:
                messagebox.showinfo("Flagged", "Select a message first.", parent=self)
                return
            ok, message = self.svc.moderate(int(message_id), action)
            result.configure(text=message)
            refresh()

        def reveal():
            message_id = selected_value(tree)
            if message_id is None:
                messagebox.showinfo("Flagged", "Select a message first.", parent=self)
                return
            reason = simpledialog.askstring("Welfare check", "Reason for welfare check (min 10 characters):",
                                            parent=self)
            if reason is None:
                return
            if len(reason.strip()) < 10:
                messagebox.showerror("Reveal cancelled", "A reason of at least 10 characters is required.",
                                     parent=self)
                return
            if not messagebox.askyesno("Confirm", "This reveal is permanently recorded in the audit log.\n"
                                       "Confirm this is a welfare check?", parent=self):
                return
            ok, message = self.svc.reveal(int(message_id), reason)
            if ok:
                messagebox.showinfo("Audited reveal", message, parent=self)
            else:
                messagebox.showerror("Reveal", message, parent=self)

        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=8)
        ttk.Button(bar, text="Hide message", command=lambda: moderate("hide")).pack(side="left")
        ttk.Button(bar, text="Dismiss flag", command=lambda: moderate("dismiss")).pack(side="left", padx=8)
        ttk.Button(bar, text="Reveal student (audited)", style="Danger.TButton", command=reveal).pack(side="left")
        ttk.Button(bar, text="Refresh", command=refresh).pack(side="right")
        return refresh

    def tab_audit(self, frame):
        ttk.Label(frame, text="Audit log (latest 25)", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("at", "When"), ("event", "Event"), ("target", "Target"),
                                       ("detail", "Detail")], [160, 150, 260, 260])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.audit())

        return refresh

    def tab_students(self, frame):
        ttk.Label(frame, text="Registered students", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("id", "Student ID"), ("name", "Name"), ("email", "Email")], [160, 280, 320])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.students())

        return refresh

    def tab_create_counselor(self, frame):
        ttk.Label(frame, text="Create counselor account", style="H1.TLabel").pack(anchor="w", pady=(0, 10))
        entries = []
        for label, show in [("Staff ID", None), ("Full name", None), ("Email", None),
                            ("Temporary password (min 8)", "*")]:
            ttk.Label(frame, text=label).pack(anchor="w", pady=(6, 2))
            entry = ttk.Entry(frame, width=40, show=show or "")
            entry.pack(anchor="w")
            entries.append(entry)

        def create():
            ok, message = self.svc.create_counselor(*(e.get().strip() for e in entries))
            notify(ok, "Create counselor", message, self)
            if ok:
                for entry in entries:
                    entry.delete(0, "end")

        ttk.Button(frame, text="Create account", style="Accent.TButton", command=create).pack(anchor="w", pady=14)
        return None


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
