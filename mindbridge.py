"""
MindBridge Portal - Python port
Requires: pip install cryptography
Demo password for every seeded account: pass123
"""

import base64
import getpass
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import datetime

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAX_FAILED_LOGINS = 5
ROOMS = ["Exam Stress & Burnout", "Loneliness & Homesickness", "General Check-In"]

CRISIS_TERMS = [
    "hopeless", "worthless", "end my life", "ending my life", "want to die", "wanna die",
    "suicide", "suicidal", "self-harm", "self harm", "hurt myself", "kill myself",
    "can't go on", "cant go on", "end it all", "better off dead",
    "magpakamatay", "gusto ko nang mamatay", "ayoko na mabuhay",
]

ADJECTIVES = ["Calm", "Steady", "Quiet", "Bright", "Gentle", "Brave", "Clear", "Kind"]
NOUNS = ["Harbor", "Lantern", "Cedar", "River", "Horizon", "Meadow", "Spark", "Pine"]

# Verify these numbers with the Guidance Center before any demonstration.
HOTLINES = [
    "CIT-U College Guidance Center | guidance@cit.edu | +63 32 411-2000 loc 132 | Mon-Fri 8-12 & 1:30-5, Sat mornings",
    "NCMH Crisis Hotline | 1553 | 0917-899-8727 (verify) | 24/7",
    "Hopeline Philippines | (02) 8804-4673 | 0917-558-4673 (verify) | 24/7",
]


# ---------------------------------------------------------------- models
@dataclass
class Account:
    id: int = 0
    login_id: str = ""
    full_name: str = ""
    email: str = ""
    password_hash: str = ""
    role: str = "student"  # student | counselor | admin
    alias: str = ""


@dataclass
class Mood:
    id: int = 0
    student_id: int = 0
    score: int = 0
    note: str = ""
    crisis: bool = False
    at: str = ""


@dataclass
class Slot:
    id: int = 0
    counselor_id: int = 0
    label: str = ""
    booked: bool = False


@dataclass
class Booking:
    id: int = 0
    student_id: int = 0
    slot_id: int = 0
    reason: str = ""
    status: str = "booked"
    at: str = ""


@dataclass
class AuditRow:
    id: int = 0
    actor_id: int = 0
    event: str = ""
    target: str = ""
    detail: str = ""
    at: str = ""


@dataclass
class Message:  # chat rows hold ONLY an alias
    id: int = 0
    room: str = ""
    alias: str = ""
    body: str = ""
    flagged: bool = False
    reason: str = ""
    state: str = "visible"  # visible | hidden | dismissed
    at: str = ""


# ---------------------------------------------------------------- crypto
class Crypto:
    KEY_FILE = ".mb.key"
    enc_key = b""
    mac_key = b""

    @classmethod
    def init(cls):
        if os.path.exists(cls.KEY_FILE):
            with open(cls.KEY_FILE, "r") as f:
                allkeys = base64.b64decode(f.read().strip())
        else:
            allkeys = secrets.token_bytes(64)
            with open(cls.KEY_FILE, "w") as f:
                f.write(base64.b64encode(allkeys).decode())
        cls.enc_key, cls.mac_key = allkeys[:32], allkeys[32:64]

    @staticmethod
    def random_int(lo, hi):
        return lo + secrets.randbelow(hi - lo)

    @staticmethod
    def hash(password):
        salt = secrets.token_bytes(16)
        h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100000, 32)
        return base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()

    @staticmethod
    def verify(password, stored):
        parts = stored.split("$")
        if len(parts) != 2:
            return False
        try:
            salt = base64.b64decode(parts[0])
            expected = base64.b64decode(parts[1])
        except Exception:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100000, len(expected))
        return hmac.compare_digest(actual, expected)

    @classmethod
    def encrypt(cls, plain):
        """AES-256-CBC + HMAC-SHA256 (encrypt-then-MAC). base64(iv16 + mac32 + cipher)"""
        iv = secrets.token_bytes(16)
        padder = padding.PKCS7(128).padder()
        data = padder.update(plain.encode()) + padder.finalize()
        enc = Cipher(algorithms.AES(cls.enc_key), modes.CBC(iv)).encryptor()
        cipher = enc.update(data) + enc.finalize()
        mac = hmac.new(cls.mac_key, iv + cipher, hashlib.sha256).digest()
        return base64.b64encode(iv + mac + cipher).decode()

    @classmethod
    def decrypt(cls, stored):
        if not stored:
            return ""
        try:
            packed = base64.b64decode(stored)
            iv, mac, cipher = packed[:16], packed[16:48], packed[48:]
            expected = hmac.new(cls.mac_key, iv + cipher, hashlib.sha256).digest()
            if not hmac.compare_digest(expected, mac):
                return "[tampered]"
            dec = Cipher(algorithms.AES(cls.enc_key), modes.CBC(iv)).decryptor()
            data = dec.update(cipher) + dec.finalize()
            unpadder = padding.PKCS7(128).unpadder()
            return (unpadder.update(data) + unpadder.finalize()).decode()
        except Exception:
            return "[unreadable]"


# --------------------------------------------------------------- storage
class Store:
    MAIN_FILE = "mb_main.txt"
    CHAT_FILE = "mb_chat.txt"

    accounts = []
    moods = []
    slots = []
    bookings = []
    audit = []
    messages = []

    @staticmethod
    def _e(v):
        return base64.b64encode(str(v).encode()).decode()

    @staticmethod
    def _d(p, i):
        if i >= len(p) or not p[i]:
            return ""
        return base64.b64decode(p[i]).decode()

    @classmethod
    def _dint(cls, p, i):
        try:
            return int(cls._d(p, i))
        except ValueError:
            return 0

    @classmethod
    def _dbool(cls, p, i):
        return cls._d(p, i) == "True"

    @classmethod
    def _line(cls, code, *fields):
        return code + "".join("|" + cls._e(f) for f in fields)

    @classmethod
    def save_main(cls):
        lines = []
        for a in cls.accounts:
            lines.append(cls._line("A", a.id, a.login_id, a.full_name, a.email, a.password_hash, a.role, a.alias))
        for m in cls.moods:
            lines.append(cls._line("M", m.id, m.student_id, m.score, m.note, m.crisis, m.at))
        for s in cls.slots:
            lines.append(cls._line("S", s.id, s.counselor_id, s.label, s.booked))
        for b in cls.bookings:
            lines.append(cls._line("B", b.id, b.student_id, b.slot_id, b.reason, b.status, b.at))
        for r in cls.audit:
            lines.append(cls._line("L", r.id, r.actor_id, r.event, r.target, r.detail, r.at))
        with open(cls.MAIN_FILE, "w") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))

    @classmethod
    def save_chat(cls):
        lines = [cls._line("C", m.id, m.room, m.alias, m.body, m.flagged, m.reason, m.state, m.at)
                 for m in cls.messages]
        with open(cls.CHAT_FILE, "w") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))

    @classmethod
    def load(cls):
        d, di, db = cls._d, cls._dint, cls._dbool
        if os.path.exists(cls.MAIN_FILE):
            with open(cls.MAIN_FILE) as f:
                for line in f.read().splitlines():
                    if not line:
                        continue
                    t = line.split("|")
                    p = t[1:]
                    if t[0] == "A":
                        cls.accounts.append(Account(di(p, 0), d(p, 1), d(p, 2), d(p, 3), d(p, 4), d(p, 5), d(p, 6)))
                    elif t[0] == "M":
                        cls.moods.append(Mood(di(p, 0), di(p, 1), di(p, 2), d(p, 3), db(p, 4), d(p, 5)))
                    elif t[0] == "S":
                        cls.slots.append(Slot(di(p, 0), di(p, 1), d(p, 2), db(p, 3)))
                    elif t[0] == "B":
                        cls.bookings.append(Booking(di(p, 0), di(p, 1), di(p, 2), d(p, 3), d(p, 4), d(p, 5)))
                    elif t[0] == "L":
                        cls.audit.append(AuditRow(di(p, 0), di(p, 1), d(p, 2), d(p, 3), d(p, 4), d(p, 5)))
        if os.path.exists(cls.CHAT_FILE):
            with open(cls.CHAT_FILE) as f:
                for line in f.read().splitlines():
                    if not line:
                        continue
                    t = line.split("|")
                    p = t[1:]
                    if t[0] == "C":
                        cls.messages.append(Message(di(p, 0), d(p, 1), d(p, 2), d(p, 3), db(p, 4), d(p, 5), d(p, 6), d(p, 7)))


# --------------------------------------------------------------- helpers
failed_logins = {}
me = None
last_post = 0.0


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def next_id(ids):
    return max(list(ids) + [0]) + 1


def log(actor, evt, target, detail):
    Store.audit.append(AuditRow(next_id(a.id for a in Store.audit), actor, evt, target, detail, now()))


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def ask_password(prompt):
    try:
        return getpass.getpass(prompt).strip()
    except EOFError:
        return ""


def has_crisis_term(text):
    lower = (text or "").lower()
    return any(term in lower for term in CRISIS_TERMS)


def new_alias():
    for _ in range(200):
        c = "%s-%s-%d" % (ADJECTIVES[Crypto.random_int(0, len(ADJECTIVES))],
                          NOUNS[Crypto.random_int(0, len(NOUNS))],
                          Crypto.random_int(100, 1000))
        if not any(a.alias == c for a in Store.accounts):
            return c
    return "Peer-%d" % Crypto.random_int(10000, 99999)


def to_int(s):
    try:
        return int(s)
    except ValueError:
        return None


def seed():
    h = Crypto.hash("pass123")
    Store.accounts += [
        Account(1, "18-3374-28", "Synthetic Student 1", "student1@cit.edu", h, "student", "Calm-Harbor-412"),
        Account(2, "21-0589-617", "Synthetic Student 2", "student2@cit.edu", h, "student", "Steady-Cedar-809"),
        Account(3, "GC-001", "Guidance Counselor", "counselor1@cit.edu", h, "counselor"),
        Account(4, "GC-ADMIN-01", "Guidance Admin", "admin1@cit.edu", h, "admin"),
    ]
    labels = ["Mon 09:00 AM - 09:45 AM", "Mon 10:00 AM - 10:45 AM", "Tue 02:00 PM - 02:45 PM",
              "Wed 09:00 AM - 09:45 AM", "Sat 09:00 AM - 09:45 AM"]
    for i, lab in enumerate(labels):
        Store.slots.append(Slot(i + 1, 3, lab, False))
    Store.messages.append(Message(1, ROOMS[0], "Calm-Harbor-412", "Midterms week is heavy, short breaks help.", False, "", "visible", now()))
    Store.messages.append(Message(2, ROOMS[2], "Steady-Cedar-809", "Checking in for the week.", False, "", "visible", now()))
    Store.save_main()
    Store.save_chat()


# ----------------------------------------------------------------- entry
def role_menu():
    """Top-level selection: student/patient vs guidance counselor/admin."""
    print("\n========================================")
    print("            MINDBRIDGE PORTAL           ")
    print("========================================")
    print("Who are you?")
    print("1. Student / Patient")
    print("2. Guidance Counselor / Admin")
    print("0. Exit")
    choice = ask("Select: ")

    if choice == "1":
        student_entry()
    elif choice == "2":
        login(True)
    elif choice == "0":
        return False
    return True


def student_entry():
    print("\n--- STUDENT / PATIENT ---")
    print("1. Login")
    print("2. Register")
    print("0. Back")
    choice = ask("Select: ")
    if choice == "1":
        login(False)
    elif choice == "2":
        register()


def login(staff):
    global me
    print("\n--- GUIDANCE STAFF LOGIN (Counselor / Admin) ---" if staff else "\n--- STUDENT LOGIN ---")
    id_ = ask("Staff ID: " if staff else "Student ID: ")
    password = ask_password("Password: ")
    key = id_.lower()

    fails = failed_logins.get(key, 0)
    if fails >= MAX_FAILED_LOGINS:
        print("[LOCKED] Too many failed attempts. Restart the program to try again.")
        return

    acct = None
    for a in Store.accounts:
        role_ok = a.role != "student" if staff else a.role == "student"
        if role_ok and a.login_id.lower() == id_.lower():
            acct = a
            break

    if acct is None or not Crypto.verify(password, acct.password_hash):
        failed_logins[key] = fails + 1
        log(0, "LOGIN_FAILED", id_, "")
        Store.save_main()
        print("[ACCESS DENIED] Invalid ID or password.")
        return

    failed_logins.pop(key, None)
    if acct.role == "student" and not acct.alias:
        acct.alias = new_alias()

    me = acct
    log(acct.id, "LOGIN", acct.login_id, acct.role)
    Store.save_main()
    print("\n[LOGIN SUCCESS] Welcome, %s (%s)" % (acct.full_name, acct.role))


def register():
    global me
    print("\n--- STUDENT REGISTRATION ---")
    id_ = ask("Student ID: ")
    name = ask("Full Name : ")
    email = ask("Email     : ").lower()
    password = ask_password("Password (min 8 chars): ")

    if not id_ or not name or not email:
        print("All fields are required.")
        return
    if len(password) < 8:
        print("Password must be at least 8 characters.")
        return
    if any(a.login_id.lower() == id_.lower() for a in Store.accounts):
        print("That ID is already registered.")
        return
    if any(a.email == email for a in Store.accounts):
        print("That email is already registered.")
        return

    acct = Account(max(a.id for a in Store.accounts) + 1, id_, name, email,
                   Crypto.hash(password), "student", new_alias())
    Store.accounts.append(acct)
    me = acct
    log(acct.id, "REGISTER", acct.alias, "Student " + id_)
    Store.save_main()
    print("\n[REGISTERED & LOGGED IN] Your anonymous chat alias is: " + acct.alias)


def logout():
    global me
    if me:
        log(me.id, "LOGOUT", me.login_id, "")
    Store.save_main()
    print("[LOGGED OUT]")
    me = None


# --------------------------------------------------------------- student
def student_menu():
    s = me
    print("\n========================================")
    print("          MINDBRIDGE - STUDENT          ")
    print("========================================")
    print("ID: %s | %s | Alias: %s" % (s.login_id, s.full_name, s.alias))

    active = sum(1 for b in Store.bookings if b.student_id == s.id and b.status == "booked")
    if active > 0:
        print("Reminder: you have %d upcoming appointment(s). See option 4." % active)

    print("----------------------------------------")
    print("1. Log mood (encrypted note)")
    print("2. Mood history")
    print("3. Book an appointment")
    print("4. My appointments / cancel")
    print("5. Anonymous peer chat")
    print("6. Crisis & support hotlines")
    print("9. Logout")

    choice = ask("Choice: ")
    if choice == "1":
        log_mood(s)
    elif choice == "2":
        mood_history(s)
    elif choice == "3":
        book_slot(s)
    elif choice == "4":
        my_bookings(s)
    elif choice == "5":
        peer_chat(s)
    elif choice == "6":
        show_hotlines()
    elif choice == "9":
        logout()


def log_mood(s):
    score = to_int(ask("Mood score (1 = very low ... 5 = great): "))
    if score is None or score < 1 or score > 5:
        print("Score must be 1 to 5.")
        return
    note = ask("Optional note: ")
    if len(note) > 500:
        print("Notes are limited to 500 characters.")
        return

    crisis = score <= 2 or has_crisis_term(note)
    Store.moods.append(Mood(next_id(m.id for m in Store.moods), s.id, score,
                            Crypto.encrypt(note) if note else "", crisis, now()))
    Store.save_main()
    print("Mood saved.")

    if crisis:
        print("\nYou are not alone. If things feel heavy, please reach out now.")
        show_hotlines()


def mood_history(s):
    lst = sorted((m for m in Store.moods if m.student_id == s.id), key=lambda m: -m.id)[:14]
    print("\n--- Recent moods (newest first) ---")
    if not lst:
        print("No entries yet.")
        return
    for m in lst:
        note = " | " + Crypto.decrypt(m.note) if m.note else ""
        print("%s | %s %d/5%s" % (m.at, ("#" * m.score).ljust(5), m.score, note))
    print("Average of shown entries: %.1f/5" % (sum(m.score for m in lst) / len(lst)))


def find_slot(slot_id):
    return next((x for x in Store.slots if x.id == slot_id), None)


def book_slot(s):
    if sum(1 for b in Store.bookings if b.student_id == s.id and b.status == "booked") >= 2:
        print("You already have 2 upcoming appointments. Cancel one first.")
        return

    open_slots = sorted((x for x in Store.slots if not x.booked), key=lambda x: x.id)
    print("\n--- Open slots ---")
    if not open_slots:
        print("No open slots right now.")
        return
    for x in open_slots:
        c = next((a for a in Store.accounts if a.id == x.counselor_id), None)
        print("%d: %s (%s)" % (x.id, x.label, c.full_name if c else "Counselor"))

    slot_id = to_int(ask("Slot ID to book (Enter to cancel): "))
    if slot_id is None:
        return
    reason = ask("Reason (3-300 chars): ")
    if len(reason) < 3 or len(reason) > 300:
        print("Please give a reason of 3-300 characters.")
        return

    slot = next((x for x in Store.slots if x.id == slot_id and not x.booked), None)
    if slot is None:
        print("That slot is not available.")
        return

    slot.booked = True
    b = Booking(next_id(x.id for x in Store.bookings), s.id, slot.id, Crypto.encrypt(reason), "booked", now())
    Store.bookings.append(b)
    log(s.id, "BOOK", "booking:%d" % b.id, "slot:%d" % slot.id)
    Store.save_main()
    print("Appointment booked: " + slot.label)


def my_bookings(s):
    mine = sorted((b for b in Store.bookings if b.student_id == s.id), key=lambda b: -b.id)
    print("\n--- My appointments ---")
    if not mine:
        print("None yet.")
        return
    for b in mine:
        slot = find_slot(b.slot_id)
        print("#%d | %s | %s | %s" % (b.id, slot.label if slot else "slot %d" % b.slot_id,
                                      b.status, Crypto.decrypt(b.reason)))

    bid = to_int(ask("Appointment # to cancel (Enter to skip): "))
    if bid is None:
        return
    target = next((b for b in Store.bookings if b.id == bid and b.student_id == s.id and b.status == "booked"), None)
    if target is None:
        print("That appointment cannot be cancelled.")
        return

    target.status = "cancelled"
    freed = find_slot(target.slot_id)
    if freed:
        freed.booked = False
    log(s.id, "CANCEL", "booking:%d" % target.id, "")
    Store.save_main()
    print("Cancelled.")


def peer_chat(s):
    global last_post
    import time

    print("\n--- Peer support rooms ---")
    for i, r in enumerate(ROOMS):
        print("%d. %s" % (i + 1, r))

    r = to_int(ask("Room (Enter to go back): "))
    if r is None or r < 1 or r > len(ROOMS):
        return
    room = ROOMS[r - 1]

    print("\n--- %s --- (you appear as %s)" % (room, s.alias))
    recent = [x for x in Store.messages if x.room == room and x.state != "hidden"]
    for m in sorted(recent, key=lambda x: x.id)[-15:]:
        print("#%d %s: %s" % (m.id, m.alias, m.body))

    text = ask("Type a message, 'r <id>' to report, or Enter to leave: ")
    if not text:
        return

    if text.lower().startswith("r ") and to_int(text[2:].strip()) is not None:
        report_id = to_int(text[2:].strip())
        reported = next((x for x in Store.messages if x.id == report_id and x.state == "visible"), None)
        if reported is None:
            print("Message not found.")
            return
        reported.flagged = True
        if not reported.reason:
            reported.reason = "Peer report"
        elif "Peer report" not in reported.reason:
            reported.reason += "; Peer report"
        Store.save_chat()
        print("Reported. A counselor will review it.")
        return

    if time.time() - last_post < 3:
        print("Please wait a few seconds between messages.")
        return
    if len(text) > 500:
        print("Messages are limited to 500 characters.")
        return

    flagged = has_crisis_term(text)
    Store.messages.append(Message(next_id(x.id for x in Store.messages), room, s.alias, text,
                                  flagged, "Crisis keyword" if flagged else "", "visible", now()))
    last_post = time.time()
    Store.save_chat()
    print("Posted.")

    if flagged:
        print("\nIf you are struggling, please reach out now:")
        show_hotlines()


def show_hotlines():
    print("\n--- Crisis & support resources ---")
    for h in HOTLINES:
        print(h)
    print("Emergency: 911. MindBridge is not a clinical or emergency service.")


# ----------------------------------------------------------------- staff
def staff_menu():
    u = me
    booked = sum(1 for b in Store.bookings if b.status == "booked")
    open_ = sum(1 for x in Store.slots if not x.booked)
    flags = sum(1 for m in Store.messages if m.flagged and m.state == "visible")

    print("\n========================================")
    print("          MINDBRIDGE - STAFF            ")
    print("========================================")
    print("%s | %s | %s" % (u.login_id, u.full_name, u.role.upper()))
    print("%d booked | %d open slots | %d flagged chats" % (booked, open_, flags))
    print("----------------------------------------")
    print("1. Appointment queue / mark completed")
    print("2. Add availability slot")
    print("3. Review flagged chat / audited alias reveal")
    print("4. Audit log")
    print("5. Registered students")
    if u.role == "admin":
        print("6. Create counselor account")
    print("9. Logout")

    choice = ask("Choice: ")
    if choice == "1":
        queue()
    elif choice == "2":
        add_slot(u)
    elif choice == "3":
        review_flags(u)
    elif choice == "4":
        show_audit()
    elif choice == "5":
        list_students()
    elif choice == "6" and u.role == "admin":
        create_counselor(u)
    elif choice == "9":
        logout()


def queue():
    print("\n--- Appointment queue ---")
    ordered = sorted(Store.bookings, key=lambda b: (0 if b.status == "booked" else 1, -b.id))
    for b in ordered:
        slot = find_slot(b.slot_id)
        st = next((a for a in Store.accounts if a.id == b.student_id), None)
        who = "%s %s" % (st.login_id, st.full_name) if st else "student %d" % b.student_id
        print("#%d | %s | %s | %s | %s" % (b.id, slot.label if slot else "slot %d" % b.slot_id,
                                            who, b.status, Crypto.decrypt(b.reason)))

    bid = to_int(ask("Appointment # to mark completed (Enter to skip): "))
    if bid is None:
        return
    target = next((b for b in Store.bookings if b.id == bid and b.status == "booked"), None)
    if target is None:
        print("Only booked appointments can be completed.")
        return
    target.status = "completed"
    log(me.id, "COMPLETE", "booking:%d" % bid, "")
    Store.save_main()
    print("Marked completed.")


def add_slot(u):
    label = ask("New slot (e.g. Thu 10:00 AM - 10:45 AM): ")
    if len(label) < 3:
        return
    Store.slots.append(Slot(next_id(x.id for x in Store.slots), u.id, label, False))
    Store.save_main()
    print("Slot added.")


def review_flags(u):
    print("\n--- Flagged messages ---")
    flagged = sorted((m for m in Store.messages if m.flagged and m.state == "visible"), key=lambda m: -m.id)
    if not flagged:
        print("Nothing needs review.")
    for m in flagged:
        print("#%d [%s] %s: %s | %s" % (m.id, m.room, m.alias, m.body, m.reason))

    cmd = ask("Action: 'reveal <id>', 'hide <id>', 'dismiss <id>' (Enter to skip): ")
    parts = cmd.split(None, 1)
    if len(parts) < 2 or to_int(parts[1].strip()) is None:
        return
    mid = to_int(parts[1].strip())

    msg = next((m for m in Store.messages if m.id == mid and m.flagged), None)
    if msg is None:
        print("Flagged message not found.")
        return

    verb = parts[0].lower()
    if verb in ("hide", "dismiss"):
        msg.state = "hidden" if verb == "hide" else "dismissed"
        Store.save_chat()
        log(u.id, "FLAG_" + verb.upper(), "message:%d" % mid, "")
        Store.save_main()
        print("Message " + msg.state + ".")
    elif verb == "reveal":
        reason = ask("Reason for welfare check (min 10 chars): ")
        if len(reason) < 10:
            print("Reveal cancelled: a reason is required.")
            return
        if ask("Type YES to confirm this is a welfare check: ") != "YES":
            print("Reveal cancelled.")
            return

        student = next((a for a in Store.accounts if a.role == "student" and a.alias == msg.alias), None)
        log(u.id, "ALIAS_REVEAL", "message:%d alias:%s" % (mid, msg.alias), reason)
        Store.save_main()
        if student is None:
            print("No account matches that alias.")
            return
        print("AUDITED REVEAL -> %s = %s | %s | %s" % (msg.alias, student.login_id, student.full_name, student.email))


def show_audit():
    print("\n--- Audit log (latest 25) ---")
    for a in sorted(Store.audit, key=lambda x: -x.id)[:25]:
        print("%s | %s | %s | %s" % (a.at, a.event, a.target, a.detail))


def list_students():
    print("\n--- Registered students ---")
    for a in sorted((x for x in Store.accounts if x.role == "student"), key=lambda x: x.id):
        print("%s | %s | %s" % (a.login_id, a.full_name, a.email))


def create_counselor(admin):
    id_ = ask("Counselor staff ID: ")
    name = ask("Full name: ")
    email = ask("Email: ").lower()
    password = ask_password("Temporary password (min 8): ")
    if not id_ or not name or len(password) < 8:
        print("ID, name and a password of 8+ characters are required.")
        return
    if any(a.login_id.lower() == id_.lower() for a in Store.accounts):
        print("That ID already exists.")
        return

    c = Account(max(a.id for a in Store.accounts) + 1, id_, name, email, Crypto.hash(password), "counselor")
    Store.accounts.append(c)
    log(admin.id, "COUNSELOR_CREATE", "account:%d" % c.id, id_)
    Store.save_main()
    print("Counselor account created.")


# ------------------------------------------------------------------ main
def main():
    Crypto.init()
    Store.load()
    if not Store.accounts:
        seed()

    running = True
    while running:
        if me is None:
            running = role_menu()
        elif me.role == "student":
            student_menu()
        else:
            staff_menu()
    print("Goodbye.")


if __name__ == "__main__":
    main()
