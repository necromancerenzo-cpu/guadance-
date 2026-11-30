import base64
import calendar
import hashlib
import hmac
import os
import random
import secrets
import sqlite3
import time
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import ttk, messagebox, simpledialog, font as tkfont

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

DEPARTMENTS = [
    "College of Engineering and Architecture",
    "College of Computer Studies",
    "College of Management, Business and Accountancy",
    "College of Arts, Sciences and Education",
    "College of Nursing and Allied Health Sciences",
]
GENERIC_COUNSELOR_NAME = "Guidance Counselor"
COUNSELOR_FIRST_NAMES = [
    "Angelica", "Katrina", "Jasmine", "Carmela", "Rhea", "Patricia", "Liza", "Bernadette", "Joanna", "Mariel",
    "Ramon", "Paolo", "Francis", "Joseph", "Daniel", "Gabriel", "Marcus", "Emmanuel", "Lorenzo", "Rafael",
]
COUNSELOR_LAST_NAMES = [
    "Reyes", "Santos", "Villanueva", "Fernandez", "Gonzales", "Navarro", "Bautista", "Mendoza", "Castillo",
    "Aquino", "Ramirez", "Dizon", "Salazar", "Tolentino", "Magalona", "Pascual", "Soriano", "Valdez",
]
BOOKING_WINDOW_DAYS = 60
SESSION_MINUTES = 45
CLINIC_START = 8 * 60
WEEKDAY_HOURS = 7
LUNCH_START = 12 * 60
LUNCH_END = 13 * 60
WEEKDAY_END = CLINIC_START + WEEKDAY_HOURS * 60 + (LUNCH_END - LUNCH_START)
SATURDAY_END = 11 * 60 + 30
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
DAYS = WEEKDAYS + ["Sat"]


def format_minutes(total):
    hour, minute = divmod(total, 60)
    suffix = "AM" if hour < 12 else "PM"
    return "%02d:%02d %s" % (hour % 12 or 12, minute, suffix)


def build_day_times(segments):
    times = []
    for start, end in segments:
        cursor = start
        while cursor + SESSION_MINUTES <= end:
            times.append("%s - %s" % (format_minutes(cursor), format_minutes(cursor + SESSION_MINUTES)))
            cursor += SESSION_MINUTES
    return times


DAY_TIMES = {day: build_day_times([(CLINIC_START, LUNCH_START), (LUNCH_END, WEEKDAY_END)]) for day in WEEKDAYS}
DAY_TIMES["Sat"] = build_day_times([(CLINIC_START, SATURDAY_END)])
HOURS_NOTE = "Mon-Fri %s - %s and %s - %s (lunch break %s - %s). Saturday %s - %s. Each visit is %d minutes." % (
    format_minutes(CLINIC_START), format_minutes(LUNCH_START), format_minutes(LUNCH_END),
    format_minutes(WEEKDAY_END), format_minutes(LUNCH_START), format_minutes(LUNCH_END),
    format_minutes(CLINIC_START), format_minutes(SATURDAY_END), SESSION_MINUTES)
SCHEDULE = ["%s %s" % (day, time_range) for day in DAYS for time_range in DAY_TIMES[day]]
SCHEDULE_ORDER = {label: index for index, label in enumerate(SCHEDULE)}
DAY_INDEX = {day: index for index, day in enumerate(DAYS)}


def split_label(label):
    day, _, time_range = label.partition(" ")
    return day, time_range


def slot_start_minutes(label):
    start = split_label(label)[1].split(" - ")[0]
    parsed = datetime.strptime(start, "%I:%M %p")
    return parsed.hour * 60 + parsed.minute


def format_date(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%a, %d %b %Y")
    except (TypeError, ValueError):
        return iso or ""

APP_NAME = "MindBridge"
BG = "#f4f8fa"
CARD = "#ffffff"
ACCENT = "#1d8f9a"
ACCENT_DARK = "#157079"
NAVY = "#14304f"
TEXT = "#1c2f45"
MUTED = "#6b7f93"
DANGER = "#b3392f"
BORDER = "#dbe4ea"
AVAILABLE_BG = "#d9f0f2"
LEFT_PANEL = "#f6fbfe"
STAGE_COLOR = "#ddd8cf"
FIELD_FILL = "#eef3f8"
FIELD_OUTLINE = "#c9d6e2"
CARD_W = 360
PANEL_MARGIN = 28
REMEMBER_FILE = ".mb_remember"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSET_DIRS = [SCRIPT_DIR, os.path.join(SCRIPT_DIR, "assets")]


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
        alias TEXT UNIQUE,
        department TEXT NOT NULL DEFAULT ''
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
        columns = [r["name"] for r in self.conn.execute("PRAGMA table_info(accounts)")]
        if "department" not in columns:
            self.conn.execute("ALTER TABLE accounts ADD COLUMN department TEXT NOT NULL DEFAULT ''")
        columns = [r["name"] for r in self.conn.execute("PRAGMA table_info(bookings)")]
        if "appt_date" not in columns:
            self.conn.execute("ALTER TABLE bookings ADD COLUMN appt_date TEXT NOT NULL DEFAULT ''")
        self.conn.commit()
        self.upgrade_bookings()

    def upgrade_bookings(self):
        rows = self.conn.execute(
            "SELECT b.id, b.status, b.created_at, s.label FROM bookings b LEFT JOIN slots s ON s.id = b.slot_id "
            "WHERE b.appt_date = ''").fetchall()
        today = date.today()
        with self.conn:
            for row in rows:
                day = split_label(row["label"] or "")[0]
                if row["status"] == "booked" and day in DAY_INDEX:
                    offset = (DAY_INDEX[day] - today.weekday()) % 7
                    appt = (today + timedelta(days=offset)).isoformat()
                else:
                    appt = (row["created_at"] or "")[:10] or today.isoformat()
                self.conn.execute("UPDATE bookings SET appt_date = ? WHERE id = ?", (appt, row["id"]))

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
            ("GC-ADMIN-01", "Guidance Admin", "admin1@cit.edu", "admin", None),
        ]
        with self.conn:
            for login_id, name, email, role, alias in accounts:
                self.conn.execute(
                    "INSERT INTO accounts (login_id, full_name, email, password_hash, role, alias) VALUES (?, ?, ?, ?, ?, ?)",
                    (login_id, name, email, password_hash, role, alias))
            self.conn.execute(
                "INSERT INTO messages (room, alias, body, created_at) VALUES (?, ?, ?, ?)",
                (ROOMS[0], "Calm-Harbor-412", "Midterms week is heavy, short breaks help.", now()))
            self.conn.execute(
                "INSERT INTO messages (room, alias, body, created_at) VALUES (?, ?, ?, ?)",
                (ROOMS[2], "Steady-Cedar-809", "Checking in for the week.", now()))

    def unique_email(self, name):
        base = name.lower().replace(" ", ".")
        email = base + "@cit.edu"
        suffix = 2
        while self.one("SELECT 1 FROM accounts WHERE email = ?", (email,)):
            email = "%s%d@cit.edu" % (base, suffix)
            suffix += 1
        return email

    def random_names(self, count):
        rng = random.SystemRandom()
        firsts = rng.sample(COUNSELOR_FIRST_NAMES, min(count, len(COUNSELOR_FIRST_NAMES)))
        lasts = rng.sample(COUNSELOR_LAST_NAMES, min(count, len(COUNSELOR_LAST_NAMES)))
        names = ["%s %s" % pair for pair in zip(firsts, lasts)]
        while len(names) < count:
            names.append("%s %s" % (rng.choice(COUNSELOR_FIRST_NAMES), rng.choice(COUNSELOR_LAST_NAMES)))
        return names

    def next_staff_id(self):
        number = 1
        while self.one("SELECT 1 FROM accounts WHERE login_id = ?", ("GC-%03d" % number,)):
            number += 1
        return "GC-%03d" % number

    def ensure_counselors(self):
        held = {r["department"] for r in self.query(
            "SELECT department FROM accounts WHERE role = 'counselor' AND department != ''")}
        free = [d for d in DEPARTMENTS if d not in held]
        if not free:
            return
        legacy = self.query("SELECT * FROM accounts WHERE role = 'counselor' AND department = '' ORDER BY id")
        names = iter(self.random_names(len(free) + len(legacy)))
        password_hash = Crypto.hash_password("pass123")
        with self.conn:
            for row in legacy:
                if not free:
                    break
                department = free.pop(0)
                if row["full_name"] == GENERIC_COUNSELOR_NAME:
                    name = next(names)
                    self.conn.execute("UPDATE accounts SET department = ?, full_name = ?, email = ? WHERE id = ?",
                                      (department, name, self.unique_email(name), row["id"]))
                else:
                    self.conn.execute("UPDATE accounts SET department = ? WHERE id = ?", (department, row["id"]))
            for department in free:
                name = next(names)
                self.conn.execute(
                    "INSERT INTO accounts (login_id, full_name, email, password_hash, role, department) "
                    "VALUES (?, ?, ?, ?, 'counselor', ?)",
                    (self.next_staff_id(), name, self.unique_email(name), password_hash, department))

    def sync_schedule(self):
        with self.conn:
            for row in self.query(
                    "SELECT id, label FROM slots WHERE booked = 0 AND id NOT IN (SELECT slot_id FROM bookings)"):
                if row["label"] not in SCHEDULE_ORDER:
                    self.conn.execute("DELETE FROM slots WHERE id = ?", (row["id"],))
            for counselor in self.query("SELECT id FROM accounts WHERE role = 'counselor'"):
                existing = {r["label"] for r in self.query("SELECT label FROM slots WHERE counselor_id = ?",
                                                           (counselor["id"],))}
                for label in SCHEDULE:
                    if label not in existing:
                        self.conn.execute("INSERT INTO slots (counselor_id, label) VALUES (?, ?)",
                                          (counselor["id"], label))


class MindBridgeService:
    def __init__(self, db_path=DB_FILE):
        Crypto.init()
        self.db = Database(db_path)
        self.db.seed()
        self.db.ensure_counselors()
        self.db.sync_schedule()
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
        row = self.db.one("SELECT * FROM accounts WHERE (login_id = ? OR email = ?) AND " + role_clause,
                          (login_id, login_id))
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
        return self.db.scalar(
            "SELECT COUNT(*) FROM bookings WHERE student_id = ? AND status = 'booked' AND appt_date >= ?",
            (self.me["id"], date.today().isoformat()))

    def department_rank(self, department):
        return DEPARTMENTS.index(department) if department in DEPARTMENTS else len(DEPARTMENTS)

    def department_counselors(self, department):
        rows = self.db.query("SELECT id, full_name FROM accounts WHERE role = 'counselor' AND department = ? "
                             "ORDER BY id", (department,))
        return [(r["id"], r["full_name"]) for r in rows]

    def counselor_slots(self, counselor_id):
        rows = self.db.query("SELECT id, label FROM slots WHERE counselor_id = ?", (counselor_id,))
        return sorted((r for r in rows if r["label"] in SCHEDULE_ORDER), key=lambda r: SCHEDULE_ORDER[r["label"]])

    def is_bookable_date(self, day):
        today = date.today()
        return today <= day <= today + timedelta(days=BOOKING_WINDOW_DAYS) and day.weekday() != 6

    def taken_slots(self, counselor_id, first, last):
        rows = self.db.query(
            "SELECT b.slot_id, b.appt_date FROM bookings b JOIN slots s ON s.id = b.slot_id "
            "WHERE b.status = 'booked' AND s.counselor_id = ? AND b.appt_date BETWEEN ? AND ?",
            (counselor_id, first, last))
        return {(r["slot_id"], r["appt_date"]) for r in rows}

    def slot_status(self, day, slot, taken):
        if (slot["id"], day.isoformat()) in taken:
            return "booked"
        if day == date.today():
            moment = datetime.now()
            if slot_start_minutes(slot["label"]) <= moment.hour * 60 + moment.minute:
                return "passed"
        return "open"

    def month_availability(self, counselor_id, year, month):
        days_in_month = calendar.monthrange(year, month)[1]
        slots = self.counselor_slots(counselor_id)
        taken = self.taken_slots(counselor_id, date(year, month, 1).isoformat(),
                                 date(year, month, days_in_month).isoformat())
        result = {}
        for number in range(1, days_in_month + 1):
            day = date(year, month, number)
            if not self.is_bookable_date(day):
                result[number] = 0
                continue
            weekday_name = DAYS[day.weekday()]
            result[number] = sum(1 for slot in slots
                                 if split_label(slot["label"])[0] == weekday_name
                                 and self.slot_status(day, slot, taken) == "open")
        return result

    def day_slots(self, counselor_id, iso_date):
        try:
            day = datetime.strptime(iso_date, "%Y-%m-%d").date()
        except ValueError:
            return []
        if not self.is_bookable_date(day):
            return []
        taken = self.taken_slots(counselor_id, iso_date, iso_date)
        weekday_name = DAYS[day.weekday()]
        return [(slot["id"], split_label(slot["label"])[1], self.slot_status(day, slot, taken))
                for slot in self.counselor_slots(counselor_id) if split_label(slot["label"])[0] == weekday_name]

    def book(self, slot_id, iso_date, reason):
        reason = reason.strip()
        if self.active_booking_count() >= 2:
            return False, "You already have 2 upcoming appointments. Cancel one first."
        if len(reason) < 3 or len(reason) > 300:
            return False, "Please give a reason of 3-300 characters."
        if not CRYPTO_AVAILABLE:
            return False, CRYPTO_MISSING_MESSAGE
        try:
            day = datetime.strptime(iso_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return False, "Pick a date on the calendar."
        if not self.is_bookable_date(day):
            return False, "Pick a date within the next %d days (closed on Sundays)." % BOOKING_WINDOW_DAYS
        slot = self.db.one("SELECT * FROM slots WHERE id = ?", (slot_id,))
        if slot is None or split_label(slot["label"])[0] != DAYS[day.weekday()]:
            return False, "That time is not available on the selected date."
        if self.slot_status(day, slot, self.taken_slots(slot["counselor_id"], iso_date, iso_date)) != "open":
            return False, "That time is no longer available."
        clash = self.db.one(
            "SELECT 1 FROM bookings b JOIN slots s ON s.id = b.slot_id WHERE b.student_id = ? AND b.status = 'booked' "
            "AND b.appt_date = ? AND s.label = ?", (self.me["id"], iso_date, slot["label"]))
        if clash:
            return False, "You already have an appointment at that time."
        cur = self.db.run(
            "INSERT INTO bookings (student_id, slot_id, reason, status, created_at, appt_date) "
            "VALUES (?, ?, ?, 'booked', ?, ?)", (self.me["id"], slot_id, Crypto.encrypt(reason), now(), iso_date))
        self.log(self.me["id"], "BOOK", "booking:%d" % cur.lastrowid, "slot:%d date:%s" % (slot_id, iso_date))
        counselor = self.db.one("SELECT full_name FROM accounts WHERE id = ?", (slot["counselor_id"],))
        return True, "Appointment booked: %s, %s with %s" % (
            format_date(iso_date), split_label(slot["label"])[1], counselor["full_name"] if counselor else "Counselor")

    def my_bookings(self):
        rows = self.db.query(
            "SELECT b.id, b.appt_date, COALESCE(s.label, 'slot ' || b.slot_id) AS label, "
            "COALESCE(c.full_name, 'Counselor') AS who, COALESCE(c.department, '') AS dept, b.status, b.reason "
            "FROM bookings b LEFT JOIN slots s ON s.id = b.slot_id LEFT JOIN accounts c ON c.id = s.counselor_id "
            "WHERE b.student_id = ? ORDER BY b.appt_date DESC, b.id DESC", (self.me["id"],))
        return [(r["id"], format_date(r["appt_date"]), split_label(r["label"])[1] or r["label"], r["who"],
                 r["dept"] or "General", r["status"], Crypto.decrypt(r["reason"])) for r in rows]

    def cancel_booking(self, booking_id):
        row = self.db.one("SELECT * FROM bookings WHERE id = ? AND student_id = ? AND status = 'booked'",
                          (booking_id, self.me["id"]))
        if row is None:
            return False, "That appointment cannot be cancelled."
        self.db.run("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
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

    def own_scope(self, column):
        if self.me["role"] == "counselor":
            return " AND %s = %d" % (column, self.me["id"])
        return ""

    def stats(self):
        booked = self.db.scalar(
            "SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id = b.slot_id WHERE b.status = 'booked'"
            + self.own_scope("s.counselor_id"))
        weekly_slots = self.db.scalar("SELECT COUNT(*) FROM slots s WHERE 1 = 1" + self.own_scope("s.counselor_id"))
        flags = self.db.scalar("SELECT COUNT(*) FROM messages WHERE flagged = 1 AND state = 'visible'")
        return booked, weekly_slots, flags

    def queue(self):
        rows = self.db.query(
            "SELECT b.id, b.appt_date, b.status, b.reason, COALESCE(s.label, 'slot ' || b.slot_id) AS label, "
            "COALESCE(a.login_id || ' ' || a.full_name, 'student ' || b.student_id) AS who, "
            "COALESCE(c.full_name, 'Counselor') AS counselor "
            "FROM bookings b LEFT JOIN slots s ON s.id = b.slot_id LEFT JOIN accounts a ON a.id = b.student_id "
            "LEFT JOIN accounts c ON c.id = s.counselor_id WHERE 1 = 1" + self.own_scope("s.counselor_id"))
        upcoming = sorted((r for r in rows if r["status"] == "booked"),
                          key=lambda r: (r["appt_date"], SCHEDULE_ORDER.get(r["label"], len(SCHEDULE))))
        history = sorted((r for r in rows if r["status"] != "booked"), key=lambda r: (r["appt_date"], r["id"]),
                         reverse=True)
        return [(r["id"], format_date(r["appt_date"]), split_label(r["label"])[1] or r["label"], r["who"],
                 r["counselor"], r["status"], Crypto.decrypt(r["reason"])) for r in upcoming + history]

    def complete_booking(self, booking_id):
        row = self.db.one(
            "SELECT 1 FROM bookings b JOIN slots s ON s.id = b.slot_id WHERE b.id = ? AND b.status = 'booked'"
            + self.own_scope("s.counselor_id"), (booking_id,))
        if row is None:
            return False, "Only your own booked appointments can be completed."
        self.db.run("UPDATE bookings SET status = 'completed' WHERE id = ?", (booking_id,))
        self.log(self.me["id"], "COMPLETE", "booking:%d" % booking_id)
        return True, "Marked completed."

    def all_slots(self):
        rows = self.db.query(
            "SELECT s.id, s.label, COALESCE(a.full_name, 'Counselor') AS who, COALESCE(a.department, '') AS dept "
            "FROM slots s LEFT JOIN accounts a ON a.id = s.counselor_id WHERE 1 = 1" + self.own_scope("s.counselor_id"))
        counts = {r["slot_id"]: r["n"] for r in self.db.query(
            "SELECT slot_id, COUNT(*) AS n FROM bookings WHERE status = 'booked' AND appt_date >= ? GROUP BY slot_id",
            (date.today().isoformat(),))}
        rows = [r for r in rows if r["label"] in SCHEDULE_ORDER]
        rows.sort(key=lambda r: (self.department_rank(r["dept"]), SCHEDULE_ORDER[r["label"]], r["id"]))
        return [(r["id"], r["label"], r["who"], r["dept"] or "General", counts.get(r["id"], 0)) for r in rows]

    def counselor_options(self):
        rows = self.db.query("SELECT id, full_name, department FROM accounts WHERE role = 'counselor' ORDER BY id")
        return [(r["id"], "%s - %s" % (r["full_name"], r["department"] or "General")) for r in rows]

    def counselors(self):
        rows = self.db.query(
            "SELECT login_id, full_name, department, email FROM accounts WHERE role = 'counselor' ORDER BY id")
        rows = sorted(rows, key=lambda r: self.department_rank(r["department"]))
        return [(r["department"] or "General", r["full_name"], r["login_id"], r["email"]) for r in rows]

    def add_slot(self, day, time_range, counselor_id=None):
        label = "%s %s" % (day, time_range)
        if label not in SCHEDULE_ORDER:
            return False, "That time is outside clinic hours."
        owner = self.me["id"] if self.me["role"] == "counselor" else counselor_id
        if owner is None or not self.db.one("SELECT 1 FROM accounts WHERE id = ? AND role = 'counselor'", (owner,)):
            return False, "Choose a counselor for this slot."
        if self.db.one("SELECT 1 FROM slots WHERE counselor_id = ? AND label = ?", (owner, label)):
            return False, "That counselor already offers that slot."
        self.db.run("INSERT INTO slots (counselor_id, label) VALUES (?, ?)", (owner, label))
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

    def student_record(self, login_id):
        if self.me is None or self.me["role"] == "student":
            return False, "Only guidance staff can open student records."
        student = self.db.one("SELECT * FROM accounts WHERE login_id = ? AND role = 'student'", (login_id,))
        if student is None:
            return False, "Student not found."
        mood_rows = self.db.query("SELECT * FROM moods WHERE student_id = ? ORDER BY id DESC", (student["id"],))
        booking_rows = self.db.query(
            "SELECT b.id, b.appt_date, COALESCE(s.label, 'slot ' || b.slot_id) AS label, "
            "COALESCE(c.full_name, 'Counselor') AS who, COALESCE(c.department, '') AS dept, b.status, b.reason, "
            "b.created_at "
            "FROM bookings b LEFT JOIN slots s ON s.id = b.slot_id LEFT JOIN accounts c ON c.id = s.counselor_id "
            "WHERE b.student_id = ? ORDER BY b.appt_date DESC, b.id DESC",
            (student["id"],))
        scores = [r["score"] for r in mood_rows]
        statuses = [r["status"] for r in booking_rows]
        info = [
            ("Student ID", student["login_id"]),
            ("Full name", student["full_name"]),
            ("Email", student["email"]),
            ("Mood entries", str(len(scores))),
            ("Average mood", "%.1f/5" % (sum(scores) / len(scores)) if scores else "No entries"),
            ("Crisis-flagged entries", str(sum(1 for r in mood_rows if r["crisis"]))),
            ("Upcoming appointments", str(statuses.count("booked"))),
            ("Completed appointments", str(statuses.count("completed"))),
            ("Cancelled appointments", str(statuses.count("cancelled"))),
        ]
        moods = [(r["created_at"], "%d/5" % r["score"], "Yes" if r["crisis"] else "", Crypto.decrypt(r["note"]))
                 for r in mood_rows]
        bookings = [(r["id"], format_date(r["appt_date"]), split_label(r["label"])[1] or r["label"],
                     "%s (%s)" % (r["who"], r["dept"] or "General"), r["status"], Crypto.decrypt(r["reason"]),
                     r["created_at"][:10]) for r in booking_rows]
        self.log(self.me["id"], "STUDENT_RECORD_VIEW", "account:%d" % student["id"], student["login_id"])
        return True, {"info": info, "moods": moods, "bookings": bookings}

    def create_counselor(self, login_id, name, email, password, department):
        if self.me["role"] != "admin":
            return False, "Only admins can create counselor accounts."
        if not login_id or not name or len(password) < 8:
            return False, "ID, name and a password of 8+ characters are required."
        if department not in DEPARTMENTS:
            return False, "Choose a department."
        if self.db.one("SELECT 1 FROM accounts WHERE login_id = ?", (login_id,)):
            return False, "That ID already exists."
        if email and self.db.one("SELECT 1 FROM accounts WHERE email = ?", (email.lower(),)):
            return False, "That email is already registered."
        cur = self.db.run(
            "INSERT INTO accounts (login_id, full_name, email, password_hash, role, department) "
            "VALUES (?, ?, ?, ?, 'counselor', ?)",
            (login_id, name, email.lower() or login_id.lower() + "@staff.local", Crypto.hash_password(password),
             department))
        self.db.sync_schedule()
        self.log(self.me["id"], "COUNSELOR_CREATE", "account:%d" % cur.lastrowid, "%s | %s" % (login_id, department))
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


def load_image(name):
    for folder in ASSET_DIRS:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            try:
                return tk.PhotoImage(file=path)
            except tk.TclError:
                return None
    return None


def load_remembered():
    try:
        with open(REMEMBER_FILE, "r") as f:
            return f.read().strip()
    except OSError:
        return ""


def save_remembered(value):
    try:
        if value:
            with open(REMEMBER_FILE, "w") as f:
                f.write(value)
        elif os.path.exists(REMEMBER_FILE):
            os.remove(REMEMBER_FILE)
    except OSError:
        pass


def rounded_rect(canvas, x1, y1, x2, y2, radius, **options):
    points = [x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius, x2, y2 - radius, x2, y2,
              x2 - radius, y2, x1 + radius, y2, x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1]
    return canvas.create_polygon(points, smooth=True, **options)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.svc = MindBridgeService()
        self.title("MindBridge Portal")
        self.geometry("1100x700")
        self.minsize(960, 660)
        self.configure(bg=STAGE_COLOR)
        self.apply_style()

        self.stage = tk.Canvas(self, highlightthickness=0, bg=STAGE_COLOR)
        self.stage.pack(fill="both", expand=True)
        self.background = load_image("background.png")
        self.illustration = load_image("login_illustration.png")
        if self.background:
            self.stage.create_image(0, 0, image=self.background, anchor="center", tags="backdrop")

        self.panel = tk.Frame(self.stage, bg=BG)
        self.panel_window = self.stage.create_window(PANEL_MARGIN, PANEL_MARGIN, window=self.panel, anchor="nw",
                                                     state="hidden")
        self.header = tk.Frame(self.panel, bg=ACCENT, height=56)
        self.header.pack(fill="x")
        tk.Label(self.header, text=APP_NAME, bg=ACCENT, fg="white",
                 font=("Segoe UI", 18, "bold")).pack(side="left", padx=18, pady=10)
        self.user_label = tk.Label(self.header, text="", bg=ACCENT, fg="white", font=("Segoe UI", 10))
        self.logout_btn = tk.Button(self.header, text="Logout", command=self.logout, bg="white", fg=ACCENT,
                                    relief="flat", padx=12, font=("Segoe UI", 10, "bold"), cursor="hand2")
        self.body = tk.Frame(self.panel, bg=BG)
        self.body.pack(fill="both", expand=True)

        self.mode = "auth"
        self.auth_mode = "login"
        self.staff_mode = False
        self.pw_visible = False
        self.auth_widgets = []
        self.pw_entry = None
        self.eye_center = None
        self.redraw_job = None
        self.var_id = tk.StringVar(value=load_remembered())
        self.var_pw = tk.StringVar()
        self.var_remember = tk.BooleanVar(value=bool(self.var_id.get()))
        self.reg_vars = {key: tk.StringVar() for key in ("id", "name", "email", "password")}

        self.stage.bind("<Configure>", self.on_resize)
        self.show_auth("login")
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

    def on_resize(self, event):
        if self.background:
            self.stage.coords("backdrop", event.width / 2, event.height / 2)
        self.stage.coords(self.panel_window, PANEL_MARGIN, PANEL_MARGIN)
        self.stage.itemconfigure(self.panel_window, width=max(event.width - 2 * PANEL_MARGIN, 200),
                                 height=max(event.height - 2 * PANEL_MARGIN, 200))
        if self.mode == "auth":
            if self.redraw_job:
                self.after_cancel(self.redraw_job)
            self.redraw_job = self.after(60, self.draw_auth)

    def show_auth(self, mode):
        self.mode = "auth"
        self.auth_mode = mode
        self.pw_visible = False
        self.clear()
        self.set_user_header(None)
        self.stage.itemconfigure(self.panel_window, state="hidden")
        self.draw_auth()

    def clear_auth(self):
        self.stage.delete("auth")
        for widget in self.auth_widgets:
            widget.destroy()
        self.auth_widgets = []

    def text(self, x, y, value, size=10, weight="normal", color=NAVY, anchor="w", underline=False, width=None,
             justify="left", tags="auth"):
        style = " ".join(part for part in (weight if weight != "normal" else "", "underline" if underline else "")
                         if part)
        font = ("Segoe UI", size, style) if style else ("Segoe UI", size)
        options = {"width": width} if width else {}
        return self.stage.create_text(x, y, text=value, fill=color, font=font, anchor=anchor, justify=justify,
                                      tags=tags, **options)

    def make_clickable(self, tag, command):
        self.stage.tag_bind(tag, "<Button-1>", lambda event: command())
        self.stage.tag_bind(tag, "<Enter>", lambda event: self.stage.configure(cursor="hand2"))
        self.stage.tag_bind(tag, "<Leave>", lambda event: self.stage.configure(cursor=""))

    def draw_auth(self):
        self.redraw_job = None
        if self.mode != "auth":
            return
        self.clear_auth()
        width, height = self.stage.winfo_width(), self.stage.winfo_height()
        if width < 200 or height < 200:
            return
        self.draw_left_panel(width, height)
        if self.auth_mode == "login":
            self.draw_login_card(width, height)
        else:
            self.draw_register_card(width, height)

    def draw_left_panel(self, width, height):
        c = self.stage
        half = width // 2
        c.create_rectangle(0, 0, half, height, fill=LEFT_PANEL, outline="", tags="auth")

        logo_x = int(half * 0.24)
        logo_y = int(height * 0.075)
        c.create_oval(logo_x - 16, logo_y - 16, logo_x + 16, logo_y + 16, outline=ACCENT, width=3, tags="auth")
        c.create_polygon(logo_x + 8, logo_y - 8, logo_x + 2.5, logo_y + 2.5, logo_x - 2.5, logo_y - 2.5,
                         fill=ACCENT, outline="", tags="auth")
        c.create_polygon(logo_x - 8, logo_y + 8, logo_x + 2.5, logo_y + 2.5, logo_x - 2.5, logo_y - 2.5,
                         fill=NAVY, outline="", tags="auth")
        self.text(logo_x + 28, logo_y, APP_NAME.upper(), size=18, weight="bold")

        self.text(half / 2, height * 0.20, "EMPOWERING YOUR PATH", size=20, weight="bold", anchor="center")
        art_center = height * 0.47
        if self.illustration:
            c.create_image(half / 2, art_center, image=self.illustration, anchor="center", tags="auth")
        art_bottom = art_center + (self.illustration.height() / 2 if self.illustration else 0)
        self.text(half / 2, art_bottom + 26,
                  "Welcome back to your personalized wellness and counseling journey. "
                  "Your guidance dashboard awaits.",
                  size=11, color="#2c4663", anchor="n", width=min(half - 120, 340), justify="center")

    def draw_card_frame(self, x1, y1, x2, y2):
        c = self.stage
        for offset, color in ((7, "#cdd5d3"), (5, "#d6ddda"), (3, "#e0e6e3")):
            rounded_rect(c, x1 - 1, y1 + offset, x2 + 1, y2 + offset, 18, fill=color, outline="", tags="auth")
        rounded_rect(c, x1, y1, x2, y2, 18, fill=ACCENT, outline="", tags="auth")
        rounded_rect(c, x1, y1 + 5, x2, y2, 18, fill="white", outline="", tags="auth")

    def draw_icon(self, kind, cx, cy):
        c = self.stage
        color = "#5c6f82"
        if kind == "user":
            c.create_oval(cx - 3.5, cy - 8, cx + 3.5, cy - 1, outline=color, width=1.5, tags="auth")
            c.create_arc(cx - 7, cy + 1, cx + 7, cy + 14, start=0, extent=180, style="arc", outline=color,
                         width=1.5, tags="auth")
        elif kind == "lock":
            c.create_rectangle(cx - 6, cy - 1, cx + 6, cy + 8, outline=color, width=1.5, tags="auth")
            c.create_arc(cx - 4, cy - 8, cx + 4, cy + 2, start=0, extent=180, style="arc", outline=color,
                         width=1.5, tags="auth")
        elif kind == "mail":
            c.create_rectangle(cx - 8, cy - 5, cx + 8, cy + 6, outline=color, width=1.5, tags="auth")
            c.create_line(cx - 8, cy - 5, cx, cy + 1, cx + 8, cy - 5, fill=color, width=1.5, tags="auth")

    def draw_eye(self, cx, cy):
        c = self.stage
        color = "#5c6f82"
        c.delete("eye")
        c.create_rectangle(cx - 14, cy - 14, cx + 14, cy + 14, fill=FIELD_FILL, outline="", tags=("auth", "eye"))
        c.create_oval(cx - 9, cy - 5, cx + 9, cy + 5, outline=color, width=1.5, tags=("auth", "eye"))
        c.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=color, outline="", tags=("auth", "eye"))
        if self.pw_visible:
            c.create_line(cx - 9, cy + 8, cx + 9, cy - 8, fill=color, width=1.5, tags=("auth", "eye"))
        self.make_clickable("eye", self.toggle_password)

    def toggle_password(self):
        self.pw_visible = not self.pw_visible
        if self.pw_entry is not None:
            self.pw_entry.configure(show="" if self.pw_visible else "*")
        if self.eye_center:
            self.draw_eye(*self.eye_center)

    def draw_field(self, x1, y, x2, label, variable, icon, secret=False):
        c = self.stage
        self.text(x1, y, label, size=10, weight="bold")
        top = y + 12
        bottom = top + 38
        middle = (top + bottom) / 2
        rounded_rect(c, x1, top, x2, bottom, 10, fill=FIELD_FILL, outline=FIELD_OUTLINE, tags="auth")
        self.draw_icon(icon, x1 + 20, middle)
        right_pad = 46 if secret else 14
        entry = tk.Entry(c, textvariable=variable, relief="flat", bd=0, bg=FIELD_FILL, fg=TEXT,
                         highlightthickness=0, insertbackground=TEXT, font=("Segoe UI", 11),
                         show="*" if secret and not self.pw_visible else "")
        c.create_window(x1 + 40, middle, window=entry, anchor="w", width=(x2 - x1) - 40 - right_pad, tags="auth")
        self.auth_widgets.append(entry)
        if secret:
            self.pw_entry = entry
            self.eye_center = (x2 - 24, middle)
            self.draw_eye(*self.eye_center)
        return entry, bottom

    def draw_pill_button(self, x1, y1, x2, y2, label, command, tag):
        c = self.stage
        radius = (y2 - y1) // 2
        rounded_rect(c, x1 + 3, y1 + 5, x2 - 3, y2 + 5, radius, fill="#c3e1e4", outline="", tags="auth")
        shape = rounded_rect(c, x1, y1, x2, y2, radius, fill=ACCENT, outline="", tags=("auth", tag))
        c.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=label, fill="white", font=("Segoe UI", 12, "bold"),
                      tags=("auth", tag))
        self.make_clickable(tag, command)
        c.tag_bind(tag, "<Enter>", lambda event: (c.itemconfigure(shape, fill=ACCENT_DARK),
                                                  c.configure(cursor="hand2")))
        c.tag_bind(tag, "<Leave>", lambda event: (c.itemconfigure(shape, fill=ACCENT), c.configure(cursor="")))

    def draw_link_line(self, cx, y, plain, link, command, tag):
        measure = tkfont.Font(family="Segoe UI", size=10)
        link_font = tkfont.Font(family="Segoe UI", size=10, underline=True)
        plain_width = measure.measure(plain + " ")
        total = plain_width + link_font.measure(link)
        start = cx - total / 2
        self.text(start, y, plain)
        self.text(start + plain_width, y, link, underline=True, tags=("auth", tag))
        self.make_clickable(tag, command)

    def draw_role_toggle(self, x1, y, x2):
        c = self.stage
        height = 36
        rounded_rect(c, x1, y, x2, y + height, 18, fill="#e8eef3", outline="", tags="auth")
        middle = (x1 + x2) / 2
        for label, staff, left, right in (("Student / Patient", False, x1, middle), ("Guidance Staff", True, middle, x2)):
            tag = "role_staff" if staff else "role_student"
            active = self.staff_mode == staff
            if active:
                rounded_rect(c, left + 3, y + 3, right - 3, y + height - 3, 15, fill=ACCENT, outline="",
                             tags=("auth", tag))
            else:
                c.create_rectangle(left + 3, y + 3, right - 3, y + height - 3, fill="#e8eef3", outline="",
                                   tags=("auth", tag))
            c.create_text((left + right) / 2, y + height / 2, text=label, fill="white" if active else MUTED,
                          font=("Segoe UI", 10, "bold"), tags=("auth", tag))
            self.make_clickable(tag, lambda s=staff: self.set_role(s))

    def set_role(self, staff):
        if self.staff_mode == staff:
            return
        self.staff_mode = staff
        self.var_pw.set("")
        self.draw_auth()

    def card_geometry(self, width, height, card_height):
        half = width // 2
        x1 = half + (half - CARD_W) // 2
        y1 = max(20, (height - card_height) // 2)
        return x1, y1, x1 + CARD_W, y1 + card_height

    def draw_login_card(self, width, height):
        c = self.stage
        x1, y1, x2, y2 = self.card_geometry(width, height, 520)
        self.draw_card_frame(x1, y1, x2, y2)
        left, right = x1 + 30, x2 - 30
        cx = (x1 + x2) / 2

        self.text(left, y1 + 46, "Login to " + APP_NAME, size=19, weight="bold")
        self.draw_role_toggle(left, y1 + 72, right)
        id_entry, _ = self.draw_field(left, y1 + 134, right, "ID or Email Address", self.var_id, "user")
        pw_entry, _ = self.draw_field(left, y1 + 206, right, "Password", self.var_pw, "lock", secret=True)

        remember = tk.Checkbutton(c, text="Remember Me", variable=self.var_remember, bg="white",
                                  activebackground="white", fg=NAVY, activeforeground=NAVY, selectcolor="white",
                                  font=("Segoe UI", 10), anchor="w", highlightthickness=0, bd=0, cursor="hand2")
        c.create_window(left - 4, y1 + 284, window=remember, anchor="w", tags="auth")
        self.auth_widgets.append(remember)

        self.draw_pill_button(left, y1 + 306, right, y1 + 348, "Sign In", self.submit_login, "signin")
        self.text(cx, y1 + 374, "Forgot Password?", underline=True, anchor="center", tags=("auth", "forgot"))
        self.make_clickable("forgot", self.forgot_password)
        if self.staff_mode:
            self.text(cx, y1 + 400, "Staff accounts are created by an admin.", color=MUTED, anchor="center")
        else:
            self.draw_link_line(cx, y1 + 400, "Don't have an account?", "Sign Up",
                                lambda: self.show_auth("register"), "signup")
        c.create_line(left, y1 + 424, right, y1 + 424, fill="#e1e8ee", tags="auth")
        self.text(cx, y1 + 446, "Or sign in with:", anchor="center")
        self.draw_social_buttons(left, y1 + 462, right)

        id_entry.bind("<Return>", lambda event: pw_entry.focus_set())
        pw_entry.bind("<Return>", self.submit_login)
        (pw_entry if self.var_id.get() else id_entry).focus_set()

    def draw_social_buttons(self, left, y, right):
        c = self.stage
        gap = 12
        button_width = (right - left - gap) / 2
        for index, (name, color) in enumerate((("Gmail", "#EA4335"), ("Outlook", "#0A64AD"))):
            x1 = left + index * (button_width + gap)
            x2 = x1 + button_width
            tag = "social_%d" % index
            shape = rounded_rect(c, x1, y, x2, y + 38, 10, fill="white", outline="#cfd9e2", tags=("auth", tag))
            icon_x = x1 + button_width / 2 - 36
            middle = y + 19
            if name == "Gmail":
                c.create_rectangle(icon_x - 10, middle - 7, icon_x + 10, middle + 7, fill="white", outline="#d5dbe1",
                                   tags=("auth", tag))
                c.create_line(icon_x - 10, middle - 7, icon_x, middle + 1, icon_x + 10, middle - 7, fill=color,
                              width=2, tags=("auth", tag))
                c.create_rectangle(icon_x - 10, middle - 7, icon_x - 7, middle + 7, fill=color, outline="",
                                   tags=("auth", tag))
                c.create_rectangle(icon_x + 7, middle - 7, icon_x + 10, middle + 7, fill=color, outline="",
                                   tags=("auth", tag))
            else:
                c.create_rectangle(icon_x - 10, middle - 8, icon_x + 10, middle + 8, fill=color, outline="",
                                   tags=("auth", tag))
                c.create_oval(icon_x - 5, middle - 5, icon_x + 5, middle + 5, outline="white", width=2,
                              tags=("auth", tag))
            c.create_text(icon_x + 20, middle, text=name, fill=NAVY, font=("Segoe UI", 11, "bold"), anchor="w",
                          tags=("auth", tag))
            self.make_clickable(tag, self.social_notice)
            c.tag_bind(tag, "<Enter>", lambda event, s=shape: (c.itemconfigure(s, outline=ACCENT),
                                                               c.configure(cursor="hand2")))
            c.tag_bind(tag, "<Leave>", lambda event, s=shape: (c.itemconfigure(s, outline="#cfd9e2"),
                                                               c.configure(cursor="")))

    def draw_register_card(self, width, height):
        x1, y1, x2, y2 = self.card_geometry(width, height, 490)
        self.draw_card_frame(x1, y1, x2, y2)
        left, right = x1 + 30, x2 - 30
        cx = (x1 + x2) / 2

        self.text(left, y1 + 46, "Create your account", size=19, weight="bold")
        specs = [("id", "Student ID", "user", False), ("name", "Full Name", "user", False),
                 ("email", "Email Address", "mail", False), ("password", "Password (min 8 characters)", "lock", True)]
        entries = []
        for index, (key, label, icon, secret) in enumerate(specs):
            entry, _ = self.draw_field(left, y1 + 92 + index * 68, right, label, self.reg_vars[key], icon,
                                       secret=secret)
            entries.append(entry)
        for current, following in zip(entries, entries[1:]):
            current.bind("<Return>", lambda event, nxt=following: nxt.focus_set())
        entries[-1].bind("<Return>", self.submit_register)
        entries[0].focus_set()

        self.draw_pill_button(left, y1 + 376, right, y1 + 418, "Create Account", self.submit_register, "register")
        self.draw_link_line(cx, y1 + 448, "Already have an account?", "Login", lambda: self.show_auth("login"),
                            "tologin")

    def submit_login(self, event=None):
        login_id = self.var_id.get().strip()
        ok, message = self.svc.login(self.staff_mode, login_id, self.var_pw.get().strip())
        if not ok:
            messagebox.showerror("Access denied", message, parent=self)
            self.var_pw.set("")
            return
        save_remembered(login_id if self.var_remember.get() else "")
        self.var_pw.set("")
        self.after_auth()

    def submit_register(self, event=None):
        values = {key: var.get().strip() for key, var in self.reg_vars.items()}
        ok, message = self.svc.register(values["id"], values["name"], values["email"], values["password"])
        if not ok:
            messagebox.showerror("Registration", message, parent=self)
            return
        for var in self.reg_vars.values():
            var.set("")
        messagebox.showinfo("Registered", message, parent=self)
        self.after_auth()

    def forgot_password(self):
        messagebox.showinfo(
            "Forgot password",
            "Password resets are handled by the Guidance Center.\nPlease contact guidance@cit.edu "
            "or visit the office.", parent=self)

    def social_notice(self):
        messagebox.showinfo("Social sign-in",
                            "Social sign-in is not available in this version.\nUse your ID or email and password.",
                            parent=self)

    def after_auth(self):
        self.mode = "app"
        if self.redraw_job:
            self.after_cancel(self.redraw_job)
            self.redraw_job = None
        self.clear_auth()
        self.stage.itemconfigure(self.panel_window, state="normal")
        me = self.svc.me
        self.set_user_header("%s  |  %s" % (me["full_name"], me["role"].upper()))
        if me["role"] == "student":
            self.show_student_home()
        else:
            self.show_staff_home()

    def logout(self):
        self.svc.logout()
        self.staff_mode = False
        self.show_auth("login")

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
        today = date.today()
        last_day = today + timedelta(days=BOOKING_WINDOW_DAYS)
        state = {"year": today.year, "month": today.month, "date": None, "slot": None, "time": "", "counselors": []}

        ttk.Label(frame, text="Book an appointment", style="H1.TLabel").pack(anchor="w")
        ttk.Label(frame, text=HOURS_NOTE, style="Muted.TLabel").pack(anchor="w", pady=(0, 6))

        pick_bar = ttk.Frame(frame)
        pick_bar.pack(fill="x", pady=(0, 8))
        ttk.Label(pick_bar, text="1. Department").pack(side="left")
        dept_var = tk.StringVar(value=DEPARTMENTS[0])
        dept_combo = ttk.Combobox(pick_bar, textvariable=dept_var, values=DEPARTMENTS, state="readonly", width=44)
        dept_combo.pack(side="left", padx=(8, 18))
        ttk.Label(pick_bar, text="2. Guidance counselor").pack(side="left")
        counselor_var = tk.StringVar()
        counselor_combo = ttk.Combobox(pick_bar, textvariable=counselor_var, state="readonly", width=26)
        counselor_combo.pack(side="left", padx=8)

        body = ttk.Frame(frame)
        body.pack(fill="x")

        cal_box = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=10)
        cal_box.pack(side="left", anchor="n")
        nav = tk.Frame(cal_box, bg=CARD)
        nav.pack(fill="x")
        prev_btn = tk.Button(nav, text="  <  ", relief="flat", bg=CARD, fg=ACCENT, bd=0, cursor="hand2",
                             font=("Segoe UI", 11, "bold"), activebackground=CARD)
        prev_btn.pack(side="left")
        month_label = tk.Label(nav, text="", bg=CARD, fg=NAVY, font=("Segoe UI", 12, "bold"), width=18)
        month_label.pack(side="left", expand=True)
        next_btn = tk.Button(nav, text="  >  ", relief="flat", bg=CARD, fg=ACCENT, bd=0, cursor="hand2",
                             font=("Segoe UI", 11, "bold"), activebackground=CARD)
        next_btn.pack(side="right")
        grid = tk.Frame(cal_box, bg=CARD)
        grid.pack(pady=(6, 4))
        legend = tk.Frame(cal_box, bg=CARD)
        legend.pack(fill="x")
        for color, text in ((AVAILABLE_BG, "Available"), (ACCENT, "Selected"), ("#eceff1", "Unavailable")):
            tk.Label(legend, text="  ", bg=color, bd=0).pack(side="left", padx=(0, 4))
            tk.Label(legend, text=text, bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 12))

        time_box = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=BORDER, padx=14, pady=10)
        time_box.pack(side="left", fill="both", expand=True, padx=(14, 0))
        time_title = tk.Label(time_box, text="", bg=CARD, fg=NAVY, font=("Segoe UI", 12, "bold"), anchor="w")
        time_title.pack(fill="x")
        time_hint = tk.Label(time_box, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 9), anchor="w")
        time_hint.pack(fill="x", pady=(0, 6))
        time_grid = tk.Frame(time_box, bg=CARD)
        time_grid.pack(fill="x")

        ttk.Label(frame, text="4. Reason for visit (3-300 characters)").pack(anchor="w", pady=(10, 4))
        reason = ttk.Entry(frame, width=80)
        reason.pack(anchor="w")
        summary = ttk.Label(frame, text="", style="Muted.TLabel")
        summary.pack(anchor="w", pady=(6, 0))
        book_button = ttk.Button(frame, text="Book appointment", style="Accent.TButton")
        book_button.pack(anchor="w", pady=8)

        def counselor_id():
            index = counselor_combo.current()
            if 0 <= index < len(state["counselors"]):
                return state["counselors"][index][0]
            return None

        def update_summary():
            active = self.svc.active_booking_count()
            if state["date"] and state["slot"]:
                text = "Selected: %s  |  %s  |  %s   (active appointments: %d / 2)" % (
                    format_date(state["date"].isoformat()), state["time"], counselor_var.get(), active)
            else:
                text = "Pick a date and a time. Active appointments: %d / 2" % active
            summary.configure(text=text)

        def show_times():
            for widget in time_grid.winfo_children():
                widget.destroy()
            cid = counselor_id()
            if state["date"] is None or cid is None:
                time_title.configure(text="3. Pick a time")
                time_hint.configure(text="Choose a date on the calendar to see this counselor's times."
                                    if cid else "No counselor is assigned to this department yet.")
                return
            iso = state["date"].isoformat()
            slots = self.svc.day_slots(cid, iso)
            time_title.configure(text="3. Pick a time - " + format_date(iso))
            open_count = sum(1 for slot in slots if slot[2] == "open")
            time_hint.configure(text="%d of %d times open with %s" % (open_count, len(slots), counselor_var.get()))
            for index, (slot_id, time_range, status) in enumerate(slots):
                chosen = state["slot"] == slot_id
                if status == "open":
                    button = tk.Button(time_grid, text=time_range, width=24, relief="solid", bd=1, cursor="hand2",
                                       bg=ACCENT if chosen else "white", fg="white" if chosen else NAVY,
                                       activebackground=ACCENT_DARK, activeforeground="white",
                                       font=("Segoe UI", 10, "bold" if chosen else "normal"),
                                       command=lambda sid=slot_id, tr=time_range: choose_time(sid, tr))
                else:
                    button = tk.Button(time_grid, text="%s  (%s)" % (time_range, status), width=24, relief="flat",
                                       state="disabled", bg="#eceff1", disabledforeground="#9aa8b3",
                                       font=("Segoe UI", 10))
                button.grid(row=index // 2, column=index % 2, padx=4, pady=3, sticky="ew")

        def choose_time(slot_id, time_range):
            state["slot"] = slot_id
            state["time"] = time_range
            show_times()
            update_summary()

        def choose_date(day):
            state["date"] = day
            state["slot"] = None
            state["time"] = ""
            draw_calendar()
            show_times()
            update_summary()

        def draw_calendar():
            for widget in grid.winfo_children():
                widget.destroy()
            year, month = state["year"], state["month"]
            month_label.configure(text="%s %d" % (calendar.month_name[month], year))
            prev_btn.configure(state="disabled" if (year, month) <= (today.year, today.month) else "normal")
            next_btn.configure(state="disabled" if (year, month) >= (last_day.year, last_day.month) else "normal")
            cid = counselor_id()
            availability = self.svc.month_availability(cid, year, month) if cid else {}
            for column, name in enumerate(["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"]):
                tk.Label(grid, text=name, bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold"), width=5).grid(
                    row=0, column=column, pady=(0, 4))
            weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(year, month)
            for row, week in enumerate(weeks, start=1):
                for column, number in enumerate(week):
                    if number == 0:
                        tk.Label(grid, text="", bg=CARD, width=5, height=2).grid(row=row, column=column)
                        continue
                    current = date(year, month, number)
                    open_count = availability.get(number, 0)
                    selected = state["date"] == current
                    border = ACCENT if current == today else CARD
                    if open_count > 0:
                        button = tk.Button(
                            grid, text=str(number), width=4, height=2, relief="flat", bd=0, cursor="hand2",
                            bg=ACCENT if selected else AVAILABLE_BG, fg="white" if selected else NAVY,
                            activebackground=ACCENT_DARK, activeforeground="white",
                            font=("Segoe UI", 10, "bold"), highlightthickness=2, highlightbackground=border,
                            command=lambda d=current: choose_date(d))
                    else:
                        button = tk.Button(
                            grid, text=str(number), width=4, height=2, relief="flat", bd=0, state="disabled",
                            bg="#eceff1", disabledforeground="#9aa8b3", font=("Segoe UI", 10),
                            highlightthickness=2, highlightbackground=border)
                    button.grid(row=row, column=column, padx=1, pady=1)

        def change_month(step):
            month = state["month"] + step
            year = state["year"]
            if month == 0:
                month, year = 12, year - 1
            elif month == 13:
                month, year = 1, year + 1
            state["year"], state["month"] = year, month
            state["date"], state["slot"], state["time"] = None, None, ""
            draw_calendar()
            show_times()
            update_summary()

        prev_btn.configure(command=lambda: change_month(-1))
        next_btn.configure(command=lambda: change_month(1))

        def reset_selection(event=None):
            state["date"], state["slot"], state["time"] = None, None, ""
            draw_calendar()
            show_times()
            update_summary()

        def load_counselors(event=None):
            state["counselors"] = self.svc.department_counselors(dept_var.get())
            names = [name for _, name in state["counselors"]]
            counselor_combo.configure(values=names)
            counselor_var.set(names[0] if names else "")
            reset_selection()

        dept_combo.bind("<<ComboboxSelected>>", load_counselors)
        counselor_combo.bind("<<ComboboxSelected>>", reset_selection)

        def book():
            if state["date"] is None or state["slot"] is None:
                messagebox.showinfo("Book", "Pick a date and a time first.", parent=self)
                return
            ok, message = self.svc.book(state["slot"], state["date"].isoformat(), reason.get())
            notify(ok, "Book", message, self)
            if ok:
                reason.delete(0, "end")
            reset_selection()

        book_button.configure(command=book)
        load_counselors()
        return reset_selection

    def tab_my_bookings(self, frame):
        ttk.Label(frame, text="My appointments", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(
            frame, [("id", "#"), ("date", "Date"), ("label", "Time"), ("who", "Counselor"), ("dept", "Department"),
                    ("status", "Status"), ("reason", "Reason")], [35, 120, 150, 130, 240, 75, 150])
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
            tabs.append(("Counselors", self.tab_counselors))
            tabs.append(("Create counselor", self.tab_create_counselor))
        self.notebook(tabs)

    def tab_queue(self, frame):
        own = self.svc.me["role"] == "counselor"
        ttk.Label(frame, text="My appointment queue" if own else "Appointment queue (all counselors)",
                  style="H1.TLabel").pack(anchor="w")
        stats = ttk.Label(frame, text="", style="Muted.TLabel")
        stats.pack(anchor="w", pady=(0, 6))
        wrap, tree = make_tree(
            frame, [("id", "#"), ("date", "Date"), ("label", "Time"), ("who", "Student"), ("counselor", "Counselor"),
                    ("status", "Status"), ("reason", "Reason")], [35, 115, 150, 170, 120, 75, 160])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.queue())
            booked, open_slots, flags = self.svc.stats()
            stats.configure(text="%d booked  |  %d weekly slots  |  %d flagged chats" % (booked, open_slots, flags))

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
        is_admin = self.svc.me["role"] == "admin"
        ttk.Label(frame, text="Availability slots" if is_admin else "My availability slots",
                  style="H1.TLabel").pack(anchor="w", pady=(0, 4))
        ttk.Label(frame, text=HOURS_NOTE, style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
        ttk.Label(frame, text="These are weekly times. Students pick a real date on the booking calendar.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        wrap, tree = make_tree(frame, [("id", "ID"), ("label", "Weekly time"), ("who", "Counselor"),
                                       ("dept", "Department"), ("count", "Upcoming bookings")],
                               [50, 190, 160, 270, 110], height=9)
        wrap.pack(fill="both", expand=True)
        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=10)
        ttk.Label(bar, text="Add slot:").pack(side="left")
        owner_var = tk.StringVar()
        owners = self.svc.counselor_options() if is_admin else []
        if is_admin:
            owner_combo = ttk.Combobox(bar, textvariable=owner_var, values=[label for _, label in owners],
                                       state="readonly", width=42)
            owner_combo.pack(side="left", padx=8)
            if owners:
                owner_var.set(owners[0][1])
        day_var = tk.StringVar(value=DAYS[0])
        time_var = tk.StringVar(value=DAY_TIMES[DAYS[0]][0])
        day_combo = ttk.Combobox(bar, textvariable=day_var, values=DAYS, state="readonly", width=6)
        day_combo.pack(side="left", padx=8)
        time_combo = ttk.Combobox(bar, textvariable=time_var, values=DAY_TIMES[DAYS[0]], state="readonly", width=24)
        time_combo.pack(side="left", padx=(0, 8))

        def on_day(event=None):
            times = DAY_TIMES[day_var.get()]
            time_combo.configure(values=times)
            time_var.set(times[0])

        day_combo.bind("<<ComboboxSelected>>", on_day)

        def refresh():
            fill_tree(tree, self.svc.all_slots())

        def add():
            owner_id = None
            if is_admin:
                owner_id = next((cid for cid, label in owners if label == owner_var.get()), None)
            ok, message = self.svc.add_slot(day_var.get(), time_var.get(), owner_id)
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
        ttk.Label(frame, text="Select a student and open the record, or double-click a row. "
                              "Each record view is written to the audit log.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("id", "Student ID"), ("name", "Name"), ("email", "Email")], [160, 280, 320])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.students())

        def open_record(event=None):
            login_id = selected_value(tree)
            if login_id is None:
                messagebox.showinfo("Students", "Select a student first.", parent=self)
                return
            self.open_student_record(login_id)

        tree.bind("<Double-1>", open_record)
        ttk.Button(frame, text="Open student record", style="Accent.TButton",
                   command=open_record).pack(anchor="w", pady=10)
        return refresh

    def open_student_record(self, login_id):
        ok, data = self.svc.student_record(login_id)
        if not ok:
            messagebox.showerror("Student record", data, parent=self)
            return
        name = dict(data["info"])["Full name"]
        window = tk.Toplevel(self)
        window.title("Student record - " + name)
        window.geometry("860x540")
        window.minsize(700, 420)
        window.configure(bg=BG)
        notebook = ttk.Notebook(window)
        notebook.pack(fill="both", expand=True, padx=14, pady=14)

        info_tab = ttk.Frame(notebook, padding=18)
        notebook.add(info_tab, text="Student info")
        ttk.Label(info_tab, text=name, style="H1.TLabel").pack(anchor="w", pady=(0, 12))
        grid = ttk.Frame(info_tab)
        grid.pack(anchor="w")
        for row, (label, value) in enumerate(data["info"]):
            ttk.Label(grid, text=label, style="Muted.TLabel").grid(row=row, column=0, sticky="w",
                                                                   padx=(0, 28), pady=4)
            ttk.Label(grid, text=value).grid(row=row, column=1, sticky="w", pady=4)

        mood_tab = ttk.Frame(notebook, padding=14)
        notebook.add(mood_tab, text="Mood history")
        ttk.Label(mood_tab, text="Mood history (newest first)", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, mood_tree = make_tree(
            mood_tab, [("at", "When"), ("score", "Score"), ("crisis", "Crisis flag"), ("note", "Note")],
            [160, 70, 90, 440])
        wrap.pack(fill="both", expand=True)
        fill_tree(mood_tree, data["moods"])

        booking_tab = ttk.Frame(notebook, padding=14)
        notebook.add(booking_tab, text="Appointments")
        ttk.Label(booking_tab, text="Appointments (newest first)", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, booking_tree = make_tree(
            booking_tab, [("id", "#"), ("date", "Date"), ("label", "Time"), ("who", "Counselor"), ("status", "Status"),
                          ("reason", "Reason"), ("at", "Booked on")], [30, 110, 135, 200, 70, 120, 90])
        wrap.pack(fill="both", expand=True)
        fill_tree(booking_tree, data["bookings"])

    def tab_counselors(self, frame):
        ttk.Label(frame, text="Guidance counselors by department", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(frame, [("dept", "Department"), ("name", "Counselor"), ("id", "Staff ID"),
                                       ("email", "Email")], [330, 190, 90, 250])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.counselors())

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
        ttk.Label(frame, text="Department").pack(anchor="w", pady=(6, 2))
        department = tk.StringVar(value=DEPARTMENTS[0])
        ttk.Combobox(frame, textvariable=department, values=DEPARTMENTS, state="readonly",
                     width=48).pack(anchor="w")

        def create():
            ok, message = self.svc.create_counselor(*(e.get().strip() for e in entries), department.get())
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
