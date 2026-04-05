import tkinter as tk
import json
import re
import datetime as dt
import csv
import io
from tkinter import filedialog, messagebox
from pathlib import Path

from parse_decklists import clean_decklists, merge_decklists, parse_decklist


class DecklistParserUI:
    LIBRARY_FILENAME_RE = re.compile(r"^library_(\d{2})[-_](\d{2})[-_](\d{2})(?:\.txt)?$")

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Decklist Parser")
        self.root.geometry("1000x650")

        # Base directory for decklists, relative to where the app is launched.
        self.base_dir = Path.cwd() / "decklists"
        # Library directory, relative to this file so it works no matter the CWD.
        self.library_dir = Path(__file__).resolve().parent / "library"
        self.parsed_output: dict[str, dict[str, int]] = {}
        self.master_deck: dict[str, int] = {}
        self.file_paths: list[Path] = []
        self._library_cache: tuple[Path | None, float | None, dict[str, int]] = (None, None, {})

        self.output_format_var = tk.StringVar(value="json")
        self.view_mode_var = tk.StringVar(value="parsed")

        self._build_ui()
        self.refresh_file_list()

    @staticmethod
    def _canonicalize_card_name(name: str) -> str:
        # Compare card names in a punctuation-insensitive way so commas (present/absent),
        # " - " substitutions, and trailing punctuation don't affect matching.
        name = name.strip().lower()
        name = re.sub(r"[^a-z0-9]+", " ", name)
        name = re.sub(r"\s+", " ", name).strip()
        return name

    def _find_latest_library_file(self) -> Path | None:
        if not self.library_dir.exists() or not self.library_dir.is_dir():
            return None

        candidates: list[tuple[dt.date, Path]] = []
        for p in self.library_dir.iterdir():
            if not p.is_file():
                continue
            m = self.LIBRARY_FILENAME_RE.match(p.name)
            if not m:
                continue

            dd, mm, yy = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            yyyy = 2000 + yy
            try:
                d = dt.date(yyyy, mm, dd)
            except ValueError:
                continue
            candidates.append((d, p))

        if not candidates:
            return None

        candidates.sort(key=lambda t: t[0])
        return candidates[-1][1]

    def _load_library_counts(self) -> tuple[Path | None, dict[str, int]]:
        latest = self._find_latest_library_file()
        if latest is None:
            return None, {}

        try:
            mtime = latest.stat().st_mtime
        except OSError:
            return None, {}

        cached_path, cached_mtime, cached_counts = self._library_cache
        if cached_path == latest and cached_mtime == mtime:
            return latest, cached_counts

        counts: dict[str, int] = {}
        for raw_line in latest.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue

            # Most library lines are "N Card Name", but tolerate "Card Name" as well.
            m = re.match(r"^\s*\d+\s+(.+?)\s*$", line)
            if m:
                n = int(line.split(None, 1)[0])
                card_name = m.group(1)
            else:
                n = 1
                card_name = line

            key = self._canonicalize_card_name(card_name)
            if not key:
                continue
            counts[key] = counts.get(key, 0) + n

        self._library_cache = (latest, mtime, counts)
        return latest, counts

    def _filter_decklists_missing_from_library(
        self, decklists: dict[str, dict[str, int]]
    ) -> dict[str, dict[str, int]]:
        _, lib_counts = self._load_library_counts()
        if not lib_counts:
            # If there's no library file (or it is empty), don't filter anything out.
            return decklists

        filtered: dict[str, dict[str, int]] = {}
        for deck_name, deck in decklists.items():
            out: dict[str, int] = {}
            for card_name, count in deck.items():
                key = self._canonicalize_card_name(card_name)
                owned = lib_counts.get(key, 0)
                missing = max(0, int(count) - int(owned))
                if missing:
                    out[card_name] = missing
            filtered[deck_name] = out

        return filtered

    def _build_ui(self) -> None:
        top_frame = tk.Frame(self.root)
        top_frame.pack(fill=tk.X, padx=12, pady=8)

        tk.Label(top_frame, text="Decklists directory:").pack(side=tk.LEFT)

        self.dir_var = tk.StringVar(value=str(self.base_dir))
        self.dir_entry = tk.Entry(top_frame, textvariable=self.dir_var)
        self.dir_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)

        tk.Button(top_frame, text="Browse", command=self.choose_directory).pack(side=tk.LEFT)
        tk.Button(top_frame, text="Load Files", command=self.load_files).pack(side=tk.LEFT, padx=(8, 0))
        tk.Button(top_frame, text="Add Files", command=self.add_files).pack(side=tk.LEFT, padx=(8, 0))
        tk.Button(top_frame, text="Refresh", command=self.refresh_file_list).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        middle_frame = tk.Frame(self.root)
        middle_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 8))

        left_panel = tk.Frame(middle_frame)
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)

        tk.Label(left_panel, text="Select .txt files to parse:").pack(anchor="w")

        self.file_listbox = tk.Listbox(left_panel, selectmode=tk.MULTIPLE, width=45, height=16)
        self.file_listbox.pack(side=tk.TOP, fill=tk.BOTH, expand=False, pady=(6, 0))

        file_scrollbar = tk.Scrollbar(left_panel, orient=tk.VERTICAL, command=self.file_listbox.yview)
        file_scrollbar.place(in_=self.file_listbox, relx=1.0, rely=0.0, relheight=1.0, anchor="ne")
        self.file_listbox.config(yscrollcommand=file_scrollbar.set)

        tk.Label(left_panel, text="Loaded decklists:").pack(anchor="w", pady=(10, 0))

        self.parsed_listbox = tk.Listbox(left_panel, selectmode=tk.SINGLE, width=45, height=10)
        self.parsed_listbox.pack(side=tk.TOP, fill=tk.BOTH, expand=True, pady=(6, 0))

        parsed_scrollbar = tk.Scrollbar(left_panel, orient=tk.VERTICAL, command=self.parsed_listbox.yview)
        parsed_scrollbar.place(in_=self.parsed_listbox, relx=1.0, rely=0.0, relheight=1.0, anchor="ne")
        self.parsed_listbox.config(yscrollcommand=parsed_scrollbar.set)

        right_panel = tk.Frame(middle_frame)
        right_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(12, 0))

        tk.Label(right_panel, text="Missing from library preview:").pack(anchor="w")

        self.output_text = tk.Text(right_panel, wrap="none")
        self.output_text.pack(fill=tk.BOTH, expand=True, pady=(6, 0))

        bottom_frame = tk.Frame(self.root)
        bottom_frame.pack(fill=tk.X, padx=12, pady=(0, 12))

        tk.Button(bottom_frame, text="Parse Selected", command=self.parse_selected).pack(side=tk.LEFT)
        tk.Button(bottom_frame, text="Save Output", command=self.save_output).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        tk.Label(bottom_frame, text="Output format:").pack(side=tk.LEFT, padx=(16, 4))
        format_menu = tk.OptionMenu(
            bottom_frame,
            self.output_format_var,
            "json",
            "clean_decklist",
            "csv",
            command=lambda _: self.refresh_preview(),
        )
        format_menu.pack(side=tk.LEFT)

        tk.Label(bottom_frame, text="View:").pack(side=tk.LEFT, padx=(16, 4))
        view_menu = tk.OptionMenu(
            bottom_frame,
            self.view_mode_var,
            "parsed",
            "master",
            command=lambda _: self.refresh_preview(),
        )
        view_menu.pack(side=tk.LEFT)

    def choose_directory(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.dir_var.get() or str(Path.cwd()))
        if chosen:
            self.dir_var.set(chosen)
            self.refresh_file_list()

    def refresh_file_list(self) -> None:
        base_dir = Path(self.dir_var.get()).expanduser()
        self.base_dir = base_dir

        self.file_listbox.delete(0, tk.END)
        self.file_paths = []

        if not base_dir.exists() or not base_dir.is_dir():
            messagebox.showwarning("Directory not found", f"Directory not found:\n{base_dir}")
            return

        txt_files = sorted(base_dir.rglob("*.txt"))
        for file_path in txt_files:
            self.file_paths.append(file_path)
            rel = file_path.relative_to(base_dir)
            self.file_listbox.insert(tk.END, str(rel))

        if not txt_files:
            messagebox.showinfo("No files", f"No .txt files found under:\n{base_dir}")

    def add_files(self) -> None:
        selected = filedialog.askopenfilenames(
            title="Select decklist text files",
            initialdir=self.dir_var.get() or str(Path.cwd()),
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not selected:
            return

        for raw_path in selected:
            file_path = Path(raw_path)
            if file_path in self.file_paths:
                continue
            self.file_paths.append(file_path)
            try:
                label = str(file_path.relative_to(self.base_dir))
            except ValueError:
                label = str(file_path)
            self.file_listbox.insert(tk.END, label)

    def load_files(self) -> None:
        selected = filedialog.askopenfilenames(
            title="Load decklist text files",
            initialdir=self.dir_var.get() or str(Path.cwd()),
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not selected:
            return

        parsed: dict[str, dict[str, int]] = {}
        for raw_path in selected:
            full_path = Path(raw_path)
            try:
                key = str(full_path.relative_to(self.base_dir))
            except ValueError:
                key = str(full_path)
            parsed[key] = parse_decklist(full_path.read_text(encoding="utf-8"))

        self.set_parsed_data(parsed)

    def parse_selected(self) -> None:
        selected_indices = self.file_listbox.curselection()
        if not selected_indices:
            messagebox.showwarning("No selection", "Select at least one .txt file.")
            return

        parsed: dict[str, dict[str, int]] = {}

        for idx in selected_indices:
            full_path = self.file_paths[idx]
            try:
                key = str(full_path.relative_to(self.base_dir))
            except ValueError:
                key = str(full_path)
            parsed[key] = parse_decklist(full_path.read_text(encoding="utf-8"))

        self.set_parsed_data(parsed)

    def set_parsed_data(self, parsed: dict[str, dict[str, int]]) -> None:
        self.parsed_output = parsed
        self.master_deck = merge_decklists(parsed) if parsed else {}
        self.refresh_parsed_list()
        self.refresh_preview()

    def current_output_decklists(self) -> dict[str, dict[str, int]]:
        if self.view_mode_var.get() == "master":
            if not self.master_deck:
                return {}
            base = {"master": self.master_deck}
        else:
            base = self.parsed_output

        # Always filter the view down to items that are missing from the latest library file.
        return self._filter_decklists_missing_from_library(base)

    def refresh_parsed_list(self) -> None:
        self.parsed_listbox.delete(0, tk.END)
        for deck_name in self.current_output_decklists():
            self.parsed_listbox.insert(tk.END, deck_name)

    def build_output_text(self) -> str:
        current_output = self.current_output_decklists()
        if self.output_format_var.get() == "clean_decklist":
            return clean_decklists(current_output)
        if self.output_format_var.get() == "csv":
            return self._decklists_to_csv(current_output)
        return json.dumps(current_output, indent=2, ensure_ascii=True)

    @staticmethod
    def _decklists_to_csv(decklists: dict[str, dict[str, int]]) -> str:
        # Columns:
        # - deck: decklist filename (or "master")
        # - missing: missing count (after library diffing)
        # - card: card name (as parsed)
        out = io.StringIO()
        w = csv.writer(out, lineterminator="\n")
        w.writerow(["missing", "card"])
        for deck_name in sorted(decklists):
            deck = decklists[deck_name]
            for card_name in sorted(deck):
                w.writerow([deck[card_name], card_name])
        return out.getvalue().rstrip("\n")

    def refresh_preview(self) -> None:
        self.refresh_parsed_list()
        self.output_text.delete("1.0", tk.END)
        if not self.current_output_decklists():
            return
        latest_lib, _ = self._load_library_counts()
        header = ""
        if latest_lib is not None:
            header = f"# Latest library: {latest_lib.name}\n# Showing cards missing from library\n\n"
        else:
            header = "# No library_*.txt found under the library directory; showing all parsed cards.\n\n"
        self.output_text.insert("1.0", header + self.build_output_text())

    def save_output(self) -> None:
        if not self.parsed_output:
            messagebox.showwarning("No parsed data", "Parse selected files before saving.")
            return

        output_format = self.output_format_var.get()
        is_clean = output_format == "clean_decklist"
        is_csv = output_format == "csv"
        if is_clean:
            default_name = "decklists_selected_missing.txt"
            extension = ".txt"
            filetypes = [("Text files", "*.txt"), ("All files", "*.*")]
        elif is_csv:
            default_name = "decklists_selected_missing.csv"
            extension = ".csv"
            filetypes = [("CSV files", "*.csv"), ("All files", "*.*")]
        else:
            default_name = "decklists_selected_missing.json"
            extension = ".json"
            filetypes = [("JSON files", "*.json"), ("All files", "*.*")]

        output_path = filedialog.asksaveasfilename(
            title="Save parsed decklists",
            defaultextension=extension,
            initialfile=default_name,
            filetypes=filetypes,
        )

        if not output_path:
            return

        Path(output_path).write_text(self.build_output_text(), encoding="utf-8")
        messagebox.showinfo("Saved", f"Saved output to:\n{output_path}")


def main() -> None:
    root = tk.Tk()
    DecklistParserUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
