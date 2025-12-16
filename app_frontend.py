from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import customtkinter as ctk
from tkinter import filedialog, messagebox

import backend  # backend.py must be next to this file

# TOML reader: Python 3.11+ has tomllib; older needs "tomli"
try:
    import tomllib  # type: ignore
except Exception:  # pragma: no cover
    tomllib = None  # type: ignore
    import tomli  # type: ignore


REQUIRED_TEXT_KEYS = {
    'app_title','tab_participant','tab_helper',
    'setup_title','setup_body','password_title','password_body',
    'placeholder_name','placeholder_master_pw','placeholder_confirm_pw','placeholder_password',
    'btn_create','btn_cancel','btn_ok',
    'participant_identity_title','label_name','label_storage',
    'participant_exclusions_title','placeholder_exclude_one','btn_export_profile',
    'participant_assignment_title','btn_load_decrypt','assignment_hint',
    'helper_title','btn_import_profiles','btn_delete_selected','btn_edit_exclusions',
    'label_pairing_mode','btn_generate_export','helper_profiles_title','helper_empty',
    'dash',
}

REQUIRED_COLOR_KEYS = {
    'app_bg','frame_bg','text_main','muted_text',
    'primary_btn','primary_hover',
    'secondary_btn','secondary_hover',
    'cancel_btn','cancel_hover',
    'danger_btn','danger_hover',
    'selected_border',
    'entry_bg','entry_border',
}

REQUIRED_THEME_KEYS = {'appearance_mode','color_theme'}
REQUIRED_LAYOUT_KEYS = {'window_geometry','window_minsize','corner_radius'}


def discover_theme_files(theme_dir: Path) -> List[Path]:
    if not theme_dir.exists():
        return []
    themes = sorted(theme_dir.glob("*.toml"))
    themes.sort(key=lambda p: (0 if p.name.lower().startswith("theme_") else 1, p.name.lower()))
    return themes


def _toml_load_bytes(b: bytes) -> dict:
    if tomllib is not None:
        return tomllib.loads(b.decode("utf-8"))
    return tomli.loads(b.decode("utf-8"))


def load_theme_toml(path: Path) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str], Dict[str, Any]]:
    data = _toml_load_bytes(path.read_bytes())
    UI_THEME = {k: str(v) for k, v in (data.get("theme") or {}).items()}
    UI_LAYOUT = dict((data.get("layout") or {}))
    UI_TEXT = {k: str(v).replace("\\n", "\n") for k, v in (data.get("text") or {}).items()}
    UI_COLORS = {k: str(v) for k, v in (data.get("colors") or {}).items()}
    return UI_THEME, UI_TEXT, UI_COLORS, UI_LAYOUT


def validate_theme(UI_THEME: dict, UI_TEXT: dict, UI_COLORS: dict, UI_LAYOUT: dict) -> List[str]:
    errors: List[str] = []
    missing_theme = sorted(REQUIRED_THEME_KEYS - set(UI_THEME.keys()))
    missing_text = sorted(REQUIRED_TEXT_KEYS - set(UI_TEXT.keys()))
    missing_colors = sorted(REQUIRED_COLOR_KEYS - set(UI_COLORS.keys()))
    missing_layout = sorted(REQUIRED_LAYOUT_KEYS - set(UI_LAYOUT.keys()))

    if missing_theme:
        errors.append("Missing [theme]: " + ", ".join(missing_theme))
    if missing_layout:
        errors.append("Missing [layout]: " + ", ".join(missing_layout))
    if missing_text:
        errors.append("Missing [text]: " + ", ".join(missing_text))
    if missing_colors:
        errors.append("Missing [colors]: " + ", ".join(missing_colors))

    ms = UI_LAYOUT.get("window_minsize")
    if ms is not None:
        if not (isinstance(ms, (list, tuple)) and len(ms) >= 2 and all(str(x).isdigit() for x in ms[:2])):
            errors.append("[layout].window_minsize must be an array like [980, 640]")

    cr = UI_LAYOUT.get("corner_radius")
    if cr is not None and not str(cr).isdigit():
        errors.append("[layout].corner_radius must be an integer")

    return errors


@dataclass
class ThemedWidget:
    widget: Any
    role: str
    text_key: Optional[str] = None
    placeholder_key: Optional[str] = None


class ThemeManager:
    def __init__(self, app: ctk.CTk, theme_dir: Path):
        self.app = app
        self.theme_dir = theme_dir
        self.current_theme_path: Optional[Path] = None

        self.UI_THEME: Dict[str, str] = {}
        self.UI_TEXT: Dict[str, str] = {}
        self.UI_COLORS: Dict[str, str] = {}
        self.UI_LAYOUT: Dict[str, Any] = {}

        self.registry: List[ThemedWidget] = []
        self.settings_path = backend.get_app_config_dir() / "ui_settings.json"

    def register(self, tw: ThemedWidget):
        self.registry.append(tw)

    def clear_registry(self):
        self.registry.clear()

    def list_themes(self) -> List[Path]:
        return discover_theme_files(self.theme_dir)

    def load_saved_theme(self) -> Optional[Path]:
        try:
            if self.settings_path.exists():
                d = json.loads(self.settings_path.read_text(encoding="utf-8"))
                p = d.get("theme_path")
                if p:
                    path = Path(p)
                    if not path.is_absolute():
                        path = (self.theme_dir / path).resolve()
                    if path.exists():
                        return path
        except Exception:
            pass
        return None

    def save_theme_choice(self, path: Path) -> None:
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            rel = path.relative_to(self.theme_dir)
            to_store = str(rel)
        except Exception:
            to_store = str(path)
        self.settings_path.write_text(json.dumps({"theme_path": to_store}, indent=2), encoding="utf-8")

    def load_theme(self, path: Path, *, show_errors: bool = True) -> bool:
        try:
            UI_THEME, UI_TEXT, UI_COLORS, UI_LAYOUT = load_theme_toml(path)
        except Exception as e:
            if show_errors:
                getattr(self.app, 'notify', lambda *a, **k: None)(f"Theme load failed: {e}", 'error')
            return False

        errs = validate_theme(UI_THEME, UI_TEXT, UI_COLORS, UI_LAYOUT)
        if errs and show_errors:
            getattr(self.app, 'notify', lambda *a, **k: None)("Theme file has issues:\n" + "\n".join(errs), 'warning')

        self.UI_THEME, self.UI_TEXT, self.UI_COLORS, self.UI_LAYOUT = UI_THEME, UI_TEXT, UI_COLORS, UI_LAYOUT
        self.current_theme_path = path
        return True

    def apply_global(self):
        ctk.set_appearance_mode(self.UI_THEME.get("appearance_mode", "dark"))
        ctk.set_default_color_theme(self.UI_THEME.get("color_theme", "green"))

        self.app.title(self.UI_TEXT.get("app_title", "Mysterious Santa"))
        geom = self.UI_LAYOUT.get("window_geometry", "1120x760")
        self.app.geometry(str(geom))

        ms = self.UI_LAYOUT.get("window_minsize", (980, 640))
        if isinstance(ms, (list, tuple)) and len(ms) >= 2:
            self.app.minsize(int(ms[0]), int(ms[1]))

        try:
            self.app.configure(fg_color=self.UI_COLORS.get("app_bg"))
        except Exception:
            pass

    def apply_to_widget(self, tw: ThemedWidget):
        w = tw.widget
        c = self.UI_COLORS
        t = self.UI_TEXT

        if tw.text_key:
            try:
                w.configure(text=t.get(tw.text_key, t.get("dash", "—")))
            except Exception:
                pass

        if tw.placeholder_key:
            try:
                w.configure(placeholder_text=t.get(tw.placeholder_key, ""))
            except Exception:
                pass

        try:
            if tw.role == "frame":
                w.configure(fg_color=c.get("frame_bg"))
            elif tw.role == "title":
                w.configure(text_color=c.get("text_main"))
            elif tw.role == "muted":
                w.configure(text_color=c.get("muted_text"))
            elif tw.role == "primary_btn":
                w.configure(fg_color=c.get("primary_btn"), hover_color=c.get("primary_hover"))
            elif tw.role == "secondary_btn":
                w.configure(fg_color=c.get("secondary_btn"), hover_color=c.get("secondary_hover"))
            elif tw.role == "cancel_btn":
                w.configure(fg_color=c.get("cancel_btn"), hover_color=c.get("cancel_hover"))
            elif tw.role == "danger_btn":
                w.configure(fg_color=c.get("danger_btn"), hover_color=c.get("danger_hover"))
            elif tw.role == "entry":
                w.configure(fg_color=c.get("entry_bg"), border_color=c.get("entry_border"))
        except Exception:
            pass

    def apply_all(self):
        self.apply_global()
        for tw in self.registry:
            self.apply_to_widget(tw)


class SetupDialog(ctk.CTkToplevel):
    def __init__(self, master, theme: ThemeManager):
        super().__init__(master)
        self.theme = theme
        self.title(self.theme.UI_TEXT.get('setup_title', 'First-time setup'))
        self.geometry("560x380")
        self.resizable(False, False)

        self.result_name: Optional[str] = None
        self.result_pw: Optional[str] = None

        self.grid_columnconfigure(0, weight=1)

        lbl_title = ctk.CTkLabel(self, text=self.theme.UI_TEXT.get('setup_title', 'First-time setup'),
                                 font=ctk.CTkFont(size=20, weight="bold"))
        lbl_title.grid(row=0, column=0, sticky="w", padx=18, pady=(18, 8))
        self.theme.register(ThemedWidget(lbl_title, "title"))

        lbl_body = ctk.CTkLabel(self, text=self.theme.UI_TEXT.get('setup_body', ''),
                                text_color=self.theme.UI_COLORS.get('muted_text'),
                                justify="left", wraplength=520)
        lbl_body.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 12))
        self.theme.register(ThemedWidget(lbl_body, "muted"))

        self.err_label = ctk.CTkLabel(self, text="", text_color=self.theme.UI_COLORS.get("danger_btn", "#B91C1C"),
                                      justify="left", wraplength=520)
        self.err_label.grid(row=5, column=0, sticky="w", padx=18, pady=(0, 0))

        self.name_entry = ctk.CTkEntry(self, placeholder_text=self.theme.UI_TEXT.get('placeholder_name', 'Name'))
        self.name_entry.grid(row=2, column=0, sticky="ew", padx=18, pady=8)
        self.theme.register(ThemedWidget(self.name_entry, "entry", placeholder_key="placeholder_name"))

        self.pw1 = ctk.CTkEntry(self, placeholder_text=self.theme.UI_TEXT.get('placeholder_master_pw', 'Master password'), show="•")
        self.pw1.grid(row=3, column=0, sticky="ew", padx=18, pady=8)
        self.theme.register(ThemedWidget(self.pw1, "entry", placeholder_key="placeholder_master_pw"))

        self.pw2 = ctk.CTkEntry(self, placeholder_text=self.theme.UI_TEXT.get('placeholder_confirm_pw', 'Confirm master password'), show="•")
        self.pw2.grid(row=4, column=0, sticky="ew", padx=18, pady=8)
        self.theme.register(ThemedWidget(self.pw2, "entry", placeholder_key="placeholder_confirm_pw"))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=6, column=0, sticky="ew", padx=18, pady=(16, 18))
        btns.grid_columnconfigure((0, 1), weight=1)

        btn_cancel = ctk.CTkButton(btns, text=self.theme.UI_TEXT.get('btn_cancel', 'Cancel'),
                                   command=self._cancel)
        btn_cancel.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.theme.register(ThemedWidget(btn_cancel, "cancel_btn", text_key="btn_cancel"))

        btn_create = ctk.CTkButton(btns, text=self.theme.UI_TEXT.get('btn_create', 'Create'),
                                   command=self._ok)
        btn_create.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        self.theme.register(ThemedWidget(btn_create, "primary_btn", text_key="btn_create"))

        self.grab_set()
        self.focus()
        self.name_entry.focus_set()
        self.theme.apply_all()

    def _cancel(self):
        self.result_name = None
        self.result_pw = None
        self.destroy()

    def _ok(self):
        n = self.name_entry.get().strip()
        p1 = self.pw1.get().strip()
        p2 = self.pw2.get().strip()
        if not n:
            self.err_label.configure(text="Name cannot be empty.")
            return
        if not p1:
            self.err_label.configure(text="Password cannot be empty.")
            return
        if p1 != p2:
            self.err_label.configure(text="Passwords do not match.")
            return
        self.result_name = n
        self.result_pw = p1
        self.destroy()


class PasswordDialog(ctk.CTkToplevel):
    def __init__(self, master, theme: ThemeManager, title_key="password_title", body_key="password_body"):
        super().__init__(master)
        self.theme = theme
        self.result_pw: Optional[str] = None

        self.title(self.theme.UI_TEXT.get(title_key, "Master Password"))
        self.geometry("520x240")
        self.resizable(False, False)
        self.grid_columnconfigure(0, weight=1)

        lbl_title = ctk.CTkLabel(self, text=self.theme.UI_TEXT.get(title_key, "Master Password"),
                                 font=ctk.CTkFont(size=18, weight="bold"))
        lbl_title.grid(row=0, column=0, sticky="w", padx=18, pady=(18, 8))
        self.theme.register(ThemedWidget(lbl_title, "title"))

        lbl_body = ctk.CTkLabel(self, text=self.theme.UI_TEXT.get(body_key, "Enter master password"),
                                text_color=self.theme.UI_COLORS.get('muted_text'),
                                justify="left", wraplength=480)
        lbl_body.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 12))
        self.theme.register(ThemedWidget(lbl_body, "muted"))

        self.pw = ctk.CTkEntry(self, placeholder_text=self.theme.UI_TEXT.get('placeholder_password', 'Password'), show="•")
        self.pw.grid(row=2, column=0, sticky="ew", padx=18, pady=8)
        self.theme.register(ThemedWidget(self.pw, "entry", placeholder_key="placeholder_password"))

        self.err_label = ctk.CTkLabel(self, text="", text_color=self.theme.UI_COLORS.get("danger_btn", "#B91C1C"),
                                      justify="left", wraplength=480)
        self.err_label.grid(row=3, column=0, sticky="w", padx=18, pady=(0, 0))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=4, column=0, sticky="ew", padx=18, pady=(12, 18))
        btns.grid_columnconfigure((0, 1), weight=1)

        btn_cancel = ctk.CTkButton(btns, text=self.theme.UI_TEXT.get('btn_cancel', 'Cancel'),
                                   command=self._cancel)
        btn_cancel.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.theme.register(ThemedWidget(btn_cancel, "cancel_btn", text_key="btn_cancel"))

        btn_ok = ctk.CTkButton(btns, text=self.theme.UI_TEXT.get('btn_ok', 'OK'), command=self._ok)
        btn_ok.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        self.theme.register(ThemedWidget(btn_ok, "primary_btn", text_key="btn_ok"))

        self.grab_set()
        self.focus()
        self.pw.focus_set()
        self.theme.apply_all()

    def _cancel(self):
        self.result_pw = None
        self.destroy()

    def _ok(self):
        p = self.pw.get().strip()
        if not p:
            self.err_label.configure(text="Password cannot be empty.")
            return
        self.result_pw = p
        self.destroy()


class SecretSantaGUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.theme_dir = Path(__file__).resolve().parent / "themes"
        self.theme_dir.mkdir(parents=True, exist_ok=True)
        self.theme = ThemeManager(self, self.theme_dir)

        theme_path = self.theme.load_saved_theme()
        if theme_path is None:
            fallback = self.theme_dir / "theme_christmas.toml"
            themes = self.theme.list_themes()
            theme_path = fallback if fallback.exists() else (themes[0] if themes else None)

        if theme_path and self.theme.load_theme(theme_path, show_errors=True):
            self.theme.save_theme_choice(theme_path)
        else:
            self.notify("No valid theme TOML found. Using built-in defaults.", 'warning')
            self.theme.UI_THEME = {"appearance_mode": "dark", "color_theme": "green"}
            self.theme.UI_LAYOUT = {"window_geometry": "1120x760", "window_minsize": (980, 640), "corner_radius": 18}
            self.theme.UI_COLORS = {
                "app_bg": "#111111", "frame_bg": "#1a1a1a", "text_main": "#ffffff", "muted_text": "#b8b8b8",
                "primary_btn": "#22c55e","primary_hover":"#16a34a",
                "secondary_btn":"#3b82f6","secondary_hover":"#2563eb",
                "cancel_btn":"#444444","cancel_hover":"#555555",
                "danger_btn":"#7f1d1d","danger_hover":"#991b1b",
                "selected_border":"#22c55e",
                "entry_bg":"#111111","entry_border":"#333333",
            }
            self.theme.UI_TEXT = {k: k for k in REQUIRED_TEXT_KEYS}

        self.theme.apply_global()

        self.helper_profiles: List[backend.Profile] = []
        self.selected_index: Optional[int] = None

        if not backend.is_initialized():
            if not self._run_first_time_setup():
                self.destroy()
                return

        self._build_shell()
        self._build_tabs()
        self._refresh_identity()
        self.theme.apply_all()

    def clear_notice(self):
        if hasattr(self, "notice_label"):
            try:
                self.notice_label.configure(text="")
            except Exception:
                pass

    def notify(self, msg: str, level: str = "info"):
        """Show a message in the UI (no popups).
        level: 'info' | 'success' | 'warning' | 'error'
        """
        if not hasattr(self, "notice_label"):
            return
        try:
            self.notice_label.configure(text=str(msg))
        except Exception:
            return

        c = getattr(self.theme, "UI_COLORS", {}) or {}
        if level == "error":
            color = c.get("danger_btn", c.get("text_main", "#ffffff"))
        elif level == "warning":
            color = c.get("selected_border", c.get("text_main", "#ffffff"))
        elif level == "success":
            color = c.get("primary_btn", c.get("text_main", "#ffffff"))
        else:
            color = c.get("muted_text", c.get("text_main", "#ffffff"))

        try:
            self.notice_label.configure(text_color=color)
        except Exception:
            pass

    def _run_first_time_setup(self) -> bool:
        dlg = SetupDialog(self, self.theme)
        self.wait_window(dlg)
        if not dlg.result_name or not dlg.result_pw:
            return False
        try:
            backend.initialize_once(dlg.result_name, dlg.result_pw)
            self.notify("Setup complete. Your keys were generated and saved automatically.", "success")
            return True
        except Exception as e:
            self.notify(f"Setup failed: {e}", 'error')
            return False

    def _ask_master_password(self) -> Optional[str]:
        dlg = PasswordDialog(self, self.theme)
        self.wait_window(dlg)
        if not dlg.result_pw:
            return None
        if not backend.authenticate(dlg.result_pw):
            self.notify("Master password is incorrect.", 'error')
            return None
        return dlg.result_pw

    def _build_shell(self):
        self.topbar = ctk.CTkFrame(self, corner_radius=int(self.theme.UI_LAYOUT.get("corner_radius", 18)),
                                   fg_color=self.theme.UI_COLORS.get("frame_bg"))
        self.topbar.pack(fill="x", padx=18, pady=(18, 10))

        # Global notice area (below topbar) — replaces popup message boxes
        self.notice_frame = ctk.CTkFrame(self, corner_radius=12, fg_color=self.theme.UI_COLORS.get("frame_bg"))
        self.notice_frame.pack(fill="x", padx=18, pady=(0, 10))
        self.theme.register(ThemedWidget(self.notice_frame, "frame"))

        self.notice_label = ctk.CTkLabel(
            self.notice_frame,
            text="",
            justify="left",
            wraplength=980,
            text_color=self.theme.UI_COLORS.get("muted_text"),
        )
        self.notice_label.pack(fill="x", padx=14, pady=(10, 10))
        self.theme.register(ThemedWidget(self.notice_label, "muted"))
        self.theme.register(ThemedWidget(self.topbar, "frame"))

        self.topbar.grid_columnconfigure(1, weight=1)

        self.lbl_app = ctk.CTkLabel(self.topbar, text=self.theme.UI_TEXT.get("app_title", "Mysterious Santa"),
                                    font=ctk.CTkFont(size=16, weight="bold"))
        self.lbl_app.grid(row=0, column=0, sticky="w", padx=14, pady=10)
        self.theme.register(ThemedWidget(self.lbl_app, "title", text_key="app_title"))

        themes = self.theme.list_themes()
        theme_names = [p.name for p in themes] if themes else ["(no themes found)"]
        current_name = self.theme.current_theme_path.name if self.theme.current_theme_path else theme_names[0]
        self.theme_choice = ctk.StringVar(value=current_name)

        self.theme_menu = ctk.CTkOptionMenu(self.topbar, values=theme_names, variable=self.theme_choice,
                                            command=self._on_theme_change)
        self.theme_menu.grid(row=0, column=2, sticky="e", padx=(6, 8), pady=8)

        self.btn_reload = ctk.CTkButton(self.topbar, text="↻", width=42, command=self.reload_theme)
        self.btn_reload.grid(row=0, column=3, sticky="e", padx=(0, 14), pady=8)
        self.theme.register(ThemedWidget(self.btn_reload, "secondary_btn"))

    def _build_tabs(self):
        self.tabs = ctk.CTkTabview(self, corner_radius=int(self.theme.UI_LAYOUT.get("corner_radius", 18)))
        self.tabs.pack(fill="both", expand=True, padx=18, pady=(0, 18))

        self.tab_part = self.tabs.add(self.theme.UI_TEXT.get("tab_participant", "Participant"))
        self.tab_help = self.tabs.add(self.theme.UI_TEXT.get("tab_helper", "Santa Helper"))

        self._build_participant_tab()
        self._build_helper_tab()

    def _on_theme_change(self, selected_name: str):
        path = (self.theme_dir / selected_name).resolve()
        if path.exists() and self.theme.load_theme(path, show_errors=True):
            self.theme.save_theme_choice(path)
            self.reload_theme()

    def reload_theme(self):
        if self.theme.current_theme_path and self.theme.current_theme_path.exists():
            self.theme.load_theme(self.theme.current_theme_path, show_errors=True)
        self.theme.apply_global()

        try:
            self.tabs.destroy()
        except Exception:
            pass

        old_topbar = self.topbar
        old_lbl = self.lbl_app
        old_reload = self.btn_reload
        old_notice_frame = getattr(self, "notice_frame", None)
        old_notice_label = getattr(self, "notice_label", None)

        self.theme.clear_registry()
        self.theme.register(ThemedWidget(old_topbar, "frame"))
        self.theme.register(ThemedWidget(old_lbl, "title", text_key="app_title"))
        self.theme.register(ThemedWidget(old_reload, "secondary_btn"))
        if old_notice_frame is not None:
            self.theme.register(ThemedWidget(old_notice_frame, "frame"))
        if old_notice_label is not None:
            self.theme.register(ThemedWidget(old_notice_label, "muted"))

        self._build_tabs()
        self._refresh_identity()
        self._refresh_helper_list()
        self.theme.apply_all()

    def _build_participant_tab(self):
        t = self.tab_part
        t.grid_columnconfigure(0, weight=2)
        t.grid_columnconfigure(1, weight=3)
        t.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(t, corner_radius=int(self.theme.UI_LAYOUT.get("corner_radius", 18)),
                            fg_color=self.theme.UI_COLORS.get("frame_bg"))
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=0)
        left.grid_columnconfigure(0, weight=1)
        self.theme.register(ThemedWidget(left, "frame"))

        right = ctk.CTkFrame(t, corner_radius=int(self.theme.UI_LAYOUT.get("corner_radius", 18)),
                             fg_color=self.theme.UI_COLORS.get("frame_bg"))
        right.grid(row=0, column=1, sticky="nsew", padx=(12, 0), pady=0)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)
        self.theme.register(ThemedWidget(right, "frame"))

        lbl_id = ctk.CTkLabel(left, text=self.theme.UI_TEXT.get("participant_identity_title", "Your identity"),
                              font=ctk.CTkFont(size=20, weight="bold"))
        lbl_id.grid(row=0, column=0, sticky="w", padx=16, pady=(16, 10))
        self.theme.register(ThemedWidget(lbl_id, "title", text_key="participant_identity_title"))

        row1 = ctk.CTkFrame(left, fg_color="transparent")
        row1.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        row1.grid_columnconfigure(1, weight=1)

        lbl_name = ctk.CTkLabel(row1, text=self.theme.UI_TEXT.get("label_name", "Name:"),
                                text_color=self.theme.UI_COLORS.get("muted_text"))
        lbl_name.grid(row=0, column=0, sticky="w")
        self.theme.register(ThemedWidget(lbl_name, "muted", text_key="label_name"))

        self.part_name_value = ctk.CTkLabel(row1, text=self.theme.UI_TEXT.get("dash", "—"),
                                            font=ctk.CTkFont(weight="bold"))
        self.part_name_value.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.theme.register(ThemedWidget(self.part_name_value, "title"))

        row2 = ctk.CTkFrame(left, fg_color="transparent")
        row2.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 14))
        row2.grid_columnconfigure(1, weight=1)

        lbl_storage = ctk.CTkLabel(row2, text=self.theme.UI_TEXT.get("label_storage", "Storage:"),
                                   text_color=self.theme.UI_COLORS.get("muted_text"))
        lbl_storage.grid(row=0, column=0, sticky="w")
        self.theme.register(ThemedWidget(lbl_storage, "muted", text_key="label_storage"))

        self.part_storage_value = ctk.CTkLabel(row2, text=self.theme.UI_TEXT.get("dash", "—"),
                                               text_color=self.theme.UI_COLORS.get("muted_text"),
                                               wraplength=360, justify="left")
        self.part_storage_value.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.theme.register(ThemedWidget(self.part_storage_value, "muted"))

        lbl_excl = ctk.CTkLabel(left, text=self.theme.UI_TEXT.get("participant_exclusions_title", "Exclusions"),
                                font=ctk.CTkFont(size=16, weight="bold"))
        lbl_excl.grid(row=3, column=0, sticky="w", padx=16, pady=(6, 6))
        self.theme.register(ThemedWidget(lbl_excl, "title", text_key="participant_exclusions_title"))

        self.part_exclusions = ctk.CTkEntry(left, placeholder_text=self.theme.UI_TEXT.get("placeholder_exclude_one", "Exclude a person"))
        self.part_exclusions.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 10))
        self.theme.register(ThemedWidget(self.part_exclusions, "entry", placeholder_key="placeholder_exclude_one"))

        self.btn_export_profile = ctk.CTkButton(left, text=self.theme.UI_TEXT.get("btn_export_profile", "Export profile"),
                                                height=42, command=self._participant_export_profile)
        self.btn_export_profile.grid(row=5, column=0, sticky="ew", padx=16, pady=(6, 10))
        self.theme.register(ThemedWidget(self.btn_export_profile, "primary_btn", text_key="btn_export_profile"))

        lbl_assign = ctk.CTkLabel(right, text=self.theme.UI_TEXT.get("participant_assignment_title", "Assignment"),
                                  font=ctk.CTkFont(size=20, weight="bold"))
        lbl_assign.grid(row=0, column=0, sticky="w", padx=16, pady=(16, 10))
        self.theme.register(ThemedWidget(lbl_assign, "title", text_key="participant_assignment_title"))

        self.btn_load_decrypt = ctk.CTkButton(right, text=self.theme.UI_TEXT.get("btn_load_decrypt", "Load & decrypt"),
                                              height=42, command=self._participant_decrypt_assignment)
        self.btn_load_decrypt.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))
        self.theme.register(ThemedWidget(self.btn_load_decrypt, "secondary_btn", text_key="btn_load_decrypt"))

        self.part_assignment_box = ctk.CTkTextbox(right, corner_radius=14)
        self.part_assignment_box.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 16))
        self.part_assignment_box.insert("1.0", self.theme.UI_TEXT.get("assignment_hint", "Load assignment.\n"))

    def _refresh_identity(self):
        me = backend.get_my_identity()
        self.part_name_value.configure(text=me.name)
        self.part_storage_value.configure(text=str(backend.get_app_config_dir()))

    def _participant_export_profile(self):
        me = backend.get_my_identity()
        default_name = f"{me.name}.ssprofile.json"
        path = filedialog.asksaveasfilename(
            title="Save profile file",
            defaultextension=".ssprofile.json",
            initialfile=default_name,
            filetypes=[("Secret Santa Profile", "*.ssprofile.json"), ("JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            backend.export_profile(self.part_exclusions.get(), Path(path))
            self.notify("Profile exported. Send it to the Santa Helper.", 'success')
        except Exception as e:
            self.notify(f"Export failed: {e}", 'error')

    def _participant_decrypt_assignment(self):
        p = filedialog.askopenfilename(
            title="Open assignment file",
            filetypes=[("Secret Santa Assignment", "*.ssassignment.json"), ("JSON", "*.json"), ("All files", "*.*")],
        )
        if not p:
            return
        pw = self._ask_master_password()
        if not pw:
            return
        try:
            a = backend.import_assignment(Path(p))
            msg = backend.decrypt_assignment_for_me(a, pw)
            self.part_assignment_box.delete("1.0", "end")
            self.part_assignment_box.insert("1.0", msg + "\n")
        except Exception as e:
            self.notify(f"Decrypt failed: {e}", 'error')

    def _build_helper_tab(self):
        t = self.tab_help
        t.grid_columnconfigure(0, weight=2)
        t.grid_columnconfigure(1, weight=3)
        t.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(t, corner_radius=int(self.theme.UI_LAYOUT.get("corner_radius", 18)),
                            fg_color=self.theme.UI_COLORS.get("frame_bg"))
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=0)
        left.grid_columnconfigure(0, weight=1)
        self.theme.register(ThemedWidget(left, "frame"))

        right = ctk.CTkFrame(t, corner_radius=int(self.theme.UI_LAYOUT.get("corner_radius", 18)),
                             fg_color=self.theme.UI_COLORS.get("frame_bg"))
        right.grid(row=0, column=1, sticky="nsew", padx=(12, 0), pady=0)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        self.theme.register(ThemedWidget(right, "frame"))

        lbl = ctk.CTkLabel(left, text=self.theme.UI_TEXT.get("helper_title", "Santa Helper"),
                           font=ctk.CTkFont(size=20, weight="bold"))
        lbl.grid(row=0, column=0, sticky="w", padx=16, pady=(16, 10))
        self.theme.register(ThemedWidget(lbl, "title", text_key="helper_title"))

        self.btn_import = ctk.CTkButton(left, text=self.theme.UI_TEXT.get("btn_import_profiles", "Import profiles"),
                                        height=42, command=self._helper_import_profiles)
        self.btn_import.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))
        self.theme.register(ThemedWidget(self.btn_import, "secondary_btn", text_key="btn_import_profiles"))

        self.btn_add_me = ctk.CTkButton(left, text="➕ Add me to the list", height=42, command=self._helper_add_me)
        self.btn_add_me.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 10))
        self.theme.register(ThemedWidget(self.btn_add_me, "secondary_btn"))

        row = ctk.CTkFrame(left, fg_color="transparent")
        row.grid(row=3, column=0, sticky="ew", padx=16, pady=(6, 10))
        row.grid_columnconfigure(1, weight=1)

        lbl_mode = ctk.CTkLabel(row, text=self.theme.UI_TEXT.get("label_pairing_mode", "Pairing mode:"),
                                text_color=self.theme.UI_COLORS.get("muted_text"))
        lbl_mode.grid(row=0, column=0, sticky="w")
        self.theme.register(ThemedWidget(lbl_mode, "muted", text_key="label_pairing_mode"))

        self.mode_var = ctk.StringVar(value="single")
        self.mode_menu = ctk.CTkOptionMenu(row, values=["single", "multi"], variable=self.mode_var)
        self.mode_menu.grid(row=0, column=1, sticky="ew", padx=(10, 0))

        btn_row = ctk.CTkFrame(left, fg_color="transparent")
        btn_row.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 10))
        btn_row.grid_columnconfigure((0, 1), weight=1)

        self.btn_delete = ctk.CTkButton(btn_row, text=self.theme.UI_TEXT.get("btn_delete_selected", "Delete selected"),
                                        command=self._helper_delete_selected)
        self.btn_delete.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.theme.register(ThemedWidget(self.btn_delete, "danger_btn", text_key="btn_delete_selected"))

        self.btn_edit = ctk.CTkButton(btn_row, text=self.theme.UI_TEXT.get("btn_edit_exclusions", "Edit exclusion"),
                                      command=self._helper_edit_exclusion)
        self.btn_edit.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        self.theme.register(ThemedWidget(self.btn_edit, "secondary_btn", text_key="btn_edit_exclusions"))

        self.btn_generate = ctk.CTkButton(left, text=self.theme.UI_TEXT.get("btn_generate_export", "Generate + export assignments"),
                                          height=42, command=self._helper_generate_export)
        self.btn_generate.grid(row=5, column=0, sticky="ew", padx=16, pady=(6, 16))
        self.theme.register(ThemedWidget(self.btn_generate, "primary_btn", text_key="btn_generate_export"))

        lbl_list = ctk.CTkLabel(right, text=self.theme.UI_TEXT.get("helper_profiles_title", "Imported profiles"),
                                font=ctk.CTkFont(size=20, weight="bold"))
        lbl_list.grid(row=0, column=0, sticky="w", padx=16, pady=(16, 10))
        self.theme.register(ThemedWidget(lbl_list, "title", text_key="helper_profiles_title"))

        self.helper_list = ctk.CTkScrollableFrame(right, corner_radius=14)
        self.helper_list.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        self.helper_list.grid_columnconfigure(0, weight=1)
        self._refresh_helper_list()

    def _refresh_helper_list(self):
        for w in self.helper_list.winfo_children():
            w.destroy()

        if not self.helper_profiles:
            lbl = ctk.CTkLabel(self.helper_list, text=self.theme.UI_TEXT.get("helper_empty", "No profiles yet."),
                               text_color=self.theme.UI_COLORS.get("muted_text"))
            lbl.grid(row=0, column=0, padx=10, pady=10, sticky="w")
            self.theme.register(ThemedWidget(lbl, "muted", text_key="helper_empty"))
            return

        for i, prof in enumerate(self.helper_profiles):
            card = ctk.CTkFrame(self.helper_list, corner_radius=16, fg_color=self.theme.UI_COLORS.get("frame_bg"))
            card.grid(row=i, column=0, sticky="ew", padx=6, pady=6)
            card.grid_columnconfigure(0, weight=1)

            if self.selected_index == i:
                try:
                    card.configure(border_width=2, border_color=self.theme.UI_COLORS.get("selected_border"))
                except Exception:
                    pass

            excl = prof.excluded[0] if prof.excluded else "none"
            lbl = ctk.CTkLabel(card, text=f"{prof.name}\nExcluded: {excl}", justify="left")
            lbl.grid(row=0, column=0, sticky="w", padx=12, pady=10)
            self.theme.register(ThemedWidget(lbl, "title"))

            card.bind("<Button-1>", lambda e, idx=i: self._select_profile(idx))
            lbl.bind("<Button-1>", lambda e, idx=i: self._select_profile(idx))

    def _select_profile(self, idx: int):
        self.selected_index = idx
        self._refresh_helper_list()
        self.theme.apply_all()

    def _helper_import_profiles(self):
        paths = filedialog.askopenfilenames(
            title="Select profiles",
            filetypes=[("Secret Santa Profile", "*.ssprofile.json"), ("JSON", "*.json"), ("All files", "*.*")],
        )
        if not paths:
            return

        added = 0
        for p in paths:
            try:
                prof = backend.import_profile(Path(p))
                if any(x.name == prof.name for x in self.helper_profiles):
                    continue
                self.helper_profiles.append(prof)
                added += 1
            except Exception:
                continue

        self.selected_index = None
        self._refresh_helper_list()
        self.notify(f"Imported {added} profile(s). Total: {len(self.helper_profiles)}", 'success')

    def _helper_add_me(self):
        me = backend.get_my_identity()
        excluded_raw = self.part_exclusions.get().strip()
        excluded = [x.strip() for x in excluded_raw.split(";") if x.strip()]
        if len(excluded) > 1:
            self.notify("Only ONE exclusion per person is allowed.", 'error')
            return
        prof = backend.Profile(name=me.name, excluded=excluded, public_key_pem=me.public_key_pem)
        if any(x.name == prof.name for x in self.helper_profiles):
            self.notify("You are already in the list.", 'info')
            return
        self.helper_profiles.append(prof)
        self._refresh_helper_list()
        self.notify("You were added to the Santa Helper list.", 'success')

    def _helper_delete_selected(self):
        if self.selected_index is None:
            return
        name = self.helper_profiles[self.selected_index].name
        if not messagebox.askyesno("Delete", f"Delete '{name}'?"):
            return
        self.helper_profiles.pop(self.selected_index)
        self.selected_index = None
        self._refresh_helper_list()

    def _helper_edit_exclusion(self):
        if self.selected_index is None:
            self.notify("Select a profile first.", 'warning')
            return
        prof = self.helper_profiles[self.selected_index]
        dlg = ctk.CTkInputDialog(title="Edit exclusion", text=f"Set ONE excluded person for {prof.name} (blank for none):")
        val = dlg.get_input()
        if val is None:
            return
        val = val.strip()
        excluded = [val] if val else []
        self.helper_profiles[self.selected_index] = backend.Profile(name=prof.name, excluded=excluded, public_key_pem=prof.public_key_pem)
        self._refresh_helper_list()

    def _helper_generate_export(self):
        if len(self.helper_profiles) < 2:
            self.notify("Import or add at least 2 profiles.", 'error')
            return

        base_dir = filedialog.askdirectory(title="Choose base folder to create the output folder")
        if not base_dir:
            return

        from datetime import datetime
        folder_name = "assignments_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = Path(base_dir) / folder_name
        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            pairing = backend.generate_pairing(self.helper_profiles, mode=self.mode_var.get())
            assignments = backend.build_encrypted_assignments(self.helper_profiles, pairing)

            for giver_name, a in assignments.items():
                backend.export_assignment(a, out_dir / f"{giver_name}.ssassignment.json")

            self.notify(f"Exported {len(assignments)} assignment file(s) into: {out_dir}", 'success')

            me = backend.get_my_identity()
            my_file = out_dir / f"{me.name}.ssassignment.json"
            if my_file.exists():
                self.part_assignment_box.delete("1.0", "end")
                self.part_assignment_box.insert("1.0", f"Generated. Your assignment file was created:\n{my_file}\n\n")
        except Exception as e:
            self.notify(f"Failed: {e}", 'error')


if __name__ == "__main__":
    SecretSantaGUI().mainloop()
