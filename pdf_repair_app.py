#!/usr/bin/env python3
"""Small local GUI for repairing PDFs without using a terminal."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from repair_pdf import repair

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    DND_AVAILABLE = True
except ImportError:
    DND_AVAILABLE = False


def output_for(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}_repaired{input_path.suffix}")


def open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


class PDFRepairApp:
    def __init__(self) -> None:
        root_class = TkinterDnD.Tk if DND_AVAILABLE else tk.Tk
        self.root = root_class()
        self.root.title("PDF Repair")
        self.root.geometry("560x420")
        self.root.minsize(480, 360)
        self.root.configure(bg="#f7f7f5")

        self.status = tk.StringVar(value="Drop a PDF here, or choose one below.")
        self.last_output: Path | None = None
        self.busy = False
        self.results: queue.Queue[tuple[str, object]] = queue.Queue()
        self.root.after(100, self.process_results)

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", background="#f7f7f5", font=("Arial", 22, "bold"))
        style.configure("Body.TLabel", background="#f7f7f5", font=("Arial", 11))
        style.configure("Status.TLabel", background="#f7f7f5", foreground="#4b5563", font=("Arial", 10))

        frame = ttk.Frame(self.root, padding=32)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Repair a PDF", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text="Make broken text searchable and selectable in Acrobat.\nThe original PDF is never changed.",
            style="Body.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(8, 22))

        self.drop_zone = tk.Label(
            frame,
            text="DROP PDF HERE",
            bg="#ffffff",
            fg="#4a6fa5",
            activebackground="#eef4fb",
            font=("Arial", 17, "bold"),
            relief="solid",
            borderwidth=1,
            height=6,
        )
        self.drop_zone.pack(fill="both", expand=True)
        self.drop_zone.bind("<Button-1>", lambda _event: self.choose_pdf())

        if DND_AVAILABLE:
            self.drop_zone.drop_target_register(DND_FILES)
            self.drop_zone.dnd_bind("<<Drop>>", self.drop_event)
        else:
            self.drop_zone.configure(text="CLICK HERE TO CHOOSE A PDF")

        ttk.Button(frame, text="Choose PDF…", command=self.choose_pdf).pack(pady=(18, 10))
        ttk.Label(frame, textvariable=self.status, style="Status.TLabel", wraplength=480).pack()

        self.open_button = ttk.Button(frame, text="Open repaired PDF", command=self.open_output, state="disabled")
        self.open_button.pack(pady=(12, 0))

        if not DND_AVAILABLE:
            ttk.Label(
                frame,
                text="Drag-and-drop support is not installed; the choose button still works.",
                style="Status.TLabel",
            ).pack(pady=(14, 0))

    def choose_pdf(self) -> None:
        if self.busy:
            return
        selected = filedialog.askopenfilename(
            title="Choose a PDF",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )
        if selected:
            self.start_repair(Path(selected))

    def drop_event(self, event) -> None:
        if self.busy:
            return
        paths = self.root.tk.splitlist(event.data)
        if paths:
            self.start_repair(Path(paths[0]))

    def start_repair(self, input_path: Path) -> None:
        if input_path.suffix.lower() != ".pdf":
            messagebox.showerror("Not a PDF", "Please choose a file ending in .pdf.")
            return
        self.busy = True
        self.open_button.configure(state="disabled")
        self.status.set(f"Repairing {input_path.name}…")
        output_path = output_for(input_path)

        def worker() -> None:
            try:
                stats = repair(input_path, output_path)
            except Exception as exc:  # noqa: BLE001 - show friendly GUI error
                self.results.put(("error", str(exc)))
            else:
                self.results.put(("success", (output_path, stats)))

        threading.Thread(target=worker, daemon=True).start()

    def process_results(self) -> None:
        try:
            result, value = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            if result == "success":
                output_path, stats = value
                self.finished(output_path, stats)
            else:
                self.failed(str(value))
        self.root.after(100, self.process_results)

    def finished(self, output_path: Path, stats) -> None:
        self.busy = False
        self.last_output = output_path
        repaired, _skipped, clip_fixes = stats
        if repaired == 0 and clip_fixes == 0:
            message = f"Already searchable. Created {output_path.name} as a copy."
        else:
            message = f"Done. Created {output_path.name} next to the original PDF."
        self.status.set(message)
        self.open_button.configure(state="normal")

    def failed(self, error: str) -> None:
        self.busy = False
        self.status.set("The PDF could not be repaired.")
        messagebox.showerror("Repair failed", error)

    def open_output(self) -> None:
        if self.last_output and self.last_output.exists():
            open_path(self.last_output)

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    PDFRepairApp().run()
