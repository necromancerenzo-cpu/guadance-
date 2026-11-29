import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import mindbridge as mb
from mindbridge_service import MindBridgeService

BG = "#f4f7f6"
CARD = "#ffffff"
ACCENT = "#2f7d6d"
ACCENT_DARK = "#235e52"
TEXT = "#1f2d2a"
MUTED = "#6b7b77"
DANGER = "#b3392f"


def make_tree(parent, columns, widths, height=10):
    wrap = ttk.Frame(parent)
    tree = ttk.Treeview(wrap, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode="browse")
    for (cid, head), w in zip(columns, widths):
        tree.heading(cid, text=head)
        tree.column(cid, width=w, anchor="w", stretch=True)
    sb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return wrap, tree


def fill_tree(tree, rows):
    tree.delete(*tree.get_children())
    for r in rows:
        tree.insert("", "end", values=r)


def selected_value(tree, index=0):
    sel = tree.selection()
    if not sel:
        return None
    return tree.item(sel[0], "values")[index]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.svc = MindBridgeService()
        self.title("MindBridge Portal")
        self.geometry("960x640")
        self.minsize(820, 560)
        self.configure(bg=BG)
        self._style()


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


    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=CARD)
        s.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        s.configure("Card.TLabel", background=CARD, foreground=TEXT, font=("Segoe UI", 10))
        s.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        s.configure("H1.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 16, "bold"))
        s.configure("TButton", font=("Segoe UI", 10), padding=6)
        s.configure("Accent.TButton", background=ACCENT, foreground="white", font=("Segoe UI", 10, "bold"),
                    padding=8)
        s.map("Accent.TButton", background=[("active", ACCENT_DARK)])
        s.configure("Danger.TButton", foreground=DANGER, font=("Segoe UI", 10, "bold"), padding=6)
        s.configure("TNotebook", background=BG)
        s.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 10))
        s.configure("Treeview", rowheight=26, font=("Segoe UI", 10))
        s.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        s.configure("TRadiobutton", background=CARD, font=("Segoe UI", 10))

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def set_user_header(self, text=None):
        if text:
            self.user_label.configure(text=text)
            self.user_label.pack(side="right", padx=(0, 18))
            self.logout_btn.pack(side="right", padx=8)
        else:
            self.user_label.pack_forget()
            self.logout_btn.pack_forget()

    def card(self, width=420):
        outer = tk.Frame(self.body, bg=BG)
        outer.pack(expand=True)
        card = tk.Frame(outer, bg=CARD, padx=32, pady=28, highlightthickness=1, highlightbackground="#dbe4e1")
        card.pack()
        return card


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

    def _field(self, parent, label, show=None):
        tk.Label(parent, text=label, bg=CARD, fg=MUTED, anchor="w").pack(fill="x", pady=(8, 2))
        e = ttk.Entry(parent, width=36, show=show or "")
        e.pack(fill="x")
        return e

    def show_login(self, staff):
        self.clear()
        card = self.card()
        title = "Guidance Staff Login" if staff else "Student Login"
        tk.Label(card, text=title, bg=CARD, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(pady=(0, 6))
        if staff:
            tk.Label(card, text="Counselors and admins sign in here.", bg=CARD, fg=MUTED).pack()
        id_entry = self._field(card, "Staff ID" if staff else "Student ID")
        pw_entry = self._field(card, "Password", show="*")
        id_entry.focus_set()

        def submit(event=None):
            ok, msg = self.svc.login(staff, id_entry.get().strip(), pw_entry.get().strip())
            if not ok:
                messagebox.showerror("Access denied", msg, parent=self)
                pw_entry.delete(0, "end")
                return
            self.after_auth()

        pw_entry.bind("<Return>", submit)
        id_entry.bind("<Return>", lambda e: pw_entry.focus_set())
        ttk.Button(card, text="Login", style="Accent.TButton", command=submit).pack(fill="x", pady=(18, 6))
        ttk.Button(card, text="Back",
                   command=self.show_role if staff else self.show_student_auth).pack(fill="x")

    def show_register(self):
        self.clear()
        card = self.card()
        tk.Label(card, text="Student Registration", bg=CARD, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(pady=(0, 6))
        id_e = self._field(card, "Student ID")
        name_e = self._field(card, "Full name")
        email_e = self._field(card, "Email")
        pw_e = self._field(card, "Password (min 8 characters)", show="*")

        def submit():
            ok, msg = self.svc.register(id_e.get().strip(), name_e.get().strip(),
                                        email_e.get().strip(), pw_e.get().strip())
            if not ok:
                messagebox.showerror("Registration", msg, parent=self)
                return
            messagebox.showinfo("Registered", msg, parent=self)
            self.after_auth()

        ttk.Button(card, text="Create account", style="Accent.TButton", command=submit).pack(fill="x", pady=(18, 6))
        ttk.Button(card, text="Back", command=self.show_student_auth).pack(fill="x")

    def after_auth(self):
        me = self.svc.me
        self.set_user_header("%s  |  %s" % (me.full_name, me.role.upper()))
        if me.role == "student":
            self.show_student_home()
        else:
            self.show_staff_home()

    def logout(self):
        self.svc.logout()
        self.show_role()


    def show_hotlines_popup(self, intro=None):
        text = (intro + "\n\n" if intro else "") + "\n".join(mb.HOTLINES) + \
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
            idx = nb.index(nb.select())
            fn = refreshers[idx]
            if fn:
                fn()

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

    def tab_mood(self, f):
        ttk.Label(f, text="How are you feeling?", style="H1.TLabel").pack(anchor="w")
        ttk.Label(f, text="1 = very low ... 5 = great. Notes are stored encrypted.", style="Muted.TLabel").pack(anchor="w", pady=(0, 10))

        score = tk.IntVar(value=3)
        row = ttk.Frame(f, style="Card.TFrame", padding=10)
        row.pack(anchor="w")
        for i, lab in enumerate(["1 Very low", "2 Low", "3 Okay", "4 Good", "5 Great"], start=1):
            ttk.Radiobutton(row, text=lab, value=i, variable=score).pack(side="left", padx=8)

        ttk.Label(f, text="Optional note (max 500 characters)").pack(anchor="w", pady=(14, 4))
        note = tk.Text(f, height=6, width=70, font=("Segoe UI", 10), relief="solid", borderwidth=1)
        note.pack(anchor="w")

        def save():
            ok, msg, crisis = self.svc.log_mood(score.get(), note.get("1.0", "end-1c"))
            if not ok:
                messagebox.showerror("Mood", msg, parent=self)
                return
            note.delete("1.0", "end")
            score.set(3)
            if crisis:
                self.show_hotlines_popup("You are not alone. If things feel heavy, please reach out now.")
            else:
                messagebox.showinfo("Mood", msg, parent=self)

        ttk.Button(f, text="Save mood", style="Accent.TButton", command=save).pack(anchor="w", pady=14)
        return None

    def tab_history(self, f):
        ttk.Label(f, text="Recent moods (newest first)", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(f, [("at", "When"), ("score", "Score"), ("note", "Note")], [170, 80, 560])
        wrap.pack(fill="both", expand=True)
        avg = ttk.Label(f, text="", style="Muted.TLabel")
        avg.pack(anchor="w", pady=(8, 0))

        def refresh():
            rows = self.svc.mood_history()
            fill_tree(tree, [(at, "%d/5" % s, n) for at, s, n in rows])
            avg.configure(text=("Average of shown entries: %.1f/5" % (sum(r[1] for r in rows) / len(rows)))
                          if rows else "No entries yet.")
        return refresh

    def tab_book(self, f):
        ttk.Label(f, text="Open appointment slots", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(f, [("id", "ID"), ("label", "Time"), ("who", "Counselor")], [60, 320, 260], height=8)
        wrap.pack(fill="x")
        ttk.Label(f, text="Reason for visit (3-300 characters)").pack(anchor="w", pady=(12, 4))
        reason = ttk.Entry(f, width=80)
        reason.pack(anchor="w")
        info = ttk.Label(f, text="", style="Muted.TLabel")
        info.pack(anchor="w", pady=(6, 0))

        def refresh():
            fill_tree(tree, self.svc.open_slots())
            info.configure(text="Active appointments: %d / 2" % self.svc.active_booking_count())

        def book():
            sid = selected_value(tree)
            if sid is None:
                messagebox.showinfo("Book", "Select a slot first.", parent=self)
                return
            ok, msg = self.svc.book(int(sid), reason.get())
            (messagebox.showinfo if ok else messagebox.showerror)("Book", msg, parent=self)
            if ok:
                reason.delete(0, "end")
            refresh()

        ttk.Button(f, text="Book selected slot", style="Accent.TButton", command=book).pack(anchor="w", pady=12)
        return refresh

    def tab_my_bookings(self, f):
        ttk.Label(f, text="My appointments", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(f, [("id", "#"), ("label", "Time"), ("status", "Status"), ("reason", "Reason")],
                               [50, 220, 100, 400])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.my_bookings())

        def cancel():
            bid = selected_value(tree)
            if bid is None:
                messagebox.showinfo("Cancel", "Select an appointment first.", parent=self)
                return
            if not messagebox.askyesno("Cancel", "Cancel appointment #%s?" % bid, parent=self):
                return
            ok, msg = self.svc.cancel_booking(int(bid))
            (messagebox.showinfo if ok else messagebox.showerror)("Cancel", msg, parent=self)
            refresh()

        ttk.Button(f, text="Cancel selected", style="Danger.TButton", command=cancel).pack(anchor="w", pady=10)
        return refresh

    def tab_chat(self, f):
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="Anonymous peer chat", style="H1.TLabel").pack(side="left")
        room = tk.StringVar(value=mb.ROOMS[0])
        combo = ttk.Combobox(top, textvariable=room, values=mb.ROOMS, state="readonly", width=30)
        combo.pack(side="right")
        ttk.Label(f, text="You appear as: %s" % self.svc.me.alias, style="Muted.TLabel").pack(anchor="w", pady=(4, 8))

        wrap, tree = make_tree(f, [("id", "#"), ("alias", "Alias"), ("body", "Message")], [50, 180, 560])
        wrap.pack(fill="both", expand=True)

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(10, 0))
        entry = ttk.Entry(bar)
        entry.pack(side="left", fill="x", expand=True)

        def refresh(event=None):
            fill_tree(tree, self.svc.chat_messages(room.get()))
            kids = tree.get_children()
            if kids:
                tree.see(kids[-1])

        def send(event=None):
            ok, msg, crisis = self.svc.post_message(room.get(), entry.get())
            if not ok:
                messagebox.showinfo("Chat", msg, parent=self)
                return
            entry.delete(0, "end")
            refresh()
            if crisis:
                self.show_hotlines_popup("If you are struggling, please reach out now.")

        def report():
            mid = selected_value(tree)
            if mid is None:
                messagebox.showinfo("Report", "Select a message to report.", parent=self)
                return
            if messagebox.askyesno("Report", "Report message #%s to a counselor?" % mid, parent=self):
                ok, msg = self.svc.report_message(int(mid))
                (messagebox.showinfo if ok else messagebox.showerror)("Report", msg, parent=self)

        entry.bind("<Return>", send)
        combo.bind("<<ComboboxSelected>>", refresh)
        ttk.Button(bar, text="Send", style="Accent.TButton", command=send).pack(side="left", padx=6)
        ttk.Button(bar, text="Report selected", command=report).pack(side="left")
        ttk.Button(bar, text="Refresh", command=refresh).pack(side="left", padx=6)
        return refresh

    def tab_hotlines(self, f):
        ttk.Label(f, text="Crisis & support resources", style="H1.TLabel").pack(anchor="w", pady=(0, 10))
        for h in mb.HOTLINES:
            box = tk.Frame(f, bg=CARD, padx=14, pady=10, highlightthickness=1, highlightbackground="#dbe4e1")
            box.pack(fill="x", pady=5)
            tk.Label(box, text=h, bg=CARD, fg=TEXT, anchor="w", justify="left", wraplength=800).pack(fill="x")
        ttk.Label(f, text="Emergency: 911. MindBridge is not a clinical or emergency service.",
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
        if self.svc.me.role == "admin":
            tabs.append(("Create counselor", self.tab_create_counselor))
        self.notebook(tabs)

    def stats_label(self, f):
        lab = ttk.Label(f, text="", style="Muted.TLabel")
        lab.pack(anchor="w", pady=(0, 6))
        return lab

    def update_stats(self, lab):
        b, o, fl = self.svc.stats()
        lab.configure(text="%d booked  |  %d open slots  |  %d flagged chats" % (b, o, fl))

    def tab_queue(self, f):
        ttk.Label(f, text="Appointment queue", style="H1.TLabel").pack(anchor="w")
        stats = self.stats_label(f)
        wrap, tree = make_tree(f, [("id", "#"), ("label", "Time"), ("who", "Student"), ("status", "Status"),
                                   ("reason", "Reason")], [50, 190, 210, 90, 260])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.queue())
            self.update_stats(stats)

        def complete():
            bid = selected_value(tree)
            if bid is None:
                messagebox.showinfo("Appointments", "Select an appointment first.", parent=self)
                return
            ok, msg = self.svc.complete_booking(int(bid))
            (messagebox.showinfo if ok else messagebox.showerror)("Appointments", msg, parent=self)
            refresh()

        ttk.Button(f, text="Mark selected completed", style="Accent.TButton", command=complete).pack(anchor="w", pady=10)
        return refresh

    def tab_slots(self, f):
        ttk.Label(f, text="Availability slots", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(f, [("id", "ID"), ("label", "Time"), ("who", "Counselor"), ("state", "State")],
                               [60, 300, 220, 100], height=9)
        wrap.pack(fill="both", expand=True)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=10)
        ttk.Label(bar, text="New slot:").pack(side="left")
        entry = ttk.Entry(bar, width=40)
        entry.pack(side="left", padx=8)
        entry.insert(0, "Thu 10:00 AM - 10:45 AM")

        def refresh():
            fill_tree(tree, self.svc.all_slots())

        def add():
            ok, msg = self.svc.add_slot(entry.get())
            (messagebox.showinfo if ok else messagebox.showerror)("Availability", msg, parent=self)
            refresh()

        ttk.Button(bar, text="Add slot", style="Accent.TButton", command=add).pack(side="left")
        return refresh

    def tab_flags(self, f):
        ttk.Label(f, text="Flagged peer-chat messages", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(f, [("id", "#"), ("room", "Room"), ("alias", "Alias"), ("body", "Message"),
                                   ("reason", "Reason")], [50, 170, 150, 300, 130])
        wrap.pack(fill="both", expand=True)
        result = ttk.Label(f, text="", style="Muted.TLabel")
        result.pack(anchor="w", pady=(6, 0))

        def refresh():
            fill_tree(tree, self.svc.flagged())

        def moderate(action):
            mid = selected_value(tree)
            if mid is None:
                messagebox.showinfo("Flagged", "Select a message first.", parent=self)
                return
            ok, msg = self.svc.moderate(int(mid), action)
            result.configure(text=msg)
            refresh()

        def reveal():
            mid = selected_value(tree)
            if mid is None:
                messagebox.showinfo("Flagged", "Select a message first.", parent=self)
                return
            reason = simpledialog.askstring("Welfare check", "Reason for welfare check (min 10 characters):",
                                            parent=self)
            if reason is None:
                return
            if len(reason.strip()) < 10:
                messagebox.showerror("Reveal cancelled", "A reason of at least 10 characters is required.", parent=self)
                return
            if not messagebox.askyesno("Confirm", "This reveal is permanently recorded in the audit log.\n"
                                       "Confirm this is a welfare check?", parent=self):
                return
            ok, msg = self.svc.reveal(int(mid), reason)
            if ok:
                messagebox.showinfo("Audited reveal", msg, parent=self)
            else:
                messagebox.showerror("Reveal", msg, parent=self)

        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=8)
        ttk.Button(bar, text="Hide message", command=lambda: moderate("hide")).pack(side="left")
        ttk.Button(bar, text="Dismiss flag", command=lambda: moderate("dismiss")).pack(side="left", padx=8)
        ttk.Button(bar, text="Reveal student (audited)", style="Danger.TButton", command=reveal).pack(side="left")
        ttk.Button(bar, text="Refresh", command=refresh).pack(side="right")
        return refresh

    def tab_audit(self, f):
        ttk.Label(f, text="Audit log (latest 25)", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(f, [("at", "When"), ("event", "Event"), ("target", "Target"), ("detail", "Detail")],
                               [160, 150, 260, 260])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.audit())
        return refresh

    def tab_students(self, f):
        ttk.Label(f, text="Registered students", style="H1.TLabel").pack(anchor="w", pady=(0, 8))
        wrap, tree = make_tree(f, [("id", "Student ID"), ("name", "Name"), ("email", "Email")], [160, 280, 320])
        wrap.pack(fill="both", expand=True)

        def refresh():
            fill_tree(tree, self.svc.students())
        return refresh

    def tab_create_counselor(self, f):
        ttk.Label(f, text="Create counselor account", style="H1.TLabel").pack(anchor="w", pady=(0, 10))
        entries = []
        for label, show in [("Staff ID", None), ("Full name", None), ("Email", None),
                            ("Temporary password (min 8)", "*")]:
            ttk.Label(f, text=label).pack(anchor="w", pady=(6, 2))
            e = ttk.Entry(f, width=40, show=show or "")
            e.pack(anchor="w")
            entries.append(e)

        def create():
            ok, msg = self.svc.create_counselor(*(e.get().strip() for e in entries))
            (messagebox.showinfo if ok else messagebox.showerror)("Create counselor", msg, parent=self)
            if ok:
                for e in entries:
                    e.delete(0, "end")

        ttk.Button(f, text="Create account", style="Accent.TButton", command=create).pack(anchor="w", pady=14)
        return None


if __name__ == "__main__":
    App().mainloop()
