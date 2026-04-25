"""
╔══════════════════════════════════════════════╗
║      MARCO ROBLOX TOOL  v1.0                 ║
║  Auto Click | Auto Key | Macro Recorder      ║
╚══════════════════════════════════════════════╝
pip install pyautogui pynput
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import threading
import time
import json
import os
import pyautogui
from pynput import keyboard as kb
from pynput import mouse as ms

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

# ══════════════════════════════════════════════
#  THEME
# ══════════════════════════════════════════════
C = {
    "bg":       "#0a0c12",
    "panel":    "#111520",
    "card":     "#161d2e",
    "border":   "#1e2a42",
    "accent":   "#e8455a",
    "accent2":  "#f9a825",
    "accent3":  "#00c4b4",
    "green":    "#00e676",
    "purple":   "#7c4dff",
    "text":     "#e8edf8",
    "sub":      "#5a7099",
    "dim":      "#2a3550",
    "rec":      "#ff1744",
}
F = {
    "title":  ("Segoe UI Black", 13, "bold"),
    "head":   ("Segoe UI Semibold", 10, "bold"),
    "body":   ("Segoe UI", 10),
    "small":  ("Segoe UI", 9),
    "code":   ("Consolas", 10),
    "badge":  ("Segoe UI Black", 8, "bold"),
}

# ══════════════════════════════════════════════
#  GLOBAL STATE
# ══════════════════════════════════════════════
auto_click_running  = False
auto_key_running    = False
recording           = False
click_positions     = []   # (x, y, label)
key_actions         = []   # (key, interval, repeat)
macro_events        = []   # recorded events
click_thread        = None
key_thread          = None
rec_kb_listener     = None
rec_ms_listener     = None
rec_start_time      = 0.0
macro_replay_running = False   # True while macro replay is running
stop_hotkey         = None   # pynput Key or KeyCode
stop_hotkey_label   = "ไม่ได้ตั้ง"
start_hotkey        = None   # pynput Key or KeyCode
start_hotkey_label  = "ไม่ได้ตั้ง"
global_kb_listener  = None
global_f8f9_listener = None   # separate always-on listener for F8/F9

# ══════════════════════════════════════════════
#  WORKERS
# ══════════════════════════════════════════════
def click_worker(positions, interval, repeat, log_fn, stop_check):
    count = 0
    while not stop_check():
        if not positions:
            time.sleep(0.1)
            continue
        for pos in positions:
            if stop_check(): break
            x, y, label = pos
            pyautogui.click(x, y)
            log_fn(f"🖱  คลิก  {label}  ({x}, {y})", "click")
            t = 0.0
            while t < interval and not stop_check():
                time.sleep(0.05); t += 0.05
        count += 1
        if repeat != 0 and count >= repeat:
            log_fn("✅  Auto Click เสร็จสิ้น", "done")
            break

def key_worker(actions, log_fn, stop_check):
    while not stop_check():
        if not actions:
            time.sleep(0.1)
            continue
        for key_str, interval, repeat in actions:
            if stop_check(): break
            reps = int(repeat) if repeat > 0 else 1
            for _ in range(reps if repeat > 0 else 1):
                if stop_check(): break
                pyautogui.press(key_str)
                log_fn(f"⌨  กด  [{key_str}]", "key")
                t = 0.0
                while t < interval and not stop_check():
                    time.sleep(0.05); t += 0.05
        if repeat > 0:
            pass  # finite repeat handled above

def macro_worker(events, log_fn, stop_check):
    """Replay recorded macro events with original timing."""
    if not events:
        return
    base_time = events[0]["time"]
    wall_start = time.time()
    for ev in events:
        if stop_check(): break
        target = wall_start + (ev["time"] - base_time)
        while time.time() < target and not stop_check():
            time.sleep(0.005)
        if stop_check(): break
        kind = ev["type"]
        if kind == "click":
            pyautogui.click(ev["x"], ev["y"])
            log_fn(f"🖱  Replay คลิก ({ev['x']}, {ev['y']})", "click")
        elif kind == "move":
            pyautogui.moveTo(ev["x"], ev["y"])
        elif kind == "key":
            try:
                pyautogui.press(ev["key"])
                log_fn(f"⌨  Replay กด [{ev['key']}]", "key")
            except Exception:
                pass
    log_fn("✅  Macro Replay เสร็จสิ้น", "done")

# ══════════════════════════════════════════════
#  OVERLAY PICKER
# ══════════════════════════════════════════════
def open_picker(root, callback):
    overlay = tk.Toplevel(root)
    overlay.attributes("-fullscreen", True)
    overlay.attributes("-alpha", 0.18)
    overlay.attributes("-topmost", True)
    overlay.configure(bg="#0055ff")

    canvas = tk.Canvas(overlay, bg="#0055ff", highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    canvas.create_text(
        overlay.winfo_screenwidth() // 2,
        overlay.winfo_screenheight() // 2 - 40,
        text="🎯  คลิกที่ตำแหน่งที่ต้องการบันทึก",
        font=("Segoe UI Black", 26, "bold"),
        fill="white"
    )
    canvas.create_text(
        overlay.winfo_screenwidth() // 2,
        overlay.winfo_screenheight() // 2 + 20,
        text="กด  Esc  เพื่อยกเลิก",
        font=("Segoe UI", 16),
        fill="#ccddff"
    )

    # Crosshair that follows mouse
    ch = [None, None]
    def on_motion(event):
        x, y = overlay.winfo_pointerx(), overlay.winfo_pointery()
        if ch[0]: canvas.delete(ch[0])
        if ch[1]: canvas.delete(ch[1])
        ch[0] = canvas.create_line(x-30, y, x+30, y, fill="#00ffcc", width=2)
        ch[1] = canvas.create_line(x, y-30, x, y+30, fill="#00ffcc", width=2)

    overlay.bind("<Motion>", on_motion)

    def on_click(event):
        x = overlay.winfo_pointerx()
        y = overlay.winfo_pointery()
        overlay.destroy()
        callback(x, y)

    def on_esc(event):
        overlay.destroy()
        callback(None, None)

    overlay.bind("<Button-1>", on_click)
    overlay.bind("<Escape>", on_esc)
    overlay.focus_force()


# ══════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════
def lighten(hex_color, amount=30):
    try:
        r = min(255, int(hex_color[1:3], 16) + amount)
        g = min(255, int(hex_color[3:5], 16) + amount)
        b = min(255, int(hex_color[5:7], 16) + amount)
        return f"#{r:02x}{g:02x}{b:02x}"
    except:
        return hex_color

def darken(hex_color, amount=20):
    try:
        r = max(0, int(hex_color[1:3], 16) - amount)
        g = max(0, int(hex_color[3:5], 16) - amount)
        b = max(0, int(hex_color[5:7], 16) - amount)
        return f"#{r:02x}{g:02x}{b:02x}"
    except:
        return hex_color

# ══════════════════════════════════════════════
#  CARD WIDGET
# ══════════════════════════════════════════════
def make_card(parent, title=None, accent=None):
    outer = tk.Frame(parent, bg=C["border"], padx=1, pady=1)
    inner = tk.Frame(outer, bg=C["card"])
    inner.pack(fill="both", expand=True)
    if title:
        title_bar = tk.Frame(inner, bg=darken(C["card"], 5))
        title_bar.pack(fill="x")
        if accent:
            tk.Frame(title_bar, bg=accent, width=3).pack(side="left", fill="y")
        tk.Label(title_bar, text=title, font=F["head"], bg=darken(C["card"], 5),
                 fg=accent or C["text"], padx=10, pady=6).pack(side="left")
    return outer, inner

# ══════════════════════════════════════════════
#  PILL BUTTON
# ══════════════════════════════════════════════
def pill_btn(parent, text, color, cmd, width=None, height=None):
    kw = dict(text=text, bg=color, fg="white", font=F["body"],
              relief="flat", cursor="hand2",
              activebackground=lighten(color, 20), activeforeground="white",
              padx=14, pady=7, bd=0, command=cmd)
    if width:  kw["width"]  = width
    if height: kw["height"] = height
    b = tk.Button(parent, **kw)
    b.bind("<Enter>", lambda e: b.config(bg=lighten(color, 20)))
    b.bind("<Leave>", lambda e: b.config(bg=color))
    return b

# ══════════════════════════════════════════════
#  MAIN APP
# ══════════════════════════════════════════════
class MarcoTool(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Marco Roblox Tool  v2.0")
        self.geometry("900x700")
        self.minsize(820, 600)
        self.configure(bg=C["bg"])
        self._all_stop = False

        # style
        self._style = ttk.Style(self)
        self._style.theme_use("clam")
        self._setup_styles()

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._start_f8f9_listener()  # Global F8/F9 listener (works even when minimized)

    # ── STYLES ─────────────────────────────────
    def _setup_styles(self):
        s = self._style
        s.configure("TNotebook",       background=C["bg"],   borderwidth=0)
        s.configure("TNotebook.Tab",   background=C["panel"], foreground=C["sub"],
                    font=F["head"],    padding=[18, 9],       borderwidth=0)
        s.map("TNotebook.Tab",
              background=[("selected", C["card"])],
              foreground=[("selected", C["text"])])
        s.configure("Treeview",
                    background=C["panel"], foreground=C["text"],
                    fieldbackground=C["panel"], rowheight=30, font=F["body"],
                    borderwidth=0, relief="flat")
        s.configure("Treeview.Heading",
                    background=C["dim"], foreground=C["accent2"],
                    font=F["head"], relief="flat")
        s.map("Treeview", background=[("selected", C["accent"])])
        s.configure("TScrollbar", background=C["dim"], troughcolor=C["panel"],
                    borderwidth=0, arrowcolor=C["sub"])

    # ── TOP HEADER ─────────────────────────────
    def _build_ui(self):
        # === HEADER BAR ===
        hdr = tk.Frame(self, bg=C["panel"], height=60)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        # Logo area
        logo_frame = tk.Frame(hdr, bg=C["accent"], width=8)
        logo_frame.pack(side="left", fill="y")

        tk.Label(hdr, text="⚡", font=("Segoe UI", 20), bg=C["panel"], fg=C["accent"]).pack(side="left", padx=(12,4))
        tk.Label(hdr, text="MARCO", font=("Segoe UI Black", 15, "bold"), bg=C["panel"], fg=C["text"]).pack(side="left")
        tk.Label(hdr, text=" ROBLOX TOOL", font=("Segoe UI", 12), bg=C["panel"], fg=C["sub"]).pack(side="left")

        # === GLOBAL STOP BUTTON ===
        self.master_stop_btn = pill_btn(hdr, "⏹  STOP ALL", C["accent"], self.stop_all, height=1)
        self.master_stop_btn.configure(font=("Segoe UI Black", 11, "bold"), padx=20, pady=8)
        self.master_stop_btn.pack(side="right", padx=(4,16), pady=10)

        # === HOTKEY SETTER (STOP) ===
        hk_frame = tk.Frame(hdr, bg=C["panel"])
        hk_frame.pack(side="right", padx=(0,6), pady=10)

        tk.Label(hk_frame, text="ปุ่มหยุด (Global):", font=F["small"],
                 bg=C["panel"], fg=C["sub"]).pack(side="top", anchor="w")

        hk_row = tk.Frame(hk_frame, bg=C["panel"])
        hk_row.pack(side="top")

        self.hotkey_label_var = tk.StringVar(value="ไม่ได้ตั้ง")
        self.hotkey_display = tk.Label(hk_row, textvariable=self.hotkey_label_var,
                                       font=("Consolas", 10, "bold"),
                                       bg=C["dim"], fg=C["accent2"],
                                       padx=10, pady=4, width=12, anchor="center")
        self.hotkey_display.pack(side="left", padx=(0,4))

        self.set_hk_btn = tk.Button(hk_row, text="ตั้งปุ่ม",
                                     font=F["small"], bg=C["purple"], fg="white",
                                     relief="flat", cursor="hand2", padx=8, pady=4,
                                     command=self.start_hotkey_capture)
        self.set_hk_btn.bind("<Enter>", lambda e: self.set_hk_btn.config(bg=lighten(C["purple"])))
        self.set_hk_btn.bind("<Leave>", lambda e: self.set_hk_btn.config(bg=C["purple"]))
        self.set_hk_btn.pack(side="left")

        clr_btn = tk.Button(hk_row, text="✕",
                             font=F["small"], bg=C["dim"], fg=C["sub"],
                             relief="flat", cursor="hand2", padx=6, pady=4,
                             command=self.clear_hotkey)
        clr_btn.pack(side="left", padx=(2,0))

        # === HOTKEY SETTER (START) ===
        hk_start_frame = tk.Frame(hdr, bg=C["panel"])
        hk_start_frame.pack(side="right", padx=(0,6), pady=10)

        tk.Label(hk_start_frame, text="ปุ่มเริ่ม (Global):", font=F["small"],
                 bg=C["panel"], fg=C["sub"]).pack(side="top", anchor="w")

        hk_start_row = tk.Frame(hk_start_frame, bg=C["panel"])
        hk_start_row.pack(side="top")

        self.start_hotkey_label_var = tk.StringVar(value="ไม่ได้ตั้ง")
        self.start_hotkey_display = tk.Label(hk_start_row, textvariable=self.start_hotkey_label_var,
                                              font=("Consolas", 10, "bold"),
                                              bg=C["dim"], fg=C["green"],
                                              padx=10, pady=4, width=12, anchor="center")
        self.start_hotkey_display.pack(side="left", padx=(0,4))

        self.set_start_hk_btn = tk.Button(hk_start_row, text="ตั้งปุ่ม",
                                           font=F["small"], bg=C["accent3"], fg="white",
                                           relief="flat", cursor="hand2", padx=8, pady=4,
                                           command=self.start_start_hotkey_capture)
        self.set_start_hk_btn.bind("<Enter>", lambda e: self.set_start_hk_btn.config(bg=lighten(C["accent3"])))
        self.set_start_hk_btn.bind("<Leave>", lambda e: self.set_start_hk_btn.config(bg=C["accent3"]))
        self.set_start_hk_btn.pack(side="left")

        clr_start_btn = tk.Button(hk_start_row, text="✕",
                                   font=F["small"], bg=C["dim"], fg=C["sub"],
                                   relief="flat", cursor="hand2", padx=6, pady=4,
                                   command=self.clear_start_hotkey)
        clr_start_btn.pack(side="left", padx=(2,0))

        self._hotkey_capturing = False
        self._capture_listener = None
        self._start_hotkey_capturing = False
        self._start_capture_listener = None

        # Status badges
        badge_frame = tk.Frame(hdr, bg=C["panel"])
        badge_frame.pack(side="right", padx=10)
        self.click_badge = self._badge(badge_frame, "CLICK", C["dim"])
        self.click_badge.pack(side="top", pady=(8,2))
        self.key_badge = self._badge(badge_frame, "KEY", C["dim"])
        self.key_badge.pack(side="top", pady=(0,0))

        # === NOTEBOOK ===
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=12, pady=(8,4))

        self.tab_click  = tk.Frame(nb, bg=C["bg"])
        self.tab_key    = tk.Frame(nb, bg=C["bg"])
        self.tab_macro  = tk.Frame(nb, bg=C["bg"])
        self.tab_log    = tk.Frame(nb, bg=C["bg"])

        nb.add(self.tab_click, text="  🖱  Auto Click  ")
        nb.add(self.tab_key,   text="  ⌨  Auto Key  ")
        nb.add(self.tab_macro, text="  🔴  Macro Recorder  ")
        nb.add(self.tab_log,   text="  📋  Log  ")

        self._build_click_tab()
        self._build_key_tab()
        self._build_macro_tab()
        self._build_log_tab()

        # === FOOTER STATUS BAR ===
        footer = tk.Frame(self, bg=C["panel"], height=28)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        self.status_var = tk.StringVar(value="พร้อมใช้งาน  •  เลื่อนเมาส์ไปมุมซ้ายบนเพื่อหยุดฉุกเฉิน (Failsafe)")
        tk.Label(footer, textvariable=self.status_var, font=F["small"],
                 bg=C["panel"], fg=C["sub"]).pack(side="left", padx=12)
        tk.Label(footer, text="v2.0  •  Marco Roblox Tool", font=F["small"],
                 bg=C["panel"], fg=C["dim"]).pack(side="right", padx=12)

    def _badge(self, parent, text, color):
        b = tk.Label(parent, text=f" {text} ", font=F["badge"],
                     bg=color, fg="white", padx=4, pady=1)
        return b

    def _set_badge(self, badge, active):
        badge.configure(bg=C["green"] if active else C["dim"])

    # ══════════════════════════════════════════
    #  AUTO CLICK TAB
    # ══════════════════════════════════════════
    def _build_click_tab(self):
        p = self.tab_click

        # Settings card
        card_out, card = make_card(p, "⚙  ตั้งค่า Auto Click", C["accent2"])
        card_out.pack(fill="x", padx=10, pady=(10, 6))

        row = tk.Frame(card, bg=C["card"], pady=10, padx=14)
        row.pack(fill="x")

        def setting_group(parent, label, var, from_, to, incr, col_start):
            tk.Label(parent, text=label, font=F["small"], bg=C["card"], fg=C["sub"]).grid(
                row=0, column=col_start, padx=(0,4), sticky="w")
            spin = tk.Spinbox(parent, from_=from_, to=to, increment=incr,
                              textvariable=var, width=8, font=F["code"],
                              bg=C["dim"], fg=C["accent2"], insertbackground=C["accent2"],
                              buttonbackground=C["border"], relief="flat", bd=4)
            spin.grid(row=1, column=col_start, padx=(0,20), sticky="w")

        self.click_interval = tk.DoubleVar(value=0.5)
        self.click_repeat   = tk.IntVar(value=0)
        self.click_button   = tk.StringVar(value="left")

        setting_group(row, "หน่วงเวลา (วินาที)", self.click_interval, 0.05, 60, 0.05, 0)
        setting_group(row, "ทำซ้ำ (0 = ไม่หยุด)", self.click_repeat, 0, 9999, 1, 2)

        tk.Label(row, text="ปุ่มเมาส์", font=F["small"], bg=C["card"], fg=C["sub"]).grid(row=0, column=4, padx=(0,4), sticky="w")
        btn_menu = ttk.Combobox(row, textvariable=self.click_button,
                                values=["left","right","middle"], state="readonly",
                                width=8, font=F["code"])
        btn_menu.grid(row=1, column=4)

        # Position list card
        card2_out, card2 = make_card(p, "📍  ตำแหน่งที่บันทึก", C["accent2"])
        card2_out.pack(fill="both", expand=True, padx=10, pady=(0, 4))

        tree_frame = tk.Frame(card2, bg=C["card"])
        tree_frame.pack(fill="both", expand=True, padx=8, pady=(4,4))

        cols = ("id","label","x","y","action")
        self.pos_tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=9)
        for c, w, h, anc in [("id",36,"#","center"), ("label",180,"ชื่อตำแหน่ง","w"),
                               ("x",80,"X","center"), ("y",80,"Y","center"), ("action",80,"ปุ่มเมาส์","center")]:
            self.pos_tree.heading(c, text=h)
            self.pos_tree.column(c, width=w, anchor=anc)
        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.pos_tree.yview)
        self.pos_tree.configure(yscrollcommand=sb.set)
        self.pos_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # Buttons
        bf = tk.Frame(p, bg=C["bg"])
        bf.pack(fill="x", padx=10, pady=(0, 6))

        pill_btn(bf, "➕  เพิ่มตำแหน่ง", C["accent2"], self.add_position).pack(side="left", padx=(0,4))
        pill_btn(bf, "✏  เปลี่ยนชื่อ",   C["purple"],  self.rename_position).pack(side="left", padx=4)
        pill_btn(bf, "🗑  ลบ",            C["dim"],     self.del_position).pack(side="left", padx=4)
        pill_btn(bf, "🔼",                C["dim"],     self.move_up,     width=3).pack(side="left", padx=2)
        pill_btn(bf, "🔽",                C["dim"],     self.move_down,   width=3).pack(side="left", padx=2)

        self.click_btn = pill_btn(bf, "▶  เริ่ม Auto Click", C["green"], self.toggle_click)
        self.click_btn.configure(font=("Segoe UI Semibold", 10, "bold"), padx=18)
        self.click_btn.pack(side="right")

    # ══════════════════════════════════════════
    #  AUTO KEY TAB
    # ══════════════════════════════════════════
    def _build_key_tab(self):
        p = self.tab_key

        # Input card
        card_out, card = make_card(p, "⚙  เพิ่มปุ่มคีย์บอร์ด", C["accent3"])
        card_out.pack(fill="x", padx=10, pady=(10, 6))

        row = tk.Frame(card, bg=C["card"], pady=10, padx=14)
        row.pack(fill="x")

        tk.Label(row, text="ปุ่ม", font=F["small"], bg=C["card"], fg=C["sub"]).grid(row=0, column=0, sticky="w")
        self.key_entry = tk.Entry(row, width=10, font=F["code"],
                                  bg=C["dim"], fg=C["accent3"],
                                  insertbackground=C["accent3"], relief="flat", bd=4)
        self.key_entry.insert(0, "e")
        self.key_entry.grid(row=1, column=0, padx=(0,16))

        tk.Label(row, text="หน่วงเวลา (วิ)", font=F["small"], bg=C["card"], fg=C["sub"]).grid(row=0, column=1, sticky="w")
        self.key_interval = tk.DoubleVar(value=0.5)
        tk.Spinbox(row, from_=0.05, to=60, increment=0.05, textvariable=self.key_interval,
                   width=8, font=F["code"], bg=C["dim"], fg=C["accent3"],
                   buttonbackground=C["border"], relief="flat", bd=4).grid(row=1, column=1, padx=(0,16))

        tk.Label(row, text="ซ้ำ (0 = วนไม่หยุด)", font=F["small"], bg=C["card"], fg=C["sub"]).grid(row=0, column=2, sticky="w")
        self.key_repeat = tk.IntVar(value=0)
        tk.Spinbox(row, from_=0, to=9999, textvariable=self.key_repeat,
                   width=8, font=F["code"], bg=C["dim"], fg=C["accent3"],
                   buttonbackground=C["border"], relief="flat", bd=4).grid(row=1, column=2, padx=(0,16))

        pill_btn(row, "➕  เพิ่ม", C["accent3"], self.add_key_action).grid(row=1, column=3, padx=(8,0))

        # Quick keys
        qf = tk.Frame(p, bg=C["bg"])
        qf.pack(fill="x", padx=10, pady=(0,4))
        tk.Label(qf, text="ปุ่มลัดยอดนิยม Marco:", font=F["small"], bg=C["bg"], fg=C["sub"]).pack(side="left", padx=(4,8))
        for k in ["e","f","q","r","space","w","a","s","d","1","2","3","4","shift","ctrl","tab","esc"]:
            b = tk.Button(qf, text=k, font=("Consolas", 9), bg=C["dim"], fg=C["text"],
                          relief="flat", padx=7, pady=4, cursor="hand2",
                          command=lambda key=k: self._quick_key(key))
            b.bind("<Enter>", lambda e, btn=b: btn.config(bg=C["accent3"]))
            b.bind("<Leave>", lambda e, btn=b: btn.config(bg=C["dim"]))
            b.pack(side="left", padx=2, pady=4)

        # Key list
        card2_out, card2 = make_card(p, "📋  ลำดับปุ่มที่กด", C["accent3"])
        card2_out.pack(fill="both", expand=True, padx=10, pady=(0,4))

        tree_frame = tk.Frame(card2, bg=C["card"])
        tree_frame.pack(fill="both", expand=True, padx=8, pady=(4,4))

        cols = ("id","key","interval","repeat")
        self.key_tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=9)
        for c, w, h in [("id",36,"#"), ("key",160,"ปุ่ม"), ("interval",150,"หน่วงเวลา (วิ)"), ("repeat",120,"ซ้ำ (0=∞)")]:
            self.key_tree.heading(c, text=h)
            self.key_tree.column(c, width=w, anchor="center")
        sb2 = ttk.Scrollbar(tree_frame, orient="vertical", command=self.key_tree.yview)
        self.key_tree.configure(yscrollcommand=sb2.set)
        self.key_tree.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")

        bf = tk.Frame(p, bg=C["bg"])
        bf.pack(fill="x", padx=10, pady=(0,6))
        pill_btn(bf, "🗑  ลบ",  C["dim"], self.del_key_action).pack(side="left", padx=(0,4))
        pill_btn(bf, "🔼", C["dim"], self.key_move_up,   width=3).pack(side="left", padx=2)
        pill_btn(bf, "🔽", C["dim"], self.key_move_down, width=3).pack(side="left", padx=2)

        self.key_btn = pill_btn(bf, "▶  เริ่ม Auto Key", C["green"], self.toggle_key)
        self.key_btn.configure(font=("Segoe UI Semibold", 10, "bold"), padx=18)
        self.key_btn.pack(side="right")

    # ══════════════════════════════════════════
    #  MACRO RECORDER TAB
    # ══════════════════════════════════════════
    def _build_macro_tab(self):
        p = self.tab_macro

        # Info card
        info_out, info_card = make_card(p, "ℹ  เกี่ยวกับ Macro Recorder", C["purple"])
        info_out.pack(fill="x", padx=10, pady=(10,6))
        tk.Label(info_card, text=(
            "อัดทุกการกระทำของเมาส์และคีย์บอร์ดพร้อมเวลาจริง  แล้ว Replay ซ้ำได้เลย\n"
            "รองรับ:  คลิกเมาส์  •  การขยับเมาส์  •  การกดปุ่มคีย์บอร์ด"
        ), font=F["small"], bg=C["card"], fg=C["sub"], justify="left").pack(padx=14, pady=8, anchor="w")

        # Control card
        ctrl_out, ctrl_card = make_card(p, "🎛  ควบคุมการอัด", C["purple"])
        ctrl_out.pack(fill="x", padx=10, pady=(0,6))

        ctrl_row = tk.Frame(ctrl_card, bg=C["card"], pady=12, padx=14)
        ctrl_row.pack(fill="x")

        # Record mode checkboxes
        self.rec_mouse_var  = tk.BooleanVar(value=True)
        self.rec_key_var    = tk.BooleanVar(value=True)
        self.rec_move_var   = tk.BooleanVar(value=False)

        def check_box(parent, text, var, col):
            f = tk.Frame(parent, bg=C["card"])
            f.grid(row=0, column=col, padx=(0,20))
            c = tk.Checkbutton(f, text=text, variable=var, font=F["body"],
                               bg=C["card"], fg=C["text"], selectcolor=C["dim"],
                               activebackground=C["card"], activeforeground=C["text"],
                               cursor="hand2")
            c.pack()
        check_box(ctrl_row, "🖱  เมาส์คลิก",   self.rec_mouse_var, 0)
        check_box(ctrl_row, "⌨  คีย์บอร์ด",   self.rec_key_var,   1)
        check_box(ctrl_row, "↕  การขยับเมาส์", self.rec_move_var,  2)

        # Buttons row
        btn_row = tk.Frame(ctrl_card, bg=C["card"], pady=10, padx=14)
        btn_row.pack(fill="x")

        self.rec_btn = pill_btn(btn_row, "⏺  เริ่มอัด  (F8)", C["rec"], self.toggle_record)
        self.rec_btn.configure(font=("Segoe UI Black", 11, "bold"), padx=22)
        self.rec_btn.pack(side="left", padx=(0,12))

        self.play_btn = pill_btn(btn_row, "▶  Replay  (F9)", C["purple"], self.toggle_macro_play)
        self.play_btn.configure(font=("Segoe UI Semibold", 10, "bold"), padx=16)
        self.play_btn.pack(side="left", padx=(0,8))

        pill_btn(btn_row, "🗑  ล้าง", C["dim"], self.clear_macro).pack(side="left")

        # Replay repeat
        tk.Label(btn_row, text="Replay ซ้ำ:", font=F["small"], bg=C["card"], fg=C["sub"]).pack(side="left", padx=(20,4))
        self.macro_repeat = tk.IntVar(value=1)
        tk.Spinbox(btn_row, from_=1, to=999, textvariable=self.macro_repeat,
                   width=5, font=F["code"], bg=C["dim"], fg=C["purple"],
                   buttonbackground=C["border"], relief="flat", bd=4).pack(side="left")

        # Timer
        self.rec_timer_var = tk.StringVar(value="⏱  00:00")
        tk.Label(btn_row, textvariable=self.rec_timer_var, font=("Segoe UI Black", 13, "bold"),
                 bg=C["card"], fg=C["rec"]).pack(side="right", padx=10)

        # Event list card
        ev_out, ev_card = make_card(p, "🎬  เหตุการณ์ที่อัดได้", C["purple"])
        ev_out.pack(fill="both", expand=True, padx=10, pady=(0,6))

        ev_frame = tk.Frame(ev_card, bg=C["card"])
        ev_frame.pack(fill="both", expand=True, padx=8, pady=(4,4))

        cols = ("id","time","type","detail")
        self.macro_tree = ttk.Treeview(ev_frame, columns=cols, show="headings", height=12)
        for c, w, h, anc in [("id",40,"#","center"), ("time",90,"เวลา (วิ)","center"),
                               ("type",100,"ประเภท","center"), ("detail",400,"รายละเอียด","w")]:
            self.macro_tree.heading(c, text=h)
            self.macro_tree.column(c, width=w, anchor=anc)
        sb3 = ttk.Scrollbar(ev_frame, orient="vertical", command=self.macro_tree.yview)
        self.macro_tree.configure(yscrollcommand=sb3.set)
        self.macro_tree.pack(side="left", fill="both", expand=True)
        sb3.pack(side="right", fill="y")

        # Event count
        self.macro_count_var = tk.StringVar(value="0 เหตุการณ์")
        tk.Label(p, textvariable=self.macro_count_var, font=F["small"],
                 bg=C["bg"], fg=C["sub"]).pack(anchor="e", padx=12, pady=(0,4))

        # F8/F9 hotkeys — handled via pynput global listener (see _start_f8f9_listener)

    # ══════════════════════════════════════════
    #  LOG TAB
    # ══════════════════════════════════════════
    def _build_log_tab(self):
        p = self.tab_log

        log_out, log_card = make_card(p, "📋  บันทึกกิจกรรม", C["sub"])
        log_out.pack(fill="both", expand=True, padx=10, pady=(10,4))

        self.log_text = tk.Text(log_card, bg=C["panel"], fg=C["text"], font=F["code"],
                                state="disabled", relief="flat", padx=10, pady=10,
                                insertbackground=C["text"], selectbackground=C["accent"])
        # color tags
        self.log_text.tag_configure("click", foreground=C["accent2"])
        self.log_text.tag_configure("key",   foreground=C["accent3"])
        self.log_text.tag_configure("rec",   foreground=C["rec"])
        self.log_text.tag_configure("done",  foreground=C["green"])
        self.log_text.tag_configure("info",  foreground=C["sub"])

        sb4 = ttk.Scrollbar(log_card, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb4.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        sb4.pack(side="right", fill="y")

        bf = tk.Frame(p, bg=C["bg"])
        bf.pack(fill="x", padx=10, pady=(0,6))
        pill_btn(bf, "🗑  ล้าง Log", C["dim"], self.clear_log).pack(side="right")

    # ══════════════════════════════════════════
    #  LOGGING
    # ══════════════════════════════════════════
    def log(self, msg, tag="info"):
        def _do():
            self.log_text.configure(state="normal")
            ts = time.strftime("%H:%M:%S")
            self.log_text.insert("end", f"[{ts}]  {msg}\n", tag)
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
            self.status_var.set(msg)
        self.after(0, _do)

    def clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    # ══════════════════════════════════════════
    #  GLOBAL STOP ALL
    # ══════════════════════════════════════════
    def stop_all(self):
        global auto_click_running, auto_key_running, recording, macro_replay_running
        was_something = auto_click_running or auto_key_running or recording or macro_replay_running

        auto_click_running   = False
        auto_key_running     = False
        macro_replay_running = False
        if recording:
            self._stop_record()

        self.click_btn.configure(text="▶  เริ่ม Auto Click", bg=C["green"])
        self.key_btn.configure(text="▶  เริ่ม Auto Key",   bg=C["green"])
        self.play_btn.configure(text="▶  Replay  (F9)",    bg=C["purple"])
        self._set_badge(self.click_badge, False)
        self._set_badge(self.key_badge,   False)

        if was_something:
            self.log("⏹  หยุดทั้งหมด", "done")
        self.status_var.set("หยุดทั้งหมดแล้ว")

    # ══════════════════════════════════════════
    #  HOTKEY MANAGEMENT (STOP)
    # ══════════════════════════════════════════
    def start_hotkey_capture(self):
        """เปิด popup รอผู้ใช้กดปุ่มที่ต้องการ (ปุ่มหยุด)"""
        if self._hotkey_capturing:
            return
        self._hotkey_capturing = True
        self.set_hk_btn.configure(text="รอ...", bg=C["rec"])
        self.hotkey_label_var.set("กดปุ่มที่ต้องการ...")
        self.hotkey_display.configure(fg=C["rec"])

        def on_press(key):
            if not self._hotkey_capturing:
                return False
            self._hotkey_capturing = False
            threading.Thread(target=self._capture_listener.stop, daemon=True).start()
            try:
                label = key.char if hasattr(key, "char") and key.char else key.name
            except AttributeError:
                label = str(key)
            self.after(0, lambda: self._apply_hotkey(key, label))
            return False

        self._capture_listener = kb.Listener(on_press=on_press)
        self._capture_listener.start()

    def _apply_hotkey(self, key, label):
        global stop_hotkey, stop_hotkey_label
        stop_hotkey       = key
        stop_hotkey_label = label.upper() if len(label) == 1 else label.capitalize()

        self.hotkey_label_var.set(f"[ {stop_hotkey_label} ]")
        self.hotkey_display.configure(fg=C["accent2"])
        self.set_hk_btn.configure(text="ตั้งปุ่ม", bg=C["purple"])
        self.log(f"🎯  ตั้งปุ่มหยุดเป็น  [{stop_hotkey_label}]  (ทำงาน Global)", "done")
        self._start_global_listener()

    def clear_hotkey(self):
        global stop_hotkey, stop_hotkey_label
        stop_hotkey       = None
        stop_hotkey_label = "ไม่ได้ตั้ง"
        self.hotkey_label_var.set("ไม่ได้ตั้ง")
        self.hotkey_display.configure(fg=C["sub"])
        self._start_global_listener()  # restart listener (start hotkey may still be active)
        self.log("🗑  ล้างปุ่มหยุด", "info")

    # ══════════════════════════════════════════
    #  HOTKEY MANAGEMENT (START)
    # ══════════════════════════════════════════
    def start_start_hotkey_capture(self):
        """เปิด popup รอผู้ใช้กดปุ่มที่ต้องการ (ปุ่มเริ่ม)"""
        if self._start_hotkey_capturing:
            return
        self._start_hotkey_capturing = True
        self.set_start_hk_btn.configure(text="รอ...", bg=C["rec"])
        self.start_hotkey_label_var.set("กดปุ่มที่ต้องการ...")
        self.start_hotkey_display.configure(fg=C["rec"])

        def on_press(key):
            if not self._start_hotkey_capturing:
                return False
            self._start_hotkey_capturing = False
            threading.Thread(target=self._start_capture_listener.stop, daemon=True).start()
            try:
                label = key.char if hasattr(key, "char") and key.char else key.name
            except AttributeError:
                label = str(key)
            self.after(0, lambda: self._apply_start_hotkey(key, label))
            return False

        self._start_capture_listener = kb.Listener(on_press=on_press)
        self._start_capture_listener.start()

    def _apply_start_hotkey(self, key, label):
        global start_hotkey, start_hotkey_label
        start_hotkey       = key
        start_hotkey_label = label.upper() if len(label) == 1 else label.capitalize()

        self.start_hotkey_label_var.set(f"[ {start_hotkey_label} ]")
        self.start_hotkey_display.configure(fg=C["green"])
        self.set_start_hk_btn.configure(text="ตั้งปุ่ม", bg=C["accent3"])
        self.log(f"▶  ตั้งปุ่มเริ่มเป็น  [{start_hotkey_label}]  (ทำงาน Global)", "done")
        self._start_global_listener()

    def clear_start_hotkey(self):
        global start_hotkey, start_hotkey_label
        start_hotkey       = None
        start_hotkey_label = "ไม่ได้ตั้ง"
        self.start_hotkey_label_var.set("ไม่ได้ตั้ง")
        self.start_hotkey_display.configure(fg=C["sub"])
        self._start_global_listener()  # restart listener (stop hotkey may still be active)
        self.log("🗑  ล้างปุ่มเริ่ม", "info")

    def start_all(self):
        """เริ่ม Auto Click, Auto Key และ/หรือ Macro Replay ถ้ามีข้อมูลพร้อม"""
        started = False
        if not auto_click_running and click_positions:
            self.toggle_click()
            started = True
        if not auto_key_running and key_actions:
            self.toggle_key()
            started = True
        if not macro_replay_running and macro_events:
            self.toggle_macro_play()
            started = True
        if not started:
            self.log("⚠  ไม่มีตำแหน่งคลิก, ปุ่มคีย์บอร์ด หรือ Macro ที่ตั้งไว้", "info")

    # ══════════════════════════════════════════
    #  GLOBAL LISTENER
    # ══════════════════════════════════════════
    def _start_global_listener(self):
        """Global keyboard listener — ทำงานแม้หน้าต่างไม่ได้ focus"""
        global global_kb_listener
        self._stop_global_listener()

        # Only run if at least one hotkey is set
        if stop_hotkey is None and start_hotkey is None:
            return

        def _key_matches(pressed_key, target_key):
            if target_key is None:
                return False
            try:
                if hasattr(target_key, "char") and target_key.char:
                    return hasattr(pressed_key, "char") and pressed_key.char == target_key.char
                else:
                    return pressed_key == target_key
            except Exception:
                return False

        def on_press(key):
            if _key_matches(key, stop_hotkey):
                self.after(0, self.stop_all)
            elif _key_matches(key, start_hotkey):
                self.after(0, self.start_all)

        global_kb_listener = kb.Listener(on_press=on_press)
        global_kb_listener.daemon = True
        global_kb_listener.start()

    def _stop_global_listener(self):
        global global_kb_listener
        if global_kb_listener:
            try: global_kb_listener.stop()
            except: pass
            global_kb_listener = None

    def _start_f8f9_listener(self):
        """Global listener สำหรับ F8/F9 — ทำงานแม้แอปถูกพับ (minimize)"""
        global global_f8f9_listener
        if global_f8f9_listener:
            try: global_f8f9_listener.stop()
            except: pass

        def on_press(key):
            try:
                if key == kb.Key.f8:
                    self.after(0, self.toggle_record)
                elif key == kb.Key.f9:
                    self.after(0, self.toggle_macro_play)
            except Exception:
                pass

        global_f8f9_listener = kb.Listener(on_press=on_press)
        global_f8f9_listener.daemon = True
        global_f8f9_listener.start()

    # ══════════════════════════════════════════
    #  POSITION MANAGEMENT
    # ══════════════════════════════════════════
    def add_position(self):
        btn_choice = self.click_button.get()
        def got_pos(x, y):
            if x is None: return
            label = f"จุด {len(click_positions)+1}"
            click_positions.append((x, y, label, btn_choice))
            idx = len(click_positions)
            self.pos_tree.insert("", "end", values=(idx, label, x, y, btn_choice))
            self.log(f"➕  บันทึก  {label}  ({x},{y})  [{btn_choice}]", "click")
        self.after(200, lambda: open_picker(self, got_pos))

    def rename_position(self):
        sel = self.pos_tree.selection()
        if not sel: return
        item = sel[0]
        vals = self.pos_tree.item(item, "values")
        new_name = simpledialog.askstring("เปลี่ยนชื่อ", "ชื่อใหม่:", initialvalue=vals[1], parent=self)
        if new_name:
            idx = int(vals[0]) - 1
            x, y, _, btn = click_positions[idx]
            click_positions[idx] = (x, y, new_name, btn)
            self.pos_tree.item(item, values=(vals[0], new_name, vals[2], vals[3], vals[4]))

    def del_position(self):
        sel = self.pos_tree.selection()
        if not sel: return
        for item in reversed(list(sel)):
            idx = int(self.pos_tree.item(item, "values")[0]) - 1
            if 0 <= idx < len(click_positions):
                click_positions.pop(idx)
            self.pos_tree.delete(item)
        self._refresh_pos_tree()

    def move_up(self):
        sel = self.pos_tree.selection()
        if not sel: return
        item = sel[0]
        prev = self.pos_tree.prev(item)
        if prev:
            self.pos_tree.move(item, "", self.pos_tree.index(prev))
        self._sync_positions()

    def move_down(self):
        sel = self.pos_tree.selection()
        if not sel: return
        item = sel[0]
        nxt = self.pos_tree.next(item)
        if nxt:
            self.pos_tree.move(item, "", self.pos_tree.index(nxt) + 1)
        self._sync_positions()

    def _refresh_pos_tree(self):
        for row in self.pos_tree.get_children():
            self.pos_tree.delete(row)
        for i, pos in enumerate(click_positions):
            x, y, label = pos[0], pos[1], pos[2]
            btn = pos[3] if len(pos) > 3 else "left"
            self.pos_tree.insert("", "end", values=(i+1, label, x, y, btn))

    def _sync_positions(self):
        global click_positions
        click_positions = []
        for row in self.pos_tree.get_children():
            v = self.pos_tree.item(row, "values")
            click_positions.append((int(v[2]), int(v[3]), v[1], v[4]))

    # ══════════════════════════════════════════
    #  AUTO CLICK CONTROL
    # ══════════════════════════════════════════
    def toggle_click(self):
        global auto_click_running, click_thread
        if auto_click_running:
            auto_click_running = False
            self.click_btn.configure(text="▶  เริ่ม Auto Click", bg=C["green"])
            self._set_badge(self.click_badge, False)
            self.log("⏹  หยุด Auto Click", "done")
        else:
            if not click_positions:
                messagebox.showwarning("Marco Tool", "กรุณาเพิ่มตำแหน่งก่อน!")
                return
            auto_click_running = True
            self.click_btn.configure(text="⏹  หยุด", bg=C["accent"])
            self._set_badge(self.click_badge, True)
            self.log("▶  เริ่ม Auto Click", "click")
            interval = self.click_interval.get()
            repeat   = self.click_repeat.get()
            positions_copy = list(click_positions)

            def stop_check(): return not auto_click_running

            click_thread = threading.Thread(
                target=self._click_run,
                args=(positions_copy, interval, repeat),
                daemon=True)
            click_thread.start()

    def _click_run(self, positions, interval, repeat):
        global auto_click_running
        count = 0
        while auto_click_running:
            for pos in positions:
                if not auto_click_running: break
                x, y, label = pos[0], pos[1], pos[2]
                btn = pos[3] if len(pos) > 3 else "left"
                pyautogui.click(x, y, button=btn)
                self.log(f"🖱  คลิก  {label}  ({x},{y})  [{btn}]", "click")
                t = 0.0
                while t < interval and auto_click_running:
                    time.sleep(0.05); t += 0.05
            count += 1
            if repeat != 0 and count >= repeat:
                self.log("✅  Auto Click เสร็จสิ้น", "done")
                break
        auto_click_running = False
        self.after(0, lambda: [
            self.click_btn.configure(text="▶  เริ่ม Auto Click", bg=C["green"]),
            self._set_badge(self.click_badge, False)
        ])

    # ══════════════════════════════════════════
    #  KEY MANAGEMENT
    # ══════════════════════════════════════════
    def add_key_action(self):
        key = self.key_entry.get().strip()
        if not key: return
        iv  = self.key_interval.get()
        rep = self.key_repeat.get()
        key_actions.append((key, iv, rep))
        idx = len(key_actions)
        self.key_tree.insert("", "end", values=(idx, key, f"{iv:.2f}", rep))
        self.log(f"➕  เพิ่มปุ่ม  [{key}]  ทุก {iv:.2f}วิ  ซ้ำ {rep}ครั้ง", "key")

    def _quick_key(self, key):
        self.key_entry.delete(0, "end")
        self.key_entry.insert(0, key)

    def del_key_action(self):
        sel = self.key_tree.selection()
        if not sel: return
        for item in reversed(list(sel)):
            idx = int(self.key_tree.item(item, "values")[0]) - 1
            if 0 <= idx < len(key_actions):
                key_actions.pop(idx)
            self.key_tree.delete(item)
        self._refresh_key_tree()

    def key_move_up(self):
        sel = self.key_tree.selection()
        if not sel: return
        item = sel[0]
        prev = self.key_tree.prev(item)
        if prev:
            self.key_tree.move(item, "", self.key_tree.index(prev))

    def key_move_down(self):
        sel = self.key_tree.selection()
        if not sel: return
        item = sel[0]
        nxt = self.key_tree.next(item)
        if nxt:
            self.key_tree.move(item, "", self.key_tree.index(nxt) + 1)

    def _refresh_key_tree(self):
        for row in self.key_tree.get_children():
            self.key_tree.delete(row)
        for i, (k, iv, rep) in enumerate(key_actions):
            self.key_tree.insert("", "end", values=(i+1, k, f"{iv:.2f}", rep))

    # ══════════════════════════════════════════
    #  AUTO KEY CONTROL
    # ══════════════════════════════════════════
    def toggle_key(self):
        global auto_key_running, key_thread
        if auto_key_running:
            auto_key_running = False
            self.key_btn.configure(text="▶  เริ่ม Auto Key", bg=C["green"])
            self._set_badge(self.key_badge, False)
            self.log("⏹  หยุด Auto Key", "done")
        else:
            if not key_actions:
                messagebox.showwarning("Marco Tool", "กรุณาเพิ่มปุ่มก่อน!")
                return
            auto_key_running = True
            self.key_btn.configure(text="⏹  หยุด", bg=C["accent"])
            self._set_badge(self.key_badge, True)
            self.log("▶  เริ่ม Auto Key", "key")
            key_thread = threading.Thread(
                target=self._key_run,
                args=(list(key_actions),),
                daemon=True)
            key_thread.start()

    def _key_run(self, actions):
        global auto_key_running
        while auto_key_running:
            for key_str, interval, repeat in actions:
                if not auto_key_running: break
                reps = int(repeat) if repeat > 0 else 1
                infinite = (repeat == 0)
                done = 0
                while auto_key_running and (infinite or done < reps):
                    pyautogui.press(key_str)
                    self.log(f"⌨  กด  [{key_str}]", "key")
                    t = 0.0
                    while t < interval and auto_key_running:
                        time.sleep(0.05); t += 0.05
                    done += 1
                    if not infinite: break
        auto_key_running = False
        self.after(0, lambda: [
            self.key_btn.configure(text="▶  เริ่ม Auto Key", bg=C["green"]),
            self._set_badge(self.key_badge, False)
        ])

    # ══════════════════════════════════════════
    #  MACRO RECORDER
    # ══════════════════════════════════════════
    def toggle_record(self):
        global recording
        if recording:
            self._stop_record()
        else:
            self._start_record()

    def _start_record(self):
        global recording, rec_kb_listener, rec_ms_listener, rec_start_time, macro_events
        recording = True
        rec_start_time = time.time()
        macro_events = []

        # Clear tree
        for row in self.macro_tree.get_children():
            self.macro_tree.delete(row)
        self.macro_count_var.set("0 เหตุการณ์")

        self.rec_btn.configure(text="⏹  หยุดอัด  (F8)", bg=darken(C["rec"], 10))
        self.log("⏺  เริ่มอัด Macro...", "rec")
        self._update_rec_timer()

        # Keyboard listener
        if self.rec_key_var.get():
            def on_press(key):
                if not recording: return False
                try:
                    k = key.char if hasattr(key, "char") and key.char else str(key).replace("Key.", "")
                except:
                    k = str(key).replace("Key.", "")
                t = time.time() - rec_start_time
                ev = {"type": "key", "key": k, "time": t}
                macro_events.append(ev)
                self.after(0, lambda: self._add_macro_row(ev))

            rec_kb_listener = kb.Listener(on_press=on_press)
            rec_kb_listener.start()

        # Mouse listener
        if self.rec_mouse_var.get() or self.rec_move_var.get():
            rec_mouse_var  = self.rec_mouse_var.get()
            rec_move_var   = self.rec_move_var.get()

            def on_click(x, y, button, pressed):
                if not recording: return False
                if not rec_mouse_var: return
                if not pressed: return
                t = time.time() - rec_start_time
                ev = {"type": "click", "x": x, "y": y, "button": str(button), "time": t}
                macro_events.append(ev)
                self.after(0, lambda: self._add_macro_row(ev))

            def on_move(x, y):
                if not recording: return False
                if not rec_move_var: return
                t = time.time() - rec_start_time
                ev = {"type": "move", "x": x, "y": y, "time": t}
                macro_events.append(ev)

            rec_ms_listener = ms.Listener(on_click=on_click, on_move=on_move)
            rec_ms_listener.start()

    def _stop_record(self):
        global recording, rec_kb_listener, rec_ms_listener
        recording = False
        if rec_kb_listener:
            try: rec_kb_listener.stop()
            except: pass
            rec_kb_listener = None
        if rec_ms_listener:
            try: rec_ms_listener.stop()
            except: pass
            rec_ms_listener = None
        n = len(macro_events)
        self.rec_btn.configure(text="⏺  เริ่มอัด  (F8)", bg=C["rec"])
        self.rec_timer_var.set("⏱  00:00")
        self.log(f"⏹  หยุดอัด  •  {n} เหตุการณ์", "rec")

    def _update_rec_timer(self):
        if not recording: return
        elapsed = int(time.time() - rec_start_time)
        m, s = divmod(elapsed, 60)
        self.rec_timer_var.set(f"⏱  {m:02d}:{s:02d}")
        self.after(500, self._update_rec_timer)

    def _add_macro_row(self, ev):
        t = ev["time"]
        kind = ev["type"]
        if kind == "click":
            detail = f"คลิก  ({ev['x']}, {ev['y']})  [{ev.get('button','left')}]"
        elif kind == "key":
            detail = f"กดปุ่ม  [{ev['key']}]"
        elif kind == "move":
            detail = f"ขยับเมาส์  ({ev['x']}, {ev['y']})"
        else:
            detail = str(ev)
        idx = len(macro_events)
        self.macro_tree.insert("", "end", values=(idx, f"{t:.3f}", kind, detail))
        self.macro_tree.yview_moveto(1)
        self.macro_count_var.set(f"{idx} เหตุการณ์")

    def clear_macro(self):
        global macro_events
        macro_events = []
        for row in self.macro_tree.get_children():
            self.macro_tree.delete(row)
        self.macro_count_var.set("0 เหตุการณ์")
        self.log("🗑  ล้าง Macro แล้ว", "info")

    def toggle_macro_play(self):
        global macro_replay_running
        if macro_replay_running:
            # Stop replay
            macro_replay_running = False
            self.play_btn.configure(text="▶  Replay  (F9)", bg=C["purple"])
            self.log("⏹  หยุด Macro Replay", "done")
            return

        if not macro_events:
            messagebox.showwarning("Marco Tool", "ยังไม่มี Macro ที่อัด!")
            return

        macro_replay_running = True
        self.play_btn.configure(text="⏹  หยุด Replay", bg=C["accent"])
        reps = self.macro_repeat.get()
        self.log(f"▶  Replay Macro  {reps} รอบ", "rec")

        def run():
            global macro_replay_running
            for i in range(reps):
                if not macro_replay_running: break
                self.log(f"  🔁  รอบที่ {i+1}/{reps}", "rec")
                macro_worker(macro_events, self.log, lambda: not macro_replay_running)
            macro_replay_running = False
            self.after(0, lambda: self.play_btn.configure(
                text="▶  Replay  (F9)", bg=C["purple"]))
            self.log("✅  Replay เสร็จสิ้น", "done")

        t = threading.Thread(target=run, daemon=True)
        t.start()

    # ══════════════════════════════════════════
    #  CLOSE
    # ══════════════════════════════════════════
    def on_close(self):
        global auto_click_running, auto_key_running, recording, macro_replay_running, global_f8f9_listener
        auto_click_running   = False
        auto_key_running     = False
        macro_replay_running = False
        if recording:
            self._stop_record()
        self._stop_global_listener()
        if global_f8f9_listener:
            try: global_f8f9_listener.stop()
            except: pass
        self.destroy()


# ══════════════════════════════════════════════
if __name__ == "__main__":
    app = MarcoTool()
    app.mainloop()