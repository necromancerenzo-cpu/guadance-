import time

import mindbridge as mb
from mindbridge import Account, Mood, Slot, Booking, Message, Crypto, Store


class MindBridgeService:
    def __init__(self):
        Crypto.init()
        Store.load()
        if not Store.accounts:
            mb.seed()
        self.me = None
        self.last_post = 0.0


    def login(self, staff, login_id, password):
        key = login_id.lower()
        fails = mb.failed_logins.get(key, 0)
        if fails >= mb.MAX_FAILED_LOGINS:
            return False, "Too many failed attempts. Restart the program to try again."

        acct = None
        for a in Store.accounts:
            role_ok = a.role != "student" if staff else a.role == "student"
            if role_ok and a.login_id.lower() == login_id.lower():
                acct = a
                break

        if acct is None or not Crypto.verify(password, acct.password_hash):
            mb.failed_logins[key] = fails + 1
            mb.log(0, "LOGIN_FAILED", login_id, "")
            Store.save_main()
            return False, "Invalid ID or password."

        mb.failed_logins.pop(key, None)
        if acct.role == "student" and not acct.alias:
            acct.alias = mb.new_alias()
        self.me = acct
        mb.log(acct.id, "LOGIN", acct.login_id, acct.role)
        Store.save_main()
        return True, "Welcome, %s (%s)" % (acct.full_name, acct.role)

    def register(self, login_id, name, email, password):
        email = email.lower()
        if not login_id or not name or not email:
            return False, "All fields are required."
        if len(password) < 8:
            return False, "Password must be at least 8 characters."
        if any(a.login_id.lower() == login_id.lower() for a in Store.accounts):
            return False, "That ID is already registered."
        if any(a.email == email for a in Store.accounts):
            return False, "That email is already registered."

        acct = Account(max(a.id for a in Store.accounts) + 1, login_id, name, email,
                       Crypto.hash(password), "student", mb.new_alias())
        Store.accounts.append(acct)
        self.me = acct
        mb.log(acct.id, "REGISTER", acct.alias, "Student " + login_id)
        Store.save_main()
        return True, "Registered. Your anonymous chat alias is: " + acct.alias

    def logout(self):
        if self.me:
            mb.log(self.me.id, "LOGOUT", self.me.login_id, "")
        Store.save_main()
        self.me = None


    def log_mood(self, score, note):
        if score < 1 or score > 5:
            return False, "Score must be 1 to 5.", False
        note = note.strip()
        if len(note) > 500:
            return False, "Notes are limited to 500 characters.", False
        crisis = score <= 2 or mb.has_crisis_term(note)
        Store.moods.append(Mood(mb.next_id(m.id for m in Store.moods), self.me.id, score,
                                Crypto.encrypt(note) if note else "", crisis, mb.now()))
        Store.save_main()
        return True, "Mood saved.", crisis

    def mood_history(self):
        rows = sorted((m for m in Store.moods if m.student_id == self.me.id), key=lambda m: -m.id)[:14]
        return [(m.at, m.score, Crypto.decrypt(m.note) if m.note else "") for m in rows]

    def active_booking_count(self):
        return sum(1 for b in Store.bookings if b.student_id == self.me.id and b.status == "booked")

    def open_slots(self):
        out = []
        for x in sorted((s for s in Store.slots if not s.booked), key=lambda s: s.id):
            c = next((a for a in Store.accounts if a.id == x.counselor_id), None)
            out.append((x.id, x.label, c.full_name if c else "Counselor"))
        return out

    def book(self, slot_id, reason):
        reason = reason.strip()
        if self.active_booking_count() >= 2:
            return False, "You already have 2 upcoming appointments. Cancel one first."
        if len(reason) < 3 or len(reason) > 300:
            return False, "Please give a reason of 3-300 characters."
        slot = next((x for x in Store.slots if x.id == slot_id and not x.booked), None)
        if slot is None:
            return False, "That slot is not available."
        slot.booked = True
        b = Booking(mb.next_id(x.id for x in Store.bookings), self.me.id, slot.id,
                    Crypto.encrypt(reason), "booked", mb.now())
        Store.bookings.append(b)
        mb.log(self.me.id, "BOOK", "booking:%d" % b.id, "slot:%d" % slot.id)
        Store.save_main()
        return True, "Appointment booked: " + slot.label

    def my_bookings(self):
        out = []
        for b in sorted((b for b in Store.bookings if b.student_id == self.me.id), key=lambda b: -b.id):
            slot = next((x for x in Store.slots if x.id == b.slot_id), None)
            out.append((b.id, slot.label if slot else "slot %d" % b.slot_id, b.status, Crypto.decrypt(b.reason)))
        return out

    def cancel_booking(self, booking_id):
        t = next((b for b in Store.bookings
                  if b.id == booking_id and b.student_id == self.me.id and b.status == "booked"), None)
        if t is None:
            return False, "That appointment cannot be cancelled."
        t.status = "cancelled"
        freed = next((x for x in Store.slots if x.id == t.slot_id), None)
        if freed:
            freed.booked = False
        mb.log(self.me.id, "CANCEL", "booking:%d" % t.id, "")
        Store.save_main()
        return True, "Appointment cancelled."


    def chat_messages(self, room):
        rows = [m for m in Store.messages if m.room == room and m.state != "hidden"]
        return [(m.id, m.alias, m.body) for m in sorted(rows, key=lambda m: m.id)[-15:]]

    def post_message(self, room, text):
        text = text.strip()
        if not text:
            return False, "Type a message first.", False
        if time.time() - self.last_post < 3:
            return False, "Please wait a few seconds between messages.", False
        if len(text) > 500:
            return False, "Messages are limited to 500 characters.", False
        flagged = mb.has_crisis_term(text)
        Store.messages.append(Message(mb.next_id(x.id for x in Store.messages), room, self.me.alias, text,
                                      flagged, "Crisis keyword" if flagged else "", "visible", mb.now()))
        self.last_post = time.time()
        Store.save_chat()
        return True, "Posted.", flagged

    def report_message(self, message_id):
        m = next((x for x in Store.messages if x.id == message_id and x.state == "visible"), None)
        if m is None:
            return False, "Message not found."
        m.flagged = True
        if not m.reason:
            m.reason = "Peer report"
        elif "Peer report" not in m.reason:
            m.reason += "; Peer report"
        Store.save_chat()
        return True, "Reported. A counselor will review it."


    def stats(self):
        booked = sum(1 for b in Store.bookings if b.status == "booked")
        open_ = sum(1 for x in Store.slots if not x.booked)
        flags = sum(1 for m in Store.messages if m.flagged and m.state == "visible")
        return booked, open_, flags

    def queue(self):
        out = []
        for b in sorted(Store.bookings, key=lambda b: (0 if b.status == "booked" else 1, -b.id)):
            slot = next((x for x in Store.slots if x.id == b.slot_id), None)
            st = next((a for a in Store.accounts if a.id == b.student_id), None)
            who = "%s %s" % (st.login_id, st.full_name) if st else "student %d" % b.student_id
            out.append((b.id, slot.label if slot else "slot %d" % b.slot_id, who, b.status, Crypto.decrypt(b.reason)))
        return out

    def complete_booking(self, booking_id):
        t = next((b for b in Store.bookings if b.id == booking_id and b.status == "booked"), None)
        if t is None:
            return False, "Only booked appointments can be completed."
        t.status = "completed"
        mb.log(self.me.id, "COMPLETE", "booking:%d" % booking_id, "")
        Store.save_main()
        return True, "Marked completed."

    def all_slots(self):
        out = []
        for x in sorted(Store.slots, key=lambda s: s.id):
            c = next((a for a in Store.accounts if a.id == x.counselor_id), None)
            out.append((x.id, x.label, c.full_name if c else "Counselor", "Booked" if x.booked else "Open"))
        return out

    def add_slot(self, label):
        label = label.strip()
        if len(label) < 3:
            return False, "Enter a slot label, e.g. Thu 10:00 AM - 10:45 AM."
        Store.slots.append(Slot(mb.next_id(x.id for x in Store.slots), self.me.id, label, False))
        Store.save_main()
        return True, "Slot added."

    def flagged(self):
        rows = sorted((m for m in Store.messages if m.flagged and m.state == "visible"), key=lambda m: -m.id)
        return [(m.id, m.room, m.alias, m.body, m.reason) for m in rows]

    def moderate(self, message_id, action):
        m = next((x for x in Store.messages if x.id == message_id and x.flagged), None)
        if m is None:
            return False, "Flagged message not found."
        m.state = "hidden" if action == "hide" else "dismissed"
        Store.save_chat()
        mb.log(self.me.id, "FLAG_" + action.upper(), "message:%d" % message_id, "")
        Store.save_main()
        return True, "Message " + m.state + "."

    def reveal(self, message_id, reason):
        reason = reason.strip()
        if len(reason) < 10:
            return False, "Reveal cancelled: a reason of at least 10 characters is required."
        m = next((x for x in Store.messages if x.id == message_id and x.flagged), None)
        if m is None:
            return False, "Flagged message not found."
        student = next((a for a in Store.accounts if a.role == "student" and a.alias == m.alias), None)
        mb.log(self.me.id, "ALIAS_REVEAL", "message:%d alias:%s" % (message_id, m.alias), reason)
        Store.save_main()
        if student is None:
            return False, "No account matches that alias."
        return True, "%s = %s | %s | %s" % (m.alias, student.login_id, student.full_name, student.email)

    def audit(self):
        return [(a.at, a.event, a.target, a.detail)
                for a in sorted(Store.audit, key=lambda x: -x.id)[:25]]

    def students(self):
        return [(a.login_id, a.full_name, a.email)
                for a in sorted((x for x in Store.accounts if x.role == "student"), key=lambda x: x.id)]

    def create_counselor(self, login_id, name, email, password):
        if self.me.role != "admin":
            return False, "Only admins can create counselor accounts."
        if not login_id or not name or len(password) < 8:
            return False, "ID, name and a password of 8+ characters are required."
        if any(a.login_id.lower() == login_id.lower() for a in Store.accounts):
            return False, "That ID already exists."
        c = Account(max(a.id for a in Store.accounts) + 1, login_id, name, email.lower(),
                    Crypto.hash(password), "counselor")
        Store.accounts.append(c)
        mb.log(self.me.id, "COUNSELOR_CREATE", "account:%d" % c.id, login_id)
        Store.save_main()
        return True, "Counselor account created."
