"""
Łączenie PDF do druku (np. worksheety z eslpathway.com).

- lista PDF-ów z wybranego folderu (domyślnie Pobrane), najnowsze na górze
- kliknij plik, żeby go zaznaczyć / odznaczyć; kolejność możesz zmieniać
- każdy arkusz może zaczynać się na nowej kartce (dokładana pusta strona)
- tryb "druk dwustronny ręcznie": 2 pliki – przody i tyły

Uruchomienie: dwuklik w "Uruchom.bat" albo:  python laczenie_pdf.py
"""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

# pythonw (bez konsoli) nie ma stdout/stderr – błędy idą do pliku blad.log
_LOG = Path(__file__).with_name("blad.log")
if sys.stderr is None:
    sys.stderr = open(_LOG, "a", encoding="utf-8")
if sys.stdout is None:
    sys.stdout = sys.stderr

# biblioteka pypdf leży w podfolderze "lib" obok programu
sys.path.insert(0, str(Path(__file__).with_name("lib")))

try:
    import json
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from pypdf import PdfReader, PdfWriter
except Exception:
    with open(_LOG, "a", encoding="utf-8") as _fh:
        _fh.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S} (start) ---\n")
        _fh.write(f"python: {sys.executable}\n")
        traceback.print_exc(file=_fh)
    raise

APP_TITLE = "Łączenie PDF do druku"
CONFIG_PATH = Path.home() / ".laczenie_pdf.json"
CHECK_ON, CHECK_OFF = "☑", "☐"


# ---------------------------------------------------------------- logika PDF

def open_reader(path: Path) -> PdfReader:
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        reader.decrypt("")
    return reader


def page_count(path: Path) -> int:
    try:
        return len(open_reader(path).pages)
    except Exception:
        return -1


def collect_pages(files, blank_after_odd: bool):
    """Zwraca listę stron (obiekty stron lub ('blank', w, h))."""
    pages = []
    for f in files:
        reader = open_reader(f)
        doc_pages = list(reader.pages)
        pages.extend(doc_pages)
        if blank_after_odd and len(doc_pages) % 2 == 1:
            box = doc_pages[-1].mediabox
            pages.append(("blank", float(box.width), float(box.height)))
    return pages


def write_pages(pages, out_path: Path):
    writer = PdfWriter()
    last_size = (595.28, 841.89)  # A4
    for p in pages:
        if isinstance(p, tuple):
            _, w, h = p
            writer.add_blank_page(width=w, height=h)
            last_size = (w, h)
        else:
            writer.add_page(p)
            last_size = (float(p.mediabox.width), float(p.mediabox.height))
    with open(out_path, "wb") as fh:
        writer.write(fh)


def blank_like(pages):
    if not pages:
        return ("blank", 595.28, 841.89)
    p = pages[-1]
    if isinstance(p, tuple):
        return p
    return ("blank", float(p.mediabox.width), float(p.mediabox.height))


def make_duplex(pages, reverse_back: bool = False):
    """Dzieli strony na przody (1,3,5...) i tyły (2,4,6...)."""
    pages = list(pages)
    if len(pages) % 2 == 1:
        pages.append(blank_like(pages))
    front = pages[0::2]
    back = pages[1::2]
    if reverse_back:
        back.reverse()
    return front, back


# ---------------------------------------------------------------- ustawienia

def load_config():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg):
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def default_folder() -> Path:
    d = Path.home() / "Downloads"
    return d if d.exists() else Path.home()


# ---------------------------------------------------------------- interfejs

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1100x650")
        self.minsize(900, 500)

        self.cfg = load_config()
        self.folder = Path(self.cfg.get("folder", str(default_folder())))
        if not self.folder.exists():
            self.folder = default_folder()

        self.all_files = []          # lista Path w folderze
        self.selected = []           # kolejność do złączenia (Path)
        self.pages_cache = {}        # Path -> liczba stron

        self.var_search = tk.StringVar()
        self.var_blank = tk.BooleanVar(value=self.cfg.get("blank_after_odd", True))
        self.var_open = tk.BooleanVar(value=self.cfg.get("open_after", True))

        self._build_ui()
        self.refresh_files()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---- budowa okna
    def _build_ui(self):
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Treeview", rowheight=24)
        style.configure("Big.TButton", font=("Segoe UI", 11, "bold"), padding=8)

        top = ttk.Frame(self, padding=(10, 10, 10, 0))
        top.pack(fill="x")
        ttk.Label(top, text="Folder:").pack(side="left")
        self.lbl_folder = ttk.Label(top, text=str(self.folder), foreground="#555")
        self.lbl_folder.pack(side="left", padx=6)
        ttk.Button(top, text="Zmień folder…", command=self.choose_folder).pack(side="left")
        ttk.Button(top, text="Odśwież", command=self.refresh_files).pack(side="left", padx=4)

        main = ttk.PanedWindow(self, orient="horizontal")
        main.pack(fill="both", expand=True, padx=10, pady=10)

        # --- lewa: pliki w folderze
        left = ttk.Frame(main)
        main.add(left, weight=3)

        srow = ttk.Frame(left)
        srow.pack(fill="x", pady=(0, 6))
        ttk.Label(srow, text="Szukaj:").pack(side="left")
        ent = ttk.Entry(srow, textvariable=self.var_search)
        ent.pack(side="left", fill="x", expand=True, padx=6)
        self.var_search.trace_add("write", lambda *_: self.fill_file_list())
        ttk.Button(srow, text="Odznacz wszystko", command=self.clear_selection).pack(side="left")

        cols = ("chk", "name", "date", "size")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("chk", text="")
        self.tree.heading("name", text="Plik (kliknij, żeby zaznaczyć)")
        self.tree.heading("date", text="Pobrano")
        self.tree.heading("size", text="Rozmiar")
        self.tree.column("chk", width=34, anchor="center", stretch=False)
        self.tree.column("name", width=380)
        self.tree.column("date", width=130, anchor="center", stretch=False)
        self.tree.column("size", width=80, anchor="e", stretch=False)
        self.tree.tag_configure("on", background="#e3f2e1")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<ButtonRelease-1>", self.on_tree_click)
        self.tree.bind("<space>", self.on_tree_space)
        self.tree.bind("<Return>", self.on_tree_space)

        # --- prawa: wybrane + opcje
        right = ttk.Frame(main, padding=(10, 0, 0, 0))
        main.add(right, weight=2)

        ttk.Label(right, text="Do złączenia (w tej kolejności):",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        lrow = ttk.Frame(right)
        lrow.pack(fill="both", expand=True, pady=4)
        self.lst = tk.Listbox(lrow, activestyle="none", font=("Segoe UI", 10),
                              selectbackground="#3b7dd8")
        self.lst.pack(side="left", fill="both", expand=True)
        btns = ttk.Frame(lrow, padding=(6, 0, 0, 0))
        btns.pack(side="left", fill="y")
        ttk.Button(btns, text="▲ W górę", command=lambda: self.move(-1)).pack(fill="x")
        ttk.Button(btns, text="▼ W dół", command=lambda: self.move(1)).pack(fill="x", pady=4)
        ttk.Button(btns, text="✕ Usuń", command=self.remove_selected).pack(fill="x")
        ttk.Button(btns, text="A→Z", command=self.sort_by_name).pack(fill="x", pady=(16, 0))

        self.lbl_summary = ttk.Label(right, text="", foreground="#333")
        self.lbl_summary.pack(anchor="w", pady=(0, 8))

        opts = ttk.LabelFrame(right, text="Opcje druku", padding=8)
        opts.pack(fill="x")
        ttk.Checkbutton(opts, text="Każdy arkusz zaczyna się na nowej kartce\n"
                                   "(dokłada pustą stronę po plikach o nieparzystej liczbie stron)",
                        variable=self.var_blank, command=self.update_summary).pack(anchor="w")
        ttk.Separator(opts).pack(fill="x", pady=6)
        ttk.Label(opts, text="Zawsze powstają 2 pliki: PRZODY (str. 1, 3, 5…)\n"
                             "i TYŁY (str. 2, 4, 6…).").pack(anchor="w")
        ttk.Separator(opts).pack(fill="x", pady=6)
        ttk.Checkbutton(opts, text="Po zapisaniu prowadź mnie przez drukowanie\n"
                                   "(otwiera PRZODY, a po odwróceniu kartek TYŁY)",
                        variable=self.var_open).pack(anchor="w")

        ttk.Button(right, text="Złącz i zapisz", style="Big.TButton",
                   command=self.do_merge).pack(fill="x", pady=(10, 0))
        ttk.Button(right, text="Jak drukować dwustronnie?",
                   command=self.show_duplex_help).pack(fill="x", pady=(6, 0))

        self.update_summary()

    # ---- lista plików
    def choose_folder(self):
        d = filedialog.askdirectory(initialdir=str(self.folder), title="Wybierz folder z PDF")
        if d:
            self.folder = Path(d)
            self.lbl_folder.config(text=str(self.folder))
            self.refresh_files()

    def refresh_files(self):
        try:
            files = [p for p in self.folder.iterdir()
                     if p.is_file() and p.suffix.lower() == ".pdf"]
        except OSError as e:
            messagebox.showerror(APP_TITLE, f"Nie mogę odczytać folderu:\n{e}")
            files = []
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        self.all_files = files
        self.selected = [p for p in self.selected if p.exists()]
        self.fill_file_list()
        self.fill_selected_list()

    def fill_file_list(self):
        q = self.var_search.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        for p in self.all_files:
            if q and q not in p.name.lower():
                continue
            st = p.stat()
            on = p in self.selected
            self.tree.insert("", "end", iid=str(p), tags=("on",) if on else (),
                             values=(CHECK_ON if on else CHECK_OFF, p.name,
                                     datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                                     f"{st.st_size / 1024:.0f} KB"))

    def toggle(self, iid):
        p = Path(iid)
        if p in self.selected:
            self.selected.remove(p)
        else:
            self.selected.append(p)
            if p not in self.pages_cache:
                self.pages_cache[p] = page_count(p)
        on = p in self.selected
        self.tree.set(iid, "chk", CHECK_ON if on else CHECK_OFF)
        self.tree.item(iid, tags=("on",) if on else ())
        self.fill_selected_list()

    def on_tree_click(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        iid = self.tree.identify_row(event.y)
        if iid:
            self.toggle(iid)

    def on_tree_space(self, _event):
        iid = self.tree.focus()
        if iid:
            self.toggle(iid)
        return "break"

    def clear_selection(self):
        self.selected.clear()
        self.fill_file_list()
        self.fill_selected_list()

    # ---- lista wybranych
    def fill_selected_list(self, keep_index=None):
        self.lst.delete(0, "end")
        for i, p in enumerate(self.selected, 1):
            n = self.pages_cache.get(p, -1)
            pages = "błąd!" if n < 0 else f"{n} str."
            self.lst.insert("end", f"{i}. {p.name}   ({pages})")
        if keep_index is not None and 0 <= keep_index < len(self.selected):
            self.lst.selection_set(keep_index)
            self.lst.see(keep_index)
        self.update_summary()

    def move(self, delta):
        sel = self.lst.curselection()
        if not sel:
            return
        i = sel[0]
        j = i + delta
        if 0 <= j < len(self.selected):
            self.selected[i], self.selected[j] = self.selected[j], self.selected[i]
            self.fill_selected_list(keep_index=j)

    def remove_selected(self):
        sel = self.lst.curselection()
        if not sel:
            return
        self.selected.pop(sel[0])
        self.fill_file_list()
        self.fill_selected_list(keep_index=min(sel[0], len(self.selected) - 1))

    def sort_by_name(self):
        self.selected.sort(key=lambda p: p.name.lower())
        self.fill_selected_list()

    def update_summary(self):
        counts = [self.pages_cache.get(p, 0) for p in self.selected]
        total = sum(max(c, 0) for c in counts)
        blanks = sum(1 for c in counts if c > 0 and c % 2 == 1) if self.var_blank.get() else 0
        all_pages = total + blanks
        if all_pages % 2 == 1:
            all_pages += 1
            blanks += 1
        sheets = all_pages // 2
        txt = f"Plików: {len(self.selected)} · stron: {total}"
        if blanks:
            txt += f" + {blanks} pustych"
        txt += f" · kartek: {sheets}"
        self.lbl_summary.config(text=txt)

    # ---- zapis
    def do_merge(self):
        if not self.selected:
            messagebox.showinfo(APP_TITLE, "Najpierw zaznacz pliki PDF na liście po lewej.")
            return
        bad = [p.name for p in self.selected if self.pages_cache.get(p, -1) < 0]
        if bad:
            messagebox.showerror(APP_TITLE, "Tych plików nie da się otworzyć:\n\n" + "\n".join(bad))
            return

        out_dir = self.folder / "Do druku"
        out_dir.mkdir(exist_ok=True)
        default_name = f"do_druku_{datetime.now():%Y-%m-%d_%H%M}.pdf"
        out = filedialog.asksaveasfilename(
            title="Zapisz złączony PDF", initialdir=str(out_dir), initialfile=default_name,
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not out:
            return
        out = Path(out)

        try:
            self.config(cursor="watch")
            self.update_idletasks()
            pages = collect_pages(self.selected, self.var_blank.get())
            front, back = make_duplex(pages)
            f1 = out.with_name(out.stem + "_1_PRZODY.pdf")
            f2 = out.with_name(out.stem + "_2_TYLY.pdf")
            write_pages(front, f1)
            write_pages(back, f2)
        except Exception as e:
            traceback.print_exc()
            messagebox.showerror(APP_TITLE, f"Coś poszło nie tak:\n{e}")
            return
        finally:
            self.config(cursor="")

        if not self.var_open.get():
            messagebox.showinfo(APP_TITLE, f"Zapisano:\n\n{f1}\n{f2}")
            return

        messagebox.showinfo(APP_TITLE, (
            f"Zapisano 2 pliki ({len(front)} kartek).\n\n"
            "KROK 1: Kliknij OK – otworzę plik PRZODY.\nWydrukuj go."))
        self._open(f1)
        if messagebox.askokcancel(APP_TITLE, (
                "KROK 2: Gdy przody się wydrukują:\n"
                "• weź cały stos kartek z tacy (nie tasuj),\n"
                "• odwróć go i włóż z powrotem do podajnika.\n\n"
                "KROK 3: Kliknij OK – otworzę plik TYŁY.\nWydrukuj go.")):
            self._open(f2)
        else:
            messagebox.showinfo(APP_TITLE, f"Plik z tyłami czeka tutaj:\n\n{f2}")

    @staticmethod
    def _open(path):
        try:
            os.startfile(path)
        except Exception:
            pass

    def show_duplex_help(self):
        messagebox.showinfo(APP_TITLE, (
            "Druk dwustronny bez dupleksu w drukarce\n\n"
            "Program robi 2 pliki (w tej samej kolejności arkuszy):\n"
            "  • _1_PRZODY – strony 1, 3, 5, …\n"
            "  • _2_TYLY – strony 2, 4, 6, …\n"
            "Tył 1. kartki jest pierwszy w pliku TYLY, tył 2. kartki drugi itd.\n\n"
            "Kroki:\n"
            "1. Wydrukuj plik PRZODY.\n"
            "2. Ułóż kartki tak, żeby 1. kartka była pierwsza do pobrania\n"
            "   przez drukarkę, i włóż je zadrukowaną stroną odpowiednio\n"
            "   do Twojej drukarki.\n"
            "3. Wydrukuj plik TYLY.\n\n"
            "Wskazówki:\n"
            "  • tył jest do góry nogami → obróć stos o 180° przy wkładaniu,\n"
            "  • tył wydrukował się na tej samej stronie co przód → włóż stos\n"
            "    drugą stroną."))

    def on_close(self):
        self.cfg.update({
            "folder": str(self.folder),
            "blank_after_odd": self.var_blank.get(),
            "open_after": self.var_open.get(),
        })
        save_config(self.cfg)
        self.destroy()


LOG_PATH = Path(__file__).with_name("blad.log")


def log_error(exc_type, exc, tb):
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n")
        traceback.print_exception(exc_type, exc, tb, file=fh)


if __name__ == "__main__":
    try:
        app = App()
        app.report_callback_exception = log_error
        # wyciągnij okno na wierzch
        app.lift()
        app.attributes("-topmost", True)
        app.after(500, lambda: app.attributes("-topmost", False))
        app.focus_force()
        app.mainloop()
    except Exception:
        log_error(*sys.exc_info())
        try:
            messagebox.showerror(APP_TITLE, f"Program nie mógł się uruchomić.\nSzczegóły w pliku:\n{LOG_PATH}")
        except Exception:
            pass
