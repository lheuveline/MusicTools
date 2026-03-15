"""MusicTools – tkinter GUI wrapper around the Collector pipeline."""

import logging
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from io import StringIO
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from src.collector import Collector


class TextHandler(logging.Handler):
    """Logging handler that writes to a tkinter ScrolledText widget."""

    def __init__(self, widget: scrolledtext.ScrolledText) -> None:
        super().__init__()
        self.widget = widget

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record) + "\n"
        self.widget.after(0, self._append, msg)

    def _append(self, msg: str) -> None:
        self.widget.configure(state=tk.NORMAL)
        self.widget.insert(tk.END, msg)
        self.widget.see(tk.END)
        self.widget.configure(state=tk.DISABLED)


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("MusicTools")
        self.geometry("820x620")
        self.minsize(700, 500)

        # Ensure stdout/stderr are never None (PyInstaller console=False)
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w")

        self._build_ui()
        self._setup_logging()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        pad = {"padx": 6, "pady": 3}

        # --- Directory row ---
        row_dir = ttk.Frame(self)
        row_dir.pack(fill=tk.X, **pad)
        ttk.Label(row_dir, text="Directory:").pack(side=tk.LEFT)
        self.var_dir = tk.StringVar()
        ttk.Entry(row_dir, textvariable=self.var_dir, width=60).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 4),
        )
        ttk.Button(row_dir, text="Browse…", command=self._browse_dir).pack(side=tk.LEFT)

        # --- Options row 1 ---
        row_opts1 = ttk.Frame(self)
        row_opts1.pack(fill=tk.X, **pad)

        ttk.Label(row_opts1, text="Extension:").pack(side=tk.LEFT)
        self.var_ext = tk.StringVar()
        ttk.Entry(row_opts1, textvariable=self.var_ext, width=10).pack(
            side=tk.LEFT, padx=(4, 16),
        )

        ttk.Label(row_opts1, text="Backup dir:").pack(side=tk.LEFT)
        self.var_backup = tk.StringVar(value="./backup")
        ttk.Entry(row_opts1, textvariable=self.var_backup, width=20).pack(
            side=tk.LEFT, padx=(4, 16),
        )

        ttk.Label(row_opts1, text="Converted dir:").pack(side=tk.LEFT)
        self.var_converted = tk.StringVar(value="./converted")
        ttk.Entry(row_opts1, textvariable=self.var_converted, width=20).pack(
            side=tk.LEFT, padx=(4, 16),
        )

        ttk.Label(row_opts1, text="Genre:").pack(side=tk.LEFT)
        self.var_genre = tk.StringVar()
        ttk.Entry(row_opts1, textvariable=self.var_genre, width=15).pack(
            side=tk.LEFT, padx=(4, 0),
        )

        # --- Options row 2 (checkboxes) ---
        row_opts2 = ttk.Frame(self)
        row_opts2.pack(fill=tk.X, **pad)

        self.var_full = tk.BooleanVar()
        ttk.Checkbutton(row_opts2, text="Full mode", variable=self.var_full).pack(
            side=tk.LEFT, padx=(0, 12),
        )

        self.var_dryrun = tk.BooleanVar(value=True)
        ttk.Checkbutton(row_opts2, text="Dry run", variable=self.var_dryrun).pack(
            side=tk.LEFT, padx=(0, 12),
        )

        self.var_restore_tags = tk.BooleanVar()
        ttk.Checkbutton(row_opts2, text="Restore tags", variable=self.var_restore_tags).pack(
            side=tk.LEFT, padx=(0, 12),
        )

        self.var_verbose = tk.BooleanVar()
        ttk.Checkbutton(row_opts2, text="Verbose", variable=self.var_verbose).pack(
            side=tk.LEFT,
        )

        # --- Action buttons ---
        row_btns = ttk.Frame(self)
        row_btns.pack(fill=tk.X, **pad)

        self.btn_scan = ttk.Button(row_btns, text="Scan", command=self._on_scan)
        self.btn_scan.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_execute = ttk.Button(
            row_btns, text="Execute", command=self._on_execute, state=tk.DISABLED,
        )
        self.btn_execute.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_clear = ttk.Button(row_btns, text="Clear log", command=self._clear_log)
        self.btn_clear.pack(side=tk.LEFT)

        # --- Progress bar ---
        self.progress = ttk.Progressbar(self, mode="indeterminate")
        self.progress.pack(fill=tk.X, **pad)

        # --- Output area ---
        self.output = scrolledtext.ScrolledText(
            self, wrap=tk.WORD, state=tk.DISABLED, font=("Consolas", 9),
        )
        self.output.pack(fill=tk.BOTH, expand=True, **pad)

        # Configure color tags matching ANSI codes used by the collector
        _ansi_tag_colors = {
            "32": "#22c55e",   # green  (keep)
            "33": "#eab308",   # yellow (tag / warning)
            "31": "#ef4444",   # red    (remove)
            "36": "#06b6d4",   # cyan   (convert)
            "34": "#3b82f6",   # blue   (move)
        }
        for code, color in _ansi_tag_colors.items():
            self.output.tag_configure(f"ansi_{code}", foreground=color)

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def _setup_logging(self) -> None:
        log_dir = Path("logs")
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

        self.text_handler = TextHandler(self.output)
        self.text_handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))

        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s  %(levelname)-8s  %(name)s  %(message)s"),
        )

        root = logging.getLogger()
        root.setLevel(logging.DEBUG)
        root.addHandler(self.text_handler)
        root.addHandler(file_handler)

    def _update_log_level(self) -> None:
        level = logging.DEBUG if self.var_verbose.get() else logging.WARNING
        self.text_handler.setLevel(level)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _browse_dir(self) -> None:
        path = filedialog.askdirectory(title="Select music directory")
        if path:
            self.var_dir.set(path)

    def _clear_log(self) -> None:
        self.output.configure(state=tk.NORMAL)
        self.output.delete("1.0", tk.END)
        self.output.configure(state=tk.DISABLED)

    _ANSI_RE = re.compile(r"\033\[([0-9;]*)m")

    def _log(self, msg: str) -> None:
        self.output.configure(state=tk.NORMAL)
        self._insert_ansi(msg + "\n")
        self.output.see(tk.END)
        self.output.configure(state=tk.DISABLED)

    def _insert_ansi(self, text: str) -> None:
        """Parse ANSI color codes and insert colored text segments."""
        current_tag: str | None = None
        last_end = 0
        for match in self._ANSI_RE.finditer(text):
            # Insert text before this escape sequence
            before = text[last_end:match.start()]
            if before:
                if current_tag:
                    self.output.insert(tk.END, before, current_tag)
                else:
                    self.output.insert(tk.END, before)
            code = match.group(1)
            if code == "0" or code == "":
                current_tag = None        # reset
            else:
                current_tag = f"ansi_{code}"
            last_end = match.end()
        # Insert remaining text after the last escape
        remaining = text[last_end:]
        if remaining:
            if current_tag:
                self.output.insert(tk.END, remaining, current_tag)
            else:
                self.output.insert(tk.END, remaining)

    def _set_busy(self, busy: bool, determinate: bool = False) -> None:
        state = tk.DISABLED if busy else tk.NORMAL
        self.btn_scan.configure(state=state)
        self.btn_execute.configure(state=state)
        if busy:
            if determinate:
                self.progress.configure(mode="determinate", maximum=100, value=0)
            else:
                self.progress.configure(mode="indeterminate")
                self.progress.start(10)
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=0)

    def _update_progress(self, current: int, total: int) -> None:
        self.progress.configure(value=int(current / total * 100))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _on_scan(self) -> None:
        directory = self.var_dir.get().strip()
        if not directory:
            messagebox.showwarning("MusicTools", "Please select a directory.")
            return

        self._update_log_level()
        self._set_busy(True)
        threading.Thread(target=self._run_scan, args=(directory,), daemon=True).start()

    def _run_scan(self, directory: str) -> None:
        try:
            ext = self.var_ext.get().strip() or None
            self.collector = Collector(
                directory,
                extension=ext,
                backup_dir=self.var_backup.get().strip(),
                converted_dir=self.var_converted.get().strip(),
                full=self.var_full.get(),
                restore_tags=self.var_restore_tags.get(),
                genre=self.var_genre.get().strip() or None,
            ).collect()

            # Capture print_plan output
            output = self._capture_stdout(self.collector.print_plan)
            self.after(0, self._log, output)
            self.after(0, self.btn_execute.configure, {"state": tk.NORMAL})
        except Exception as e:
            self.after(0, self._log, f"ERROR: {e}")
        finally:
            self.after(0, self._set_busy, False)

    def _on_execute(self) -> None:
        if not hasattr(self, "collector"):
            return

        if self.var_dryrun.get():
            self._log("Dry-run mode — no changes applied.")
            return

        confirm = messagebox.askyesno(
            "Confirm execution",
            "This will modify files on disk. Proceed?",
        )
        if not confirm:
            return

        self._update_log_level()
        self._set_busy(True, determinate=True)
        threading.Thread(target=self._run_execute, daemon=True).start()

    def _run_execute(self) -> None:
        try:
            def _progress(current: int, total: int) -> None:
                self.after(0, self._update_progress, current, total)

            output = self._capture_stdout(
                lambda: self.collector.execute(progress_callback=_progress),
            )
            if output:
                self.after(0, self._log, output)
            self.after(0, self._log, "Execution complete.")
        except Exception as e:
            self.after(0, self._log, f"ERROR: {e}")
        finally:
            self.after(0, self._set_busy, False)

    @staticmethod
    def _capture_stdout(func) -> str:
        """Call *func* with stdout/stderr redirected to a buffer, always restoring both."""
        buf = StringIO()
        old_stdout, old_stderr = sys.stdout, sys.stderr
        try:
            sys.stdout = buf
            sys.stderr = buf   # tqdm writes to stderr by default
            func()
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr
        return buf.getvalue()

    def _on_close(self) -> None:
        """Terminate the application and all child processes."""
        self.destroy()
        if sys.platform == "win32":
            subprocess.Popen(
                ["taskkill", "/F", "/T", "/PID", str(os.getpid())],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        os._exit(0)


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
