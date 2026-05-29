import tkinter as tk
from tkinter import messagebox
import threading
import time
import winsound
import json
import os
from datetime import datetime

CONFIG_FILE = "pomodoro_config.json"
DEFAULT_CONFIG = {
    "work_min": 25,
    "short_break_min": 5,
    "long_break_min": 15,
    "long_break_interval": 4,
    "sound_enabled": True,
    "always_on_top": True,
    "auto_start_break": False,
    "auto_start_work": False,
}

COLORS = {
    "bg": "#1a1a2e",
    "fg": "#e0e0e0",
    "accent": "#e94560",
    "accent2": "#0f3460",
    "work": "#e94560",
    "break": "#16c79a",
    "idle": "#555",
}


class PomodoroTimer:
    def __init__(self):
        self.config = self.load_config()
        self.state = "idle"  # idle, work, break
        self.time_left = self.config["work_min"] * 60
        self.total_time = self.config["work_min"] * 60
        self.sessions_completed = 0
        self.current_cycle = 0
        self.running = False
        self.timer_thread = None

        self.setup_ui()

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    cfg = json.load(f)
                    return {**DEFAULT_CONFIG, **cfg}
            except Exception:
                pass
        return DEFAULT_CONFIG.copy()

    def save_config(self):
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.config, f, indent=2)

    def setup_ui(self):
        self.root = tk.Tk()
        self.root.title("番茄钟 Pomodoro")
        self.root.geometry("360x340+{}+{}".format(
            (self.root.winfo_screenwidth() - 360) // 2,
            (self.root.winfo_screenheight() - 340) // 2,
        ))
        self.root.resizable(False, False)
        self.root.configure(bg=COLORS["bg"])
        self.root.attributes("-topmost", self.config["always_on_top"])

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # ---- main frame ----
        main = tk.Frame(self.root, bg=COLORS["bg"])
        main.pack(expand=True, fill="both", padx=20, pady=(20, 10))

        # session counter
        self.session_label = tk.Label(
            main, text="第 0 / 0 个番茄",
            font=("Segoe UI", 10), bg=COLORS["bg"], fg=COLORS["fg"],
        )
        self.session_label.pack()

        # phase indicator
        self.phase_label = tk.Label(
            main, text="准备开始",
            font=("Segoe UI", 12, "bold"), bg=COLORS["bg"], fg=COLORS["idle"],
        )
        self.phase_label.pack(pady=(2, 0))

        # circular progress canvas
        self.canvas_size = 200
        self.canvas = tk.Canvas(
            main, width=self.canvas_size, height=self.canvas_size,
            bg=COLORS["bg"], highlightthickness=0,
        )
        self.canvas.pack(pady=(5, 0))

        self.center = self.canvas_size // 2
        self.radius = 85
        self.draw_static_circle()
        self.time_text = self.canvas.create_text(
            self.center, self.center - 5,
            text=self.format_time(self.time_left),
            font=("Segoe UI", 36, "bold"),
            fill=COLORS["fg"], anchor="center",
        )
        self.status_text = self.canvas.create_text(
            self.center, self.center + 35,
            text="空闲", font=("Segoe UI", 11),
            fill=COLORS["idle"], anchor="center",
        )

        # ---- buttons ----
        btn_frame = tk.Frame(main, bg=COLORS["bg"])
        btn_frame.pack(pady=(8, 0))

        btn_style = {"font": ("Segoe UI", 10), "relief": "flat", "cursor": "hand2",
                      "width": 8, "bd": 0, "pady": 6}
        self.btn_start = tk.Button(
            btn_frame, text="开始", bg=COLORS["accent"], fg="white",
            command=self.toggle_timer, **btn_style,
        )
        self.btn_start.pack(side="left", padx=3)

        self.btn_reset = tk.Button(
            btn_frame, text="重置", bg=COLORS["accent2"], fg="white",
            command=self.reset_timer, **btn_style,
        )
        self.btn_reset.pack(side="left", padx=3)

        self.btn_settings = tk.Button(
            btn_frame, text="设置", bg=COLORS["accent2"], fg="white",
            command=self.open_settings, **btn_style,
        )
        self.btn_settings.pack(side="left", padx=3)

        # ---- bottom bar ----
        bottom = tk.Frame(self.root, bg=COLORS["bg"])
        bottom.pack(fill="x", padx=15, pady=(0, 12))

        self.topmost_var = tk.BooleanVar(value=self.config["always_on_top"])
        self.cb_topmost = tk.Checkbutton(
            bottom, text="置顶", variable=self.topmost_var,
            command=self.toggle_topmost,
            font=("Segoe UI", 8), bg=COLORS["bg"], fg=COLORS["fg"],
            selectcolor=COLORS["bg"], activebackground=COLORS["bg"],
            activeforeground=COLORS["fg"],
        )
        self.cb_topmost.pack(side="left")

        # keyboard shortcuts
        self.root.bind("<space>", lambda e: self.toggle_timer())
        self.root.bind("<Escape>", lambda e: self.reset_timer())
        self.root.bind("s", lambda e: self.open_settings())

        self.update_display()

    def draw_static_circle(self):
        self.canvas.delete("arc")
        # background arc
        self.canvas.create_arc(
            self.center - self.radius, self.center - self.radius,
            self.center + self.radius, self.center + self.radius,
            start=90, extent=360,
            outline=COLORS["idle"], width=6, style="arc", tags="arc",
        )
        # progress arc
        self.progress_arc = self.canvas.create_arc(
            self.center - self.radius, self.center - self.radius,
            self.center + self.radius, self.center + self.radius,
            start=90, extent=0,
            outline=COLORS["work"], width=6, style="arc", tags="arc",
        )

    def format_time(self, seconds):
        m, s = divmod(int(seconds), 60)
        return f"{m:02d}:{s:02d}"

    def update_display(self):
        color = COLORS["work"] if self.state == "work" else (
            COLORS["break"] if self.state == "break" else COLORS["idle"]
        )
        self.canvas.itemconfig(self.time_text, text=self.format_time(self.time_left))
        self.canvas.itemconfig(self.status_text, fill=color)

        # phase label
        phase_map = {"idle": ("准备开始", COLORS["idle"]),
                      "work": ("专注中", COLORS["work"]),
                      "break": ("休息中", COLORS["break"])}
        text, clr = phase_map.get(self.state, ("", COLORS["idle"]))
        self.phase_label.config(text=text, fg=clr)

        # session counter
        if self.state == "idle":
            if self.sessions_completed == 0:
                self.session_label.config(text="准备开始")
            else:
                self.session_label.config(text=f"已完成 {self.sessions_completed} 个番茄")
        elif self.state == "work":
            self.session_label.config(text=f"第 {self.current_cycle + 1} 个番茄 · 已完 {self.sessions_completed} 个")
        elif self.state == "break":
            self.session_label.config(text=f"休息中 · 已完 {self.sessions_completed} 个")

        # progress arc
        if self.total_time > 0:
            progress = (self.total_time - self.time_left) / self.total_time
            extent = progress * 360
            arc_color = COLORS["work"] if self.state == "work" else (
                COLORS["break"] if self.state == "break" else COLORS["idle"]
            )
            self.canvas.itemconfig(self.progress_arc, extent=extent, outline=arc_color)

        # update title
        if self.running:
            self.root.title(f"{self.format_time(self.time_left)} - 番茄钟")
        else:
            self.root.title("番茄钟 Pomodoro")

    def toggle_timer(self):
        if not self.running:
            if self.state == "idle":
                self.start_work()
            self.start_timer()
        else:
            self.pause_timer()

    def start_work(self):
        self.state = "work"
        self.time_left = self.config["work_min"] * 60
        self.total_time = self.config["work_min"] * 60
        self.update_display()

    def start_break(self, is_long=False):
        self.state = "break"
        minutes = self.config["long_break_min"] if is_long else self.config["short_break_min"]
        self.time_left = minutes * 60
        self.total_time = minutes * 60
        self.update_display()

    def start_timer(self):
        self.running = True
        self.btn_start.config(text="暂停", bg="#f0a500")
        if self.timer_thread is None or not self.timer_thread.is_alive():
            self.timer_thread = threading.Thread(target=self.tick, daemon=True)
            self.timer_thread.start()

    def pause_timer(self):
        self.running = False
        self.btn_start.config(text="继续", bg=COLORS["accent"])

    def reset_timer(self):
        self.running = False
        self.state = "idle"
        self.time_left = self.config["work_min"] * 60
        self.total_time = self.config["work_min"] * 60
        self.current_cycle = 0
        self.sessions_completed = 0
        self.btn_start.config(text="开始", bg=COLORS["accent"])
        self.update_display()

    def tick(self):
        while self.running and self.time_left > 0:
            time.sleep(0.5)
            if not self.running:
                break
            self.time_left -= 0.5
            self.root.after(0, self.update_display)

        if self.running and self.time_left <= 0:
            self.running = False
            self.root.after(0, self.on_timer_complete)

    def on_timer_complete(self):
        if self.config["sound_enabled"]:
            self.play_sound()

        if self.state == "work":
            self.sessions_completed += 1
            self.current_cycle += 1
            is_long = (self.current_cycle % self.config["long_break_interval"] == 0)
            label = "长休息" if is_long else "短休息"
            self.show_notification(f"番茄完成！开始{label} ({self.config['long_break_min'] if is_long else self.config['short_break_min']}分钟)")
            self.start_break(is_long)
            if self.config["auto_start_break"]:
                self.start_timer()
            else:
                self.btn_start.config(text="开始休息", bg=COLORS["accent"])

        elif self.state == "break":
            self.show_notification("休息结束，开始新的番茄！")
            self.start_work()
            self.btn_start.config(text="开始", bg=COLORS["accent"])
            if self.config["auto_start_work"]:
                self.start_timer()

        self.update_display()

    def play_sound(self):
        try:
            winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception:
            pass

    def show_notification(self, msg):
        try:
            self.root.attributes("-topmost", False)
            self.root.deiconify()
            messagebox.showinfo("番茄钟", msg)
        finally:
            self.root.attributes("-topmost", self.config["always_on_top"])

    # ---- settings ----
    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("设置")
        win.geometry("320x380+{}+{}".format(
            self.root.winfo_x() + 20, self.root.winfo_y() + 20,
        ))
        win.resizable(False, False)
        win.configure(bg=COLORS["bg"])
        win.transient(self.root)
        win.grab_set()
        win.attributes("-topmost", True)

        fields = [
            ("专注时间（分钟）", "work_min", 1, 120),
            ("短休息（分钟）", "short_break_min", 1, 30),
            ("长休息（分钟）", "long_break_min", 1, 60),
            ("长休息间隔（番茄数）", "long_break_interval", 2, 10),
        ]

        entries = {}
        for i, (label, key, _, _) in enumerate(fields):
            tk.Label(win, text=label, font=("Segoe UI", 10),
                     bg=COLORS["bg"], fg=COLORS["fg"]).pack(anchor="w", padx=20, pady=(12 if i == 0 else 4, 0))
            var = tk.StringVar(value=str(self.config[key]))
            e = tk.Entry(win, textvariable=var, font=("Segoe UI", 11),
                         bg="#16213e", fg="white", relief="flat", bd=0,
                         insertbackground="white", justify="center")
            e.pack(fill="x", padx=20, pady=(2, 0), ipady=4)
            entries[key] = var

        # checkboxes
        cb_frame = tk.Frame(win, bg=COLORS["bg"])
        cb_frame.pack(anchor="w", padx=20, pady=(12, 0))

        sound_var = tk.BooleanVar(value=self.config["sound_enabled"])
        tk.Checkbutton(cb_frame, text="完成时播放声音", variable=sound_var,
                       font=("Segoe UI", 9), bg=COLORS["bg"], fg=COLORS["fg"],
                       selectcolor=COLORS["bg"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["fg"],
                       ).pack(anchor="w")

        auto_break_var = tk.BooleanVar(value=self.config["auto_start_break"])
        tk.Checkbutton(cb_frame, text="自动开始休息", variable=auto_break_var,
                       font=("Segoe UI", 9), bg=COLORS["bg"], fg=COLORS["fg"],
                       selectcolor=COLORS["bg"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["fg"],
                       ).pack(anchor="w")

        auto_work_var = tk.BooleanVar(value=self.config["auto_start_work"])
        tk.Checkbutton(cb_frame, text="自动开始专注", variable=auto_work_var,
                       font=("Segoe UI", 9), bg=COLORS["bg"], fg=COLORS["fg"],
                       selectcolor=COLORS["bg"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["fg"],
                       ).pack(anchor="w")

        def save():
            for key, var in entries.items():
                try:
                    val = int(var.get())
                    lo, hi = next((l, h) for k, _, l, h in fields if k == key)  # noqa: B023
                    val = max(lo, min(hi, val))
                    self.config[key] = val
                except ValueError:
                    pass
            self.config["sound_enabled"] = sound_var.get()
            self.config["auto_start_break"] = auto_break_var.get()
            self.config["auto_start_work"] = auto_work_var.get()
            self.save_config()
            if self.state == "idle":
                self.time_left = self.config["work_min"] * 60
                self.total_time = self.config["work_min"] * 60
                self.update_display()
            win.destroy()

        tk.Button(win, text="保存", command=save,
                  font=("Segoe UI", 10), bg=COLORS["accent"], fg="white",
                  relief="flat", cursor="hand2", bd=0, pady=6,
                  ).pack(pady=(18, 10))

    def toggle_topmost(self):
        val = self.topmost_var.get()
        self.config["always_on_top"] = val
        self.save_config()
        self.root.attributes("-topmost", val)

    def on_close(self):
        self.running = False
        self.save_config()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = PomodoroTimer()
    app.run()
