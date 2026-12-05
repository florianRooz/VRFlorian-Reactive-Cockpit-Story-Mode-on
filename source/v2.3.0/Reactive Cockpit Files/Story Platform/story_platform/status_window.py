from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont

from .countdowns import display_clock

from .config import load_config
from .player_reader import PlayerReaderData
from .reader_settings import levels, save_levels


BG = "#080d13"
PANEL = "#0d1721"
BORDER = "#17384a"
CYAN = "#16b7ef"
WHITE = "#eef8fc"
MUTED = "#8396a3"
GREEN = "#48d68b"
AMBER = "#f0bd58"


class ReaderWindow:
    def __init__(self) -> None:
        config = load_config()["presentation"]
        self.source = PlayerReaderData()
        self.root = tk.Tk()
        self.root.title(str(config.get("window_title", "VRFlorian Reactive Cockpit — Story Mode ON")))
        self.root.geometry("820x300")
        self.root.minsize(680, 270)
        self.root.configure(bg=BG)
        self.root.attributes("-topmost", bool(config.get("always_on_top", True)))

        self.hint_slot = tk.Frame(self.root, bg=BG)
        self.more = tk.Button(
            self.hint_slot, text="MORE INFO BELOW THIS!", bg="#145eaa", fg="white",
            activebackground="#1b70c4", activeforeground="white", relief="flat",
            font=("Segoe UI Semibold", 10), cursor="hand2", command=self._page_down,
        )
        self.hint_slot.configure(height=self.more.winfo_reqheight())
        shell = tk.Frame(self.root, bg=BG, padx=22, pady=18)
        shell.pack(fill="both", expand=True)
        heading = tk.Frame(shell, bg=BG)
        heading.pack(fill="x")
        self.title = tk.Label(
            heading, text="LIVING WORLD", bg=BG, fg=CYAN,
            font=("Segoe UI Semibold", 11), anchor="w", width=1,
        )
        self.title.pack(side="left", fill="x", expand=True)
        self.locations = []
        self.location_button = tk.Menubutton(
            heading, text="Mission Locations ▾", bg=PANEL, fg=CYAN,
            activebackground=BORDER, activeforeground=WHITE, relief="flat",
            font=("Segoe UI Semibold", 10), padx=12, pady=6, cursor="hand2",
        )
        self.location_button.pack(side="right", padx=(12, 0))
        self.location_menu = tk.Menu(self.location_button, tearoff=False, bg=PANEL, fg=WHITE,
                                     activebackground=BORDER, activeforeground=CYAN)
        self.location_button.configure(menu=self.location_menu)
        self.location_menu.add_command(label="No destinations unlocked yet", state="disabled")
        self.controls = tk.Frame(shell, bg=BG)
        self.controls.pack(fill="x", pady=(6, 0))
        self.copy_notice = tk.Label(self.controls, text="", bg=BG, fg=GREEN,
                                    font=("Segoe UI", 9), anchor="w", width=1, wraplength=250)
        self.copy_notice.pack(side="left", fill="x", expand=True)
        self._copy_job = None
        self._save_job = None
        self.level_vars = {}
        initial = levels()
        for key, label in (("dialogue", "Dialogue"), ("music", "Music + effects")):
            group = tk.Frame(self.controls, bg=BG)
            group.pack(side="right", padx=(10, 0))
            value = tk.DoubleVar(value=initial[key])
            self.level_vars[key] = value
            caption = tk.StringVar(value=f"{label}  {initial[key]:.0f}%")
            tk.Label(group, textvariable=caption, bg=BG, fg=MUTED,
                     font=("Segoe UI", 9), anchor="w").pack(fill="x")
            tk.Scale(group, from_=0, to=100, resolution=1, variable=value,
                     orient="horizontal", showvalue=False, length=145, width=8,
                     sliderlength=16, bg=BG, fg=CYAN, troughcolor=BORDER,
                     activebackground=CYAN, highlightthickness=0, bd=0,
                     command=lambda v, k=key, title=label, text=caption:
                         self._level_changed(k, title, text, v)).pack()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        footer = tk.Frame(shell, bg=BG, pady=10)
        footer.pack(side="bottom", fill="x")
        viewport = tk.Frame(shell, bg=BG)
        viewport.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(viewport, bg=BG, bd=0, highlightthickness=0,
                                width=1, height=1)
        # Reserve a narrow gutter so showing the scrollbar cannot rewrap
        # the clue and cause another change of height.
        gutter = tk.Frame(viewport, bg=BG)
        gutter.pack(side="right", fill="y")
        self.scroll = tk.Scrollbar(gutter, command=self.canvas.yview)
        gutter.configure(width=self.scroll.winfo_reqwidth())
        self.canvas.pack(side="left", fill="both", expand=True)
        content = self.content = tk.Frame(self.canvas, bg=BG)
        self.item = self.canvas.create_window(0, 0, window=content, anchor="nw")
        self.canvas.configure(yscrollcommand=self._scrolled)
        self._fit_job = None
        self._width = 0
        self._last_key = None
        self._new_objective = False
        self._shell = shell
        self._heading = heading
        self._footer = footer

        self.clue = tk.Label(
            content, text="Waiting for story graph…", bg=BG, fg=WHITE,
            justify="left", anchor="nw", wraplength=760,
            font=("Segoe UI Semibold", 15), pady=12,
        )
        self.clue.pack(fill="x")

        self.countdown_panel = tk.Frame(content, bg=BG)
        available = set(tkfont.families(self.root))
        self.clock_font = next((f for f in ("OCR A Extended", "Consolas", "DejaVu Sans Mono", "Courier New") if f in available), "TkFixedFont")
        self.clock_widgets = []
        self.clock_data = []

        self.survey_panel = tk.Frame(
            content, bg=PANEL, padx=14, pady=10,
            highlightbackground=BORDER, highlightthickness=1,
        )
        self.survey_panel.columnconfigure(0, weight=2)
        self.survey_panel.columnconfigure(1, weight=2)
        self.survey_panel.columnconfigure(2, weight=1)
        self.survey_rows: list[tuple[tk.Label, tk.Label, tk.Label]] = []
        for row_index in range(2):
            location = tk.Label(
                self.survey_panel, bg=PANEL, fg=WHITE, anchor="w",
                font=("Segoe UI Semibold", 10), pady=5,
            )
            window = tk.Label(
                self.survey_panel, bg=PANEL, fg=AMBER, anchor="w",
                font=("Segoe UI", 10), pady=5,
            )
            scans = tk.Label(
                self.survey_panel, bg=PANEL, fg=MUTED, anchor="e",
                font=("Segoe UI Semibold", 9), pady=5,
            )
            location.grid(row=row_index, column=0, sticky="ew", padx=(0, 12))
            window.grid(row=row_index, column=1, sticky="ew", padx=(0, 12))
            scans.grid(row=row_index, column=2, sticky="ew")
            self.survey_rows.append((location, window, scans))

        self.cockpit = tk.Label(
            footer, text="COCKPIT  WAITING", bg=BG, fg=MUTED,
            font=("Segoe UI Semibold", 9), anchor="w",
        )
        self.cockpit.pack(side="left", fill="x", expand=True)
        self.scanner = tk.Label(
            footer, text="", bg=BG, fg=CYAN,
            font=("Segoe UI Semibold", 9), anchor="e",
        )
        self.scanner.pack(side="right")
        self.last_signature = ""
        self.canvas.bind("<Configure>", self._viewport_changed)
        self.content.bind("<Configure>", lambda e: self._update_scroll())
        self.root.bind("<Map>", lambda e: self._queue_fit() if e.widget is self.root else None)
        self.root.bind("<MouseWheel>", self._wheel)
        self.root.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-3, "units"))
        self.root.bind("<Button-5>", lambda e: self.canvas.yview_scroll(3, "units"))
        self.root.bind("<Next>", lambda e: self._page_down())
        self.root.bind("<Prior>", lambda e: self.canvas.yview_scroll(-1, "pages"))

    def _level_changed(self, key, title, caption, value):
        caption.set(f"{title}  {float(value):.0f}%")
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(70, self._save_levels)

    def _save_levels(self):
        self._save_job = None
        try:
            save_levels({key: value.get() for key, value in self.level_vars.items()})
        except OSError:
            self.copy_notice.configure(text="Volume settings could not be saved", fg=AMBER)

    def _close(self):
        self._save_levels()
        self.root.destroy()

    def _copy_location(self, label, system):
        try:
            if sys.platform == "win32":
                # Native clipboard memory survives closing this reader.
                from .presentation_adapter import PresentationAdapter
                PresentationAdapter._clipboard(None, system)
            else:
                self.root.clipboard_clear()
                self.root.clipboard_append(system)
                self.root.update_idletasks()
            self.copy_notice.configure(text=f"Copied: {system}", fg=GREEN)
        except (RuntimeError, tk.TclError, OSError):
            self.copy_notice.configure(text="Clipboard busy — please try again", fg=AMBER)
        if self._copy_job is not None:
            self.root.after_cancel(self._copy_job)
        self._copy_job = self.root.after(5000, lambda: self.copy_notice.configure(text=""))

    def _page_down(self):
        self.canvas.yview_scroll(1, "pages")

    def _wheel(self, event):
        if event.delta:
            steps = max(1, abs(int(event.delta)) // 120)
            self.canvas.yview_scroll((-1 if event.delta > 0 else 1) * steps, "units")

    def _scrolled(self, first, last):
        self.scroll.set(first, last)
        below = float(last) < 0.999999 and bool(self.hint_slot.winfo_manager())
        if below:
            self.more.place(relwidth=1, relheight=1)
        else:
            self.more.place_forget()

    def _viewport_changed(self, event):
        width = max(1, event.width)
        if width != self._width:
            self._width = width
            self.canvas.itemconfigure(self.item, width=width)
            self.clue.configure(wraplength=max(1, width - 8))
            # Showing a scrollbar also changes width. Only auto-size for a
            # change in the player's outer window width.
            outer = self.root.winfo_width()
            if outer != getattr(self, "_outer_width", 0):
                self._outer_width = outer
                self._queue_fit()
        self._update_scroll()

    def _update_scroll(self):
        height = self.content.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, self._width, height))
        needed = height > self.root.winfo_height() - self._chrome_height()
        if needed and not self.scroll.winfo_manager():
            self.scroll.place(relwidth=1, relheight=1)
            self.hint_slot.pack(side="bottom", fill="x", before=self._shell)
        elif not needed and self.scroll.winfo_manager():
            self.scroll.place_forget()
            self.hint_slot.pack_forget()
        self._scrolled(*self.canvas.yview())

    def _chrome_height(self):
        return (2 * int(self._shell.cget("pady")) + self._heading.winfo_reqheight()
                + self._footer.winfo_reqheight() + self.controls.winfo_reqheight() + 6)

    def _queue_fit(self):
        if self._fit_job is not None:
            self.root.after_cancel(self._fit_job)
        self._fit_job = self.root.after(45, self._fit)

    def _available_height(self):
        # Tk's screenheight may describe the primary screen. Use the work
        # area of this window's monitor, excluding its taskbar, on Windows.
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes as w
            class MonitorInfo(ctypes.Structure):
                _fields_ = [("size", w.DWORD), ("monitor", w.RECT),
                            ("work", w.RECT), ("flags", w.DWORD)]
            user = ctypes.windll.user32
            user.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
            user.MonitorFromWindow.restype = w.HANDLE
            user.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(MonitorInfo)]
            handle = user.MonitorFromWindow(self.root.winfo_id(), 2)
            info = MonitorInfo()
            info.size = ctypes.sizeof(info)
            if handle and user.GetMonitorInfoW(handle, ctypes.byref(info)):
                return info.work.bottom - self.root.winfo_rooty() - 12
        return self.root.winfo_vrooty() + self.root.winfo_vrootheight() - self.root.winfo_rooty() - 40

    def _fit(self):
        self._fit_job = None
        if not self.root.winfo_ismapped():
            return
        maximized = self.root.state() == "zoomed" or bool(self.root.attributes("-fullscreen"))
        if sys.platform.startswith("linux"):
            try:
                maximized |= bool(self.root.attributes("-zoomed"))
            except tk.TclError:
                pass
        if self.root.state() == "normal" and not maximized:
            chrome = self._chrome_height()
            target = max(self.root.minsize()[1], min(chrome + self.content.winfo_reqheight() + 2, self._available_height()))
            if abs(target - self.root.winfo_height()) > 1:
                self.root.geometry(f"{self.root.winfo_width()}x{target}")
        self._update_scroll()
        if self._new_objective:
            self.canvas.yview_moveto(0)
            self._new_objective = False

    @staticmethod
    def _scan_text(row: dict[str, object]) -> str:
        if row.get("done"):
            return "COMPLETE"
        total = int(row.get("total", 0))
        complete = int(row.get("complete", 0))
        return f"{complete} OF {total} SCANNED" if total else "AWAITING DATA"

    def render(self, view: dict[str, object]) -> None:
        signature = repr(view)
        if signature == self.last_signature:
            return
        self.last_signature = signature
        locations = view.get("locations", [])
        if locations != self.locations:
            self.locations = locations
            self.location_menu.delete(0, "end")
            for row in locations:
                label, system = row["label"], row["system"]
                self.location_menu.add_command(label=f"{label}  ·  {system}",
                    command=lambda l=label, s=system: self._copy_location(l, s))
            if not locations:
                self.location_menu.add_command(label="No destinations unlocked yet", state="disabled")
        self.title.configure(text=str(view.get("title", "LIVING WORLD")).upper())
        self.clue.configure(text=str(view.get("clue", "Follow the current mission audio instructions.")))

        clocks = view.get("countdowns", [])
        self.clock_data = clocks if isinstance(clocks, list) else []
        if len(self.clock_widgets) != len(self.clock_data):
            for label, digits in self.clock_widgets:
                label.destroy(); digits.destroy()
            self.clock_widgets = []
            for clock in self.clock_data:
                label = tk.Label(self.countdown_panel, bg=BG, fg=MUTED, font=("Segoe UI", 10))
                digits = tk.Label(self.countdown_panel, bg=BG, font=(self.clock_font, 38, "bold"), pady=2)
                label.pack(fill="x"); digits.pack(fill="x")
                self.clock_widgets.append((label, digits))
        if self.clock_data:
            self.countdown_panel.pack(fill="x", **({"before": self.survey_panel} if self.survey_panel.winfo_manager() else {}))
        else:
            self.countdown_panel.pack_forget()
        self._paint_clocks()

        rows = view.get("survey", [])
        rows = rows if isinstance(rows, list) else []
        if rows:
            if not self.survey_panel.winfo_manager():
                self.survey_panel.pack(fill="x", pady=(0, 2))
            for index, widgets in enumerate(self.survey_rows):
                if index >= len(rows) or not isinstance(rows[index], dict):
                    for widget in widgets:
                        widget.grid_remove()
                    continue
                row = rows[index]
                for widget in widgets:
                    widget.grid()
                widgets[0].configure(text=str(row.get("label", "LOCATION")))
                window = str(row.get("window", "CLOSED"))
                detail = f"{window}  ·  {row.get('change_label', '')} {row.get('change_in', 'unknown')}"
                widgets[1].configure(text=detail, fg=GREEN if window == "OPEN" else AMBER)
                widgets[2].configure(text=self._scan_text(row), fg=GREEN if row.get("done") else MUTED)
        else:
            self.survey_panel.pack_forget()
        key = (view.get("clue"), view.get("title"), len(rows),
               tuple(clock.get("label") for clock in self.clock_data))
        if key != self._last_key:
            self._new_objective = True
            self._last_key = key
            self._queue_fit()

        state = str(view.get("cockpit_state", "WAITING"))
        theme = str(view.get("cockpit_theme", "Reactive Cockpit"))
        self.cockpit.configure(text=f"COCKPIT  {state}   ·   {theme}")
        if view.get("show_scanner"):
            scanner = str(view.get("scanner", "OFF"))
            self.scanner.configure(text=f"SCANNER  {scanner}", fg=GREEN if scanner == "ON" else MUTED)
        else:
            self.scanner.configure(text="")

    def _paint_clocks(self) -> None:
        for clock, (label, digits) in zip(self.clock_data, self.clock_widgets):
            value = display_clock(clock)
            suffix = "  /  PAUSED" if value["status"] == "paused" else "  /  TIME EXPIRED" if value["status"] == "expired" else ""
            label.configure(text=value["label"].upper() + suffix)
            digits.configure(text=value["text"], fg=value["color"])

    def animate_clocks(self) -> None:
        self._paint_clocks()
        self.root.after(33, self.animate_clocks)

    def refresh(self) -> None:
        try:
            self.render(self.source.read())
        except Exception:
            # Briefly locked runtime files must never interfere with the cockpit
            # or story engine. The next refresh retries automatically.
            pass
        self.root.after(300, self.refresh)

    def run(self) -> int:
        self.refresh()
        self.animate_clocks()
        self.root.mainloop()
        return 0


def main() -> int:
    return ReaderWindow().run()


if __name__ == "__main__":
    raise SystemExit(main())
