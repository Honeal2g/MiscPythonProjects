"""
Family Tree App — Desktop GUI built with tkinter.
Features: add/edit/delete members, visualize tree, search, import/export JSON.
"""

import json
import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import uuid
from dataclasses import dataclass, field, asdict
from typing import Optional

try:
    from pdf_importer import PDFImporter, ExtractedFamilyTree as _ExtractedPDF
    _PDF_IMPORT_AVAILABLE = True
except ImportError:
    _PDF_IMPORT_AVAILABLE = False


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Person:
    id: str
    name: str
    birth_date: str = ""
    death_date: str = ""
    gender: str = "Unknown"       # Male / Female / Other / Unknown
    notes: str = ""
    parent_ids: list = field(default_factory=list)
    child_ids: list = field(default_factory=list)
    spouse_ids: list = field(default_factory=list)


class FamilyTree:
    def __init__(self):
        self.persons: dict[str, Person] = {}

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def add_person(self, name: str, birth_date="", death_date="",
                   gender="Unknown", notes="") -> Person:
        pid = str(uuid.uuid4())
        p = Person(id=pid, name=name, birth_date=birth_date,
                   death_date=death_date, gender=gender, notes=notes)
        self.persons[pid] = p
        return p

    def remove_person(self, pid: str):
        if pid not in self.persons:
            return
        p = self.persons[pid]
        # Clean up all references
        for other_id in list(p.parent_ids + p.child_ids + p.spouse_ids):
            other = self.persons.get(other_id)
            if other:
                for lst in (other.parent_ids, other.child_ids, other.spouse_ids):
                    if pid in lst:
                        lst.remove(pid)
        del self.persons[pid]

    def link_parent_child(self, parent_id: str, child_id: str):
        parent = self.persons[parent_id]
        child = self.persons[child_id]
        if child_id not in parent.child_ids:
            parent.child_ids.append(child_id)
        if parent_id not in child.parent_ids:
            child.parent_ids.append(parent_id)

    def link_spouse(self, id1: str, id2: str):
        p1 = self.persons[id1]
        p2 = self.persons[id2]
        if id2 not in p1.spouse_ids:
            p1.spouse_ids.append(id2)
        if id1 not in p2.spouse_ids:
            p2.spouse_ids.append(id1)

    def unlink_parent_child(self, parent_id: str, child_id: str):
        parent = self.persons.get(parent_id)
        child = self.persons.get(child_id)
        if parent and child_id in parent.child_ids:
            parent.child_ids.remove(child_id)
        if child and parent_id in child.parent_ids:
            child.parent_ids.remove(parent_id)

    def unlink_spouse(self, id1: str, id2: str):
        p1 = self.persons.get(id1)
        p2 = self.persons.get(id2)
        if p1 and id2 in p1.spouse_ids:
            p1.spouse_ids.remove(id2)
        if p2 and id1 in p2.spouse_ids:
            p2.spouse_ids.remove(id1)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(self, query: str) -> list[Person]:
        q = query.lower()
        return [p for p in self.persons.values() if q in p.name.lower()
                or q in p.notes.lower() or q in p.birth_date.lower()
                or q in p.death_date.lower()]

    # ------------------------------------------------------------------
    # Roots (people with no parents) — useful for tree layout
    # ------------------------------------------------------------------

    def roots(self) -> list[Person]:
        return [p for p in self.persons.values() if not p.parent_ids]

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {pid: asdict(p) for pid, p in self.persons.items()}

    @classmethod
    def from_dict(cls, data: dict) -> "FamilyTree":
        ft = cls()
        for pid, pd in data.items():
            p = Person(**pd)
            ft.persons[pid] = p
        return ft

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path: str) -> "FamilyTree":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------

class PersonDialog(tk.Toplevel):
    """Add or edit a person."""

    def __init__(self, parent, title="Person", person: Optional[Person] = None):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.result: Optional[dict] = None
        self._build(person)
        self.grab_set()
        self.wait_window()

    def _build(self, person: Optional[Person]):
        pad = {"padx": 8, "pady": 4}

        tk.Label(self, text="Name*:").grid(row=0, column=0, sticky="e", **pad)
        self._name = tk.Entry(self, width=30)
        self._name.grid(row=0, column=1, **pad)

        tk.Label(self, text="Birth date:").grid(row=1, column=0, sticky="e", **pad)
        self._birth = tk.Entry(self, width=30)
        self._birth.grid(row=1, column=1, **pad)

        tk.Label(self, text="Death date:").grid(row=2, column=0, sticky="e", **pad)
        self._death = tk.Entry(self, width=30)
        self._death.grid(row=2, column=1, **pad)

        tk.Label(self, text="Gender:").grid(row=3, column=0, sticky="e", **pad)
        self._gender = ttk.Combobox(self, values=["Unknown", "Male", "Female", "Other"],
                                    state="readonly", width=27)
        self._gender.grid(row=3, column=1, **pad)

        tk.Label(self, text="Notes:").grid(row=4, column=0, sticky="ne", **pad)
        self._notes = tk.Text(self, width=30, height=4)
        self._notes.grid(row=4, column=1, **pad)

        btn_frame = tk.Frame(self)
        btn_frame.grid(row=5, column=0, columnspan=2, pady=8)
        tk.Button(btn_frame, text="Save", command=self._save, width=10).pack(side="left", padx=4)
        tk.Button(btn_frame, text="Cancel", command=self.destroy, width=10).pack(side="left", padx=4)

        # Pre-fill if editing
        if person:
            self._name.insert(0, person.name)
            self._birth.insert(0, person.birth_date)
            self._death.insert(0, person.death_date)
            self._gender.set(person.gender)
            self._notes.insert("1.0", person.notes)
        else:
            self._gender.set("Unknown")

    def _save(self):
        name = self._name.get().strip()
        if not name:
            messagebox.showerror("Error", "Name is required.", parent=self)
            return
        self.result = {
            "name": name,
            "birth_date": self._birth.get().strip(),
            "death_date": self._death.get().strip(),
            "gender": self._gender.get(),
            "notes": self._notes.get("1.0", "end-1c").strip(),
        }
        self.destroy()


class RelationshipDialog(tk.Toplevel):
    """Link/unlink two people."""

    def __init__(self, parent, tree: FamilyTree, person: Person):
        super().__init__(parent)
        self.title(f"Relationships — {person.name}")
        self.geometry("480x420")
        self.tree = tree
        self.person = person
        self._build()
        self.grab_set()
        self.wait_window()

    def _build(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        # Parents tab
        pf = tk.Frame(nb)
        nb.add(pf, text="Parents")
        self._build_rel_tab(pf, "parent_ids", "Add Parent", self._add_parent, self._remove_parent)

        # Children tab
        cf = tk.Frame(nb)
        nb.add(cf, text="Children")
        self._build_rel_tab(cf, "child_ids", "Add Child", self._add_child, self._remove_child)

        # Spouses tab
        sf = tk.Frame(nb)
        nb.add(sf, text="Spouses")
        self._build_rel_tab(sf, "spouse_ids", "Add Spouse", self._add_spouse, self._remove_spouse)

        tk.Button(self, text="Close", command=self.destroy, width=10).pack(pady=4)

    def _build_rel_tab(self, frame, id_attr, add_label, add_cmd, remove_cmd):
        lb = tk.Listbox(frame, height=8, width=40)
        lb.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        sb = ttk.Scrollbar(frame, command=lb.yview)
        sb.pack(side="left", fill="y")
        lb.configure(yscrollcommand=sb.set)

        # Tag so callbacks can find it
        lb._id_attr = id_attr
        self._refresh_listbox(lb)

        btn_frame = tk.Frame(frame)
        btn_frame.pack(side="left", padx=4)
        tk.Button(btn_frame, text=add_label, width=12,
                  command=lambda l=lb: add_cmd(l)).pack(pady=2)
        tk.Button(btn_frame, text="Remove", width=12,
                  command=lambda l=lb: remove_cmd(l)).pack(pady=2)

        # Store reference for refresh
        setattr(self, f"_lb_{id_attr}", lb)

    def _refresh_listbox(self, lb):
        lb.delete(0, "end")
        for pid in getattr(self.person, lb._id_attr):
            p = self.tree.persons.get(pid)
            if p:
                lb.insert("end", p.name)
            else:
                lb.insert("end", f"(unknown {pid[:6]})")

    def _pick_person(self, exclude_ids: list) -> Optional[Person]:
        candidates = [p for p in self.tree.persons.values()
                      if p.id != self.person.id and p.id not in exclude_ids]
        if not candidates:
            messagebox.showinfo("No candidates", "No other people available.", parent=self)
            return None
        names = [p.name for p in candidates]
        chosen = simpledialog.askstring(
            "Select Person",
            "Type (part of) a name:\n" + "\n".join(f"  {n}" for n in names[:20]),
            parent=self,
        )
        if not chosen:
            return None
        matches = [p for p in candidates if chosen.lower() in p.name.lower()]
        if not matches:
            messagebox.showerror("Not found", f"No match for '{chosen}'.", parent=self)
            return None
        if len(matches) == 1:
            return matches[0]
        # Multiple matches — return first
        return matches[0]

    def _add_parent(self, lb):
        p = self._pick_person(self.person.parent_ids)
        if p:
            self.tree.link_parent_child(p.id, self.person.id)
            self._refresh_listbox(lb)

    def _remove_parent(self, lb):
        sel = lb.curselection()
        if not sel:
            return
        idx = sel[0]
        pid = self.person.parent_ids[idx]
        self.tree.unlink_parent_child(pid, self.person.id)
        self._refresh_listbox(lb)

    def _add_child(self, lb):
        p = self._pick_person(self.person.child_ids)
        if p:
            self.tree.link_parent_child(self.person.id, p.id)
            self._refresh_listbox(lb)

    def _remove_child(self, lb):
        sel = lb.curselection()
        if not sel:
            return
        idx = sel[0]
        cid = self.person.child_ids[idx]
        self.tree.unlink_parent_child(self.person.id, cid)
        self._refresh_listbox(lb)

    def _add_spouse(self, lb):
        p = self._pick_person(self.person.spouse_ids)
        if p:
            self.tree.link_spouse(self.person.id, p.id)
            self._refresh_listbox(lb)

    def _remove_spouse(self, lb):
        sel = lb.curselection()
        if not sel:
            return
        idx = sel[0]
        sid = self.person.spouse_ids[idx]
        self.tree.unlink_spouse(self.person.id, sid)
        self._refresh_listbox(lb)


# ---------------------------------------------------------------------------
# Tree canvas
# ---------------------------------------------------------------------------

NODE_W = 120
NODE_H = 50
H_GAP = 20     # horizontal gap between siblings
V_GAP = 60     # vertical gap between generations


class TreeCanvas(tk.Canvas):
    """Draws a family tree on a scrollable canvas."""

    def __init__(self, parent, tree: FamilyTree, on_select=None, **kwargs):
        super().__init__(parent, bg="white", **kwargs)
        self.family_tree = tree
        self.on_select = on_select
        self._positions: dict[str, tuple[int, int]] = {}  # id -> (x, y)
        self._selected: Optional[str] = None
        self.bind("<Button-1>", self._on_click)
        self.bind("<B1-Motion>", self._on_drag)
        self._drag_start = None
        self._drag_id = None

    def refresh(self, highlight_ids: Optional[set] = None):
        self.delete("all")
        self._positions = {}
        if not self.family_tree.persons:
            self.create_text(200, 100, text="No members yet. Add someone!", font=("Arial", 14), fill="gray")
            return
        self._layout()
        self._draw(highlight_ids or set())

    # ------------------------------------------------------------------
    # Layout: simple top-down per generation
    # ------------------------------------------------------------------

    def _layout(self):
        """Assign (x, y) positions to each person using a simple BFS layout."""
        visited: dict[str, int] = {}   # id -> generation index
        gen_lists: dict[int, list[str]] = {}

        # BFS from each root
        roots = self.family_tree.roots()
        if not roots:
            # No roots — take person with most children
            roots = [max(self.family_tree.persons.values(),
                         key=lambda p: len(p.child_ids))]

        queue: list[tuple[str, int]] = [(r.id, 0) for r in roots]
        while queue:
            pid, gen = queue.pop(0)
            if pid in visited:
                continue
            visited[pid] = gen
            gen_lists.setdefault(gen, []).append(pid)
            person = self.family_tree.persons[pid]
            for cid in person.child_ids:
                if cid not in visited:
                    queue.append((cid, gen + 1))

        # Any unvisited (disconnected) persons placed at end
        next_gen = max(gen_lists.keys(), default=-1) + 1
        for pid in self.family_tree.persons:
            if pid not in visited:
                gen_lists.setdefault(next_gen, []).append(pid)

        # Assign pixel positions
        for gen, ids in gen_lists.items():
            total_w = len(ids) * (NODE_W + H_GAP) - H_GAP
            start_x = max(0, 400 - total_w // 2)
            y = 40 + gen * (NODE_H + V_GAP)
            for i, pid in enumerate(ids):
                x = start_x + i * (NODE_W + H_GAP)
                self._positions[pid] = (x, y)

        # Expand canvas scroll region
        max_x = max((x + NODE_W + 20 for x, _ in self._positions.values()), default=800)
        max_y = max((y + NODE_H + 20 for _, y in self._positions.values()), default=600)
        self.configure(scrollregion=(0, 0, max_x, max_y))

    def _draw(self, highlight_ids: set):
        # Draw edges first
        for pid, person in self.family_tree.persons.items():
            if pid not in self._positions:
                continue
            px, py = self._positions[pid]
            # Parent → child lines
            for cid in person.child_ids:
                if cid in self._positions:
                    cx, cy = self._positions[cid]
                    self.create_line(
                        px + NODE_W // 2, py + NODE_H,
                        cx + NODE_W // 2, cy,
                        fill="#888", arrow="last", width=2,
                    )
            # Spouse lines (dashed, horizontal-ish)
            for sid in person.spouse_ids:
                if sid in self._positions and sid > pid:  # draw once
                    sx, sy = self._positions[sid]
                    self.create_line(
                        px + NODE_W, py + NODE_H // 2,
                        sx, sy + NODE_H // 2,
                        fill="#e07", dash=(4, 2), width=1,
                    )

        # Draw nodes
        for pid, person in self.family_tree.persons.items():
            if pid not in self._positions:
                continue
            x, y = self._positions[pid]
            is_selected = pid == self._selected
            is_highlighted = pid in highlight_ids

            if is_selected:
                fill = "#ffd700"
                outline = "#cc8800"
            elif is_highlighted:
                fill = "#d0f0ff"
                outline = "#0077cc"
            else:
                fill = "#e8f4e8" if person.gender == "Female" else (
                    "#e8e8f4" if person.gender == "Male" else "#f4f4e8")
                outline = "#555"

            self.create_rectangle(x, y, x + NODE_W, y + NODE_H,
                                  fill=fill, outline=outline, width=2,
                                  tags=(f"node_{pid}",))
            # Name (truncated)
            display_name = person.name if len(person.name) <= 16 else person.name[:14] + "…"
            self.create_text(x + NODE_W // 2, y + NODE_H // 2 - 8,
                             text=display_name, font=("Arial", 9, "bold"),
                             tags=(f"node_{pid}",))
            dates = f"{person.birth_date or '?'}"
            if person.death_date:
                dates += f"–{person.death_date}"
            self.create_text(x + NODE_W // 2, y + NODE_H // 2 + 8,
                             text=dates, font=("Arial", 8), fill="#444",
                             tags=(f"node_{pid}",))

    def _on_click(self, event):
        # Find which node was clicked (canvas coords)
        cx = self.canvasx(event.x)
        cy = self.canvasy(event.y)
        for pid, (x, y) in self._positions.items():
            if x <= cx <= x + NODE_W and y <= cy <= y + NODE_H:
                self._selected = pid
                self._drag_start = (cx - x, cy - y)
                self._drag_id = pid
                self.refresh()
                if self.on_select:
                    self.on_select(pid)
                return
        self._selected = None
        self._drag_id = None
        self.refresh()
        if self.on_select:
            self.on_select(None)

    def _on_drag(self, event):
        if self._drag_id and self._drag_start:
            cx = self.canvasx(event.x)
            cy = self.canvasy(event.y)
            dx, dy = self._drag_start
            self._positions[self._drag_id] = (int(cx - dx), int(cy - dy))
            self.refresh()


# ---------------------------------------------------------------------------
# PDF Import dialog
# ---------------------------------------------------------------------------

class PDFImportDialog(tk.Toplevel):
    """Three-phase dialog: configure → progress → preview/confirm."""

    def __init__(self, parent, on_confirm):
        super().__init__(parent)
        self.title("Import Family Tree from PDF or Photo")
        self.geometry("520x420")
        self.resizable(False, False)
        self._on_confirm = on_confirm
        self._result = None
        self._thread = None
        self._build()
        self.grab_set()

    # ------------------------------------------------------------------
    # Build UI
    # ------------------------------------------------------------------

    def _build(self):
        pad = {"padx": 10, "pady": 4}

        # --- PDF path ---
        tk.Label(self, text="PDF file:", anchor="w").grid(row=0, column=0, sticky="w", **pad)
        path_frame = tk.Frame(self)
        path_frame.grid(row=0, column=1, sticky="ew", **pad)
        self._path_var = tk.StringVar()
        tk.Entry(path_frame, textvariable=self._path_var, width=36).pack(side="left")
        tk.Button(path_frame, text="Browse…", command=self._browse).pack(side="left", padx=4)

        # --- API key ---
        tk.Label(self, text="API key:", anchor="w").grid(row=1, column=0, sticky="w", **pad)
        self._key_var = tk.StringVar(value=os.environ.get("ANTHROPIC_API_KEY", ""))
        key_entry = tk.Entry(self, textvariable=self._key_var, width=44, show="•")
        key_entry.grid(row=1, column=1, sticky="ew", **pad)

        tk.Label(
            self,
            text="Leave blank to use ANTHROPIC_API_KEY environment variable.",
            fg="gray", font=("Arial", 8),
        ).grid(row=2, column=1, sticky="w", padx=10)

        # --- Log / progress area ---
        tk.Label(self, text="Progress:", anchor="w").grid(row=3, column=0, sticky="nw", padx=10, pady=(12, 0))
        log_frame = tk.Frame(self)
        log_frame.grid(row=3, column=1, sticky="nsew", padx=10, pady=(12, 4))
        self._log = tk.Text(log_frame, height=8, width=50, state="disabled",
                            bg="#f8f8f8", relief="sunken")
        sb = ttk.Scrollbar(log_frame, command=self._log.yview)
        self._log.configure(yscrollcommand=sb.set)
        self._log.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        # --- Buttons ---
        btn_frame = tk.Frame(self)
        btn_frame.grid(row=4, column=0, columnspan=2, pady=10)
        self._start_btn = tk.Button(btn_frame, text="Start Import", width=14, command=self._start)
        self._start_btn.pack(side="left", padx=6)
        self._confirm_btn = tk.Button(btn_frame, text="Add to Tree", width=14,
                                      command=self._confirm, state="disabled")
        self._confirm_btn.pack(side="left", padx=6)
        tk.Button(btn_frame, text="Cancel", width=10, command=self.destroy).pack(side="left", padx=6)

        self.columnconfigure(1, weight=1)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _browse(self):
        path = filedialog.askopenfilename(
            title="Select family tree PDF or photo",
            filetypes=[
                ("Supported files", "*.pdf *.jpg *.jpeg *.png *.webp *.gif"),
                ("PDF files", "*.pdf"),
                ("Images", "*.jpg *.jpeg *.png *.webp *.gif"),
                ("All files", "*.*"),
            ],
        )
        if path:
            self._path_var.set(path)

    def _log_msg(self, msg: str):
        """Append a line to the log (safe to call from any thread)."""
        def _append():
            self._log.configure(state="normal")
            self._log.insert("end", msg + "\n")
            self._log.see("end")
            self._log.configure(state="disabled")
        self.after(0, _append)

    # ------------------------------------------------------------------
    # Import workflow
    # ------------------------------------------------------------------

    def _start(self):
        if not _PDF_IMPORT_AVAILABLE:
            messagebox.showerror(
                "Missing dependency",
                "The 'anthropic' package is required for PDF import.\n\n"
                "Install it with:\n  pip install anthropic>=0.49.0",
                parent=self,
            )
            return

        pdf_path = self._path_var.get().strip()
        if not pdf_path:
            messagebox.showerror("Error", "Please select a PDF file.", parent=self)
            return

        api_key = self._key_var.get().strip() or None

        self._start_btn.configure(state="disabled")
        self._confirm_btn.configure(state="disabled")
        self._log_msg("Starting import…")

        self._thread = threading.Thread(
            target=self._run_import,
            args=(pdf_path, api_key),
            daemon=True,
        )
        self._thread.start()

    def _run_import(self, pdf_path: str, api_key: str | None):
        """Runs in a background thread."""
        try:
            importer = PDFImporter(api_key=api_key)
            result = importer.extract(pdf_path, progress_cb=self._log_msg)
            self.after(0, self._import_done, result)
        except Exception as exc:
            self.after(0, self._import_error, str(exc))

    def _import_done(self, result):
        self._result = result
        n_members = len(result.members)
        n_pc = len(result.parent_child)
        n_sp = len(result.spouses)
        self._log_msg(
            f"\n✓ Found {n_members} member(s), "
            f"{n_pc} parent-child link(s), "
            f"{n_sp} spouse pair(s)."
        )
        if result.members:
            self._log_msg("\nMembers detected:")
            for m in result.members:
                line = f"  • {m.name}"
                if m.birth_date:
                    line += f" (b. {m.birth_date}"
                    if m.death_date:
                        line += f" – d. {m.death_date}"
                    line += ")"
                self._log_msg(line)
            self._confirm_btn.configure(state="normal")
        else:
            self._log_msg("No members were found. Try a clearer PDF.")
        self._start_btn.configure(state="normal")

    def _import_error(self, msg: str):
        self._log_msg(f"\n✗ Error: {msg}")
        self._start_btn.configure(state="normal")

    def _confirm(self):
        if self._result:
            self._on_confirm(self._result)
            self.destroy()


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------

class FamilyTreeApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Family Tree")
        self.geometry("1100x700")
        self.minsize(800, 500)
        self.family_tree = FamilyTree()
        self._current_file: Optional[str] = None
        self._selected_id: Optional[str] = None
        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        # Menu bar
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="New", command=self._new)
        file_menu.add_command(label="Open…", command=self._open)
        file_menu.add_command(label="Save", command=self._save)
        file_menu.add_command(label="Save As…", command=self._save_as)
        file_menu.add_separator()
        file_menu.add_command(label="Export JSON…", command=self._export)
        file_menu.add_command(label="Import JSON…", command=self._import)
        file_menu.add_command(label="Import from PDF / Photo (AI)…", command=self._import_pdf)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.quit)
        menubar.add_cascade(label="File", menu=file_menu)
        self.configure(menu=menubar)

        # Toolbar
        toolbar = tk.Frame(self, bd=1, relief="raised")
        toolbar.pack(side="top", fill="x")
        tk.Button(toolbar, text="+ Add Person", command=self._add_person).pack(side="left", padx=2, pady=2)
        tk.Button(toolbar, text="✎ Edit", command=self._edit_person).pack(side="left", padx=2)
        tk.Button(toolbar, text="⚭ Relationships", command=self._edit_relationships).pack(side="left", padx=2)
        tk.Button(toolbar, text="✗ Delete", command=self._delete_person).pack(side="left", padx=2)
        tk.Button(toolbar, text="⟳ Refresh Tree", command=self._refresh_tree).pack(side="left", padx=2)

        # Search bar
        search_frame = tk.Frame(toolbar)
        search_frame.pack(side="right", padx=8)
        tk.Label(search_frame, text="Search:").pack(side="left")
        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", self._on_search)
        tk.Entry(search_frame, textvariable=self._search_var, width=20).pack(side="left", padx=4)
        tk.Button(search_frame, text="Clear", command=lambda: self._search_var.set("")).pack(side="left")

        # Main layout: left sidebar + canvas
        main = tk.PanedWindow(self, orient="horizontal", sashrelief="raised")
        main.pack(fill="both", expand=True)

        # Left panel: member list
        left = tk.Frame(main, width=200)
        main.add(left, minsize=160)
        tk.Label(left, text="Members", font=("Arial", 10, "bold")).pack()
        self._listbox = tk.Listbox(left, selectmode="browse")
        self._listbox.pack(fill="both", expand=True, padx=4, pady=4)
        self._listbox.bind("<<ListboxSelect>>", self._on_list_select)
        sb = ttk.Scrollbar(left, orient="vertical", command=self._listbox.yview)
        sb.place(relx=1, rely=0, relheight=1, anchor="ne")
        self._listbox.configure(yscrollcommand=sb.set)

        # Right panel: canvas with scrollbars
        right = tk.Frame(main)
        main.add(right, minsize=500)
        h_scroll = ttk.Scrollbar(right, orient="horizontal")
        v_scroll = ttk.Scrollbar(right, orient="vertical")
        h_scroll.pack(side="bottom", fill="x")
        v_scroll.pack(side="right", fill="y")
        self._canvas = TreeCanvas(
            right, self.family_tree,
            on_select=self._on_canvas_select,
            xscrollcommand=h_scroll.set,
            yscrollcommand=v_scroll.set,
        )
        self._canvas.pack(fill="both", expand=True)
        h_scroll.configure(command=self._canvas.xview)
        v_scroll.configure(command=self._canvas.yview)

        # Status bar
        self._status = tk.StringVar(value="Ready")
        tk.Label(self, textvariable=self._status, bd=1, relief="sunken",
                 anchor="w").pack(side="bottom", fill="x")

        self._refresh_list()
        self._canvas.refresh()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _refresh_list(self, highlight_ids: Optional[set] = None):
        self._listbox.delete(0, "end")
        persons = sorted(self.family_tree.persons.values(), key=lambda p: p.name.lower())
        self._list_ids = [p.id for p in persons]
        for p in persons:
            label = p.name
            if highlight_ids and p.id in highlight_ids:
                label = f"» {label}"
            self._listbox.insert("end", label)
        self._status.set(f"{len(self.family_tree.persons)} member(s)" +
                         (f"  |  {self._current_file}" if self._current_file else ""))

    def _refresh_tree(self):
        query = self._search_var.get().strip()
        if query:
            matched = {p.id for p in self.family_tree.search(query)}
        else:
            matched = set()
        self._refresh_list(highlight_ids=matched)
        self._canvas.refresh(highlight_ids=matched)

    def _on_search(self, *_):
        self._refresh_tree()

    def _on_list_select(self, event):
        sel = self._listbox.curselection()
        if sel:
            pid = self._list_ids[sel[0]]
            self._selected_id = pid
            self._canvas._selected = pid
            self._canvas.refresh()

    def _on_canvas_select(self, pid: Optional[str]):
        self._selected_id = pid
        if pid and pid in self._list_ids:
            idx = self._list_ids.index(pid)
            self._listbox.selection_clear(0, "end")
            self._listbox.selection_set(idx)
            self._listbox.see(idx)

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------

    def _new(self):
        if messagebox.askyesno("New", "Create a new family tree? Unsaved changes will be lost."):
            self.family_tree = FamilyTree()
            self._canvas.family_tree = self.family_tree
            self._current_file = None
            self._selected_id = None
            self._refresh_tree()

    def _open(self):
        path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json"), ("All files", "*.*")])
        if path:
            try:
                self.family_tree = FamilyTree.load(path)
                self._canvas.family_tree = self.family_tree
                self._current_file = path
                self._selected_id = None
                self._refresh_tree()
            except Exception as e:
                messagebox.showerror("Error", f"Failed to open file:\n{e}")

    def _save(self):
        if self._current_file:
            self._do_save(self._current_file)
        else:
            self._save_as()

    def _save_as(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if path:
            self._current_file = path
            self._do_save(path)

    def _do_save(self, path: str):
        try:
            self.family_tree.save(path)
            self._status.set(f"Saved to {path}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save:\n{e}")

    def _export(self):
        self._save_as()

    def _import(self):
        self._open()

    def _import_pdf(self):
        def on_confirm(result):
            """Merge extracted members and relationships into the live tree."""
            # Map extracted names → new Person ids
            name_to_id: dict[str, str] = {}
            added = 0
            for m in result.members:
                if not m.name:
                    continue
                p = self.family_tree.add_person(
                    name=m.name,
                    birth_date=m.birth_date,
                    death_date=m.death_date,
                    gender=m.gender,
                    notes=m.notes,
                )
                name_to_id[m.name] = p.id
                added += 1

            linked_pc = 0
            for parent_name, child_name in result.parent_child:
                pid = name_to_id.get(parent_name)
                cid = name_to_id.get(child_name)
                if pid and cid:
                    self.family_tree.link_parent_child(pid, cid)
                    linked_pc += 1

            linked_sp = 0
            for p1_name, p2_name in result.spouses:
                id1 = name_to_id.get(p1_name)
                id2 = name_to_id.get(p2_name)
                if id1 and id2:
                    self.family_tree.link_spouse(id1, id2)
                    linked_sp += 1

            self._refresh_tree()
            messagebox.showinfo(
                "Import complete",
                f"Added {added} member(s), "
                f"{linked_pc} parent-child link(s), "
                f"{linked_sp} spouse pair(s).",
            )

        PDFImportDialog(self, on_confirm=on_confirm)

    # ------------------------------------------------------------------
    # Member operations
    # ------------------------------------------------------------------

    def _add_person(self):
        dlg = PersonDialog(self, title="Add Person")
        if dlg.result:
            p = self.family_tree.add_person(**dlg.result)
            self._selected_id = p.id
            self._canvas._selected = p.id
            self._refresh_tree()

    def _edit_person(self):
        pid = self._selected_id
        if not pid:
            messagebox.showinfo("Edit", "Select a person first.")
            return
        person = self.family_tree.persons.get(pid)
        if not person:
            return
        dlg = PersonDialog(self, title="Edit Person", person=person)
        if dlg.result:
            for k, v in dlg.result.items():
                setattr(person, k, v)
            self._refresh_tree()

    def _edit_relationships(self):
        pid = self._selected_id
        if not pid:
            messagebox.showinfo("Relationships", "Select a person first.")
            return
        person = self.family_tree.persons.get(pid)
        if person:
            RelationshipDialog(self, self.family_tree, person)
            self._refresh_tree()

    def _delete_person(self):
        pid = self._selected_id
        if not pid:
            messagebox.showinfo("Delete", "Select a person first.")
            return
        person = self.family_tree.persons.get(pid)
        if person and messagebox.askyesno("Delete", f"Delete '{person.name}'?"):
            self.family_tree.remove_person(pid)
            self._selected_id = None
            self._canvas._selected = None
            self._refresh_tree()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = FamilyTreeApp()
    app.mainloop()
