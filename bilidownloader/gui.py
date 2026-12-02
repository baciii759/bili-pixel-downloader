from __future__ import annotations

import ctypes
import os
import sys
import threading
from pathlib import Path
from tkinter import BOTH, END, LEFT, RIGHT, X, filedialog
import tkinter as tk
from tkinter import font as tkfont
from typing import Any

from .core import (
    COOKIE_BROWSERS,
    DEFAULT_QUALITY,
    QUALITY_PRESETS,
    DownloadCancelled,
    default_download_dir,
    download_bilibili,
    humanize_error,
    normalize_url,
)


BG = "#171827"
HEADER = "#10111C"
SURFACE = "#FFF8E8"
FIELD = "#F5EBD8"
INK = "#171827"
MUTED = "#777284"
PINK = "#FB7299"
PINK_DARK = "#A93659"
PINK_LIGHT = "#FFD6E2"
CYAN = "#38D6C7"
CYAN_DARK = "#13766F"
YELLOW = "#FFD84D"
YELLOW_DARK = "#9B7100"
TRACK = "#242337"
TRACK_LIGHT = "#3A3650"
TERMINAL_TEXT = "#C9FFF9"

FONT_FAMILY = "Fusion Pixel 12px Prop zh-Hans"
COOKIE_FILE_LABEL = "cookies.txt 已选择"
COOKIE_FILE_CHOICE = "选择 cookies.txt…"


def _asset_path(name: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return root / "assets" / name


def _install_pixel_font() -> None:
    if os.name != "nt":
        return
    font_path = _asset_path("fusion-pixel-12px-zh_hans.ttf")
    if not font_path.exists():
        return
    try:
        ctypes.windll.gdi32.AddFontResourceExW(str(font_path), 0x10, 0)
    except (AttributeError, OSError):
        pass


def _font(size: int) -> tuple[str, int]:
    return (FONT_FAMILY, -size)


def _format_speed(bytes_per_second: float | None) -> str:
    if not bytes_per_second:
        return ""
    value = float(bytes_per_second)
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if value < 1024 or unit == "GB/s":
            return f"{value:.1f} {unit}"
        value /= 1024
    return ""


def _format_eta(seconds: int | None) -> str:
    if seconds is None:
        return ""
    seconds = max(0, int(seconds))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


class PixelCard(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        shadow: str = PINK_DARK,
        padding: tuple[int, int] = (18, 14),
    ) -> None:
        super().__init__(parent, bg=shadow, bd=0, highlightthickness=0)
        self.inner = tk.Frame(
            self,
            bg=SURFACE,
            bd=0,
            highlightbackground=INK,
            highlightthickness=2,
        )
        self.inner.pack(fill=BOTH, expand=True, padx=(0, 5), pady=(0, 5))
        self.content = tk.Frame(self.inner, bg=SURFACE, bd=0)
        self.content.pack(fill=BOTH, expand=True, padx=padding[0], pady=padding[1])


class PixelButton(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Any,
        *,
        bg: str = PINK,
        active_bg: str = PINK_DARK,
        fg: str = INK,
        font_size: int = 12,
        padx: int = 16,
        pady: int = 9,
        shadow: str = INK,
    ) -> None:
        super().__init__(parent, bg=shadow, bd=0, highlightthickness=0)
        self._normal_bg = bg
        self._active_bg = active_bg
        self._normal_fg = fg
        self.button = tk.Button(
            self,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
            disabledforeground="#8A8495",
            relief="flat",
            bd=0,
            cursor="hand2",
            font=_font(font_size),
            padx=padx,
            pady=pady,
        )
        self.button.pack(padx=(0, 4), pady=(0, 4))

    def set_enabled(self, enabled: bool) -> None:
        self.button.configure(
            state="normal" if enabled else "disabled",
            cursor="hand2" if enabled else "arrow",
        )

    def set_text(self, text: str) -> None:
        self.button.configure(text=text)

    def set_command(self, command: Any) -> None:
        self.button.configure(command=command)

    def set_style(self, bg: str, active_bg: str, fg: str = INK) -> None:
        self._normal_bg = bg
        self._active_bg = active_bg
        self._normal_fg = fg
        self.button.configure(
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
        )


class PixelSelect(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.StringVar,
        values: list[str],
        *,
        on_change: Any = None,
    ) -> None:
        super().__init__(parent, bg=INK, bd=0, highlightthickness=0)
        self.variable = variable
        self.values = values
        self.on_change = on_change
        self._enabled = True

        self.menu = tk.Menu(
            self,
            tearoff=0,
            bg=SURFACE,
            fg=INK,
            activebackground=PINK,
            activeforeground=INK,
            bd=1,
            relief="solid",
            font=_font(12),
        )
        for value in values:
            self.menu.add_command(label=value, command=lambda item=value: self._choose(item))

        box = tk.Frame(self, bg=FIELD, highlightbackground=INK, highlightthickness=2)
        box.pack(fill=X, padx=(0, 4), pady=(0, 4))
        self.button = tk.Button(
            box,
            text=self._display_text(),
            command=self.open_menu,
            bg=FIELD,
            fg=INK,
            activebackground=PINK_LIGHT,
            activeforeground=INK,
            relief="flat",
            bd=0,
            anchor="w",
            cursor="hand2",
            font=_font(12),
            padx=10,
            pady=9,
        )
        self.button.pack(fill=X)

    def _display_text(self) -> str:
        return f"{self.variable.get()}  v"

    def _refresh(self) -> None:
        self.button.configure(text=self._display_text())

    def _choose(self, value: str) -> None:
        self.variable.set(value)
        self._refresh()
        if self.on_change:
            self.on_change()

    def set_value(self, value: str, *, notify: bool = False) -> None:
        self.variable.set(value)
        self._refresh()
        if notify and self.on_change:
            self.on_change()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.button.configure(
            state="normal" if enabled else "disabled",
            cursor="hand2" if enabled else "arrow",
        )

    def open_menu(self) -> None:
        if not self._enabled:
            return
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height()
        try:
            self.menu.tk_popup(x, y)
        finally:
            self.menu.grab_release()


class PixelProgress(tk.Canvas):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(
            parent,
            height=28,
            bg=SURFACE,
            bd=0,
            highlightthickness=0,
        )
        self.percent = 0.0
        self.bind("<Configure>", lambda _event: self._draw())

    def set(self, percent: float) -> None:
        self.percent = max(0.0, min(100.0, float(percent)))
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width = max(20, self.winfo_width())
        height = max(20, self.winfo_height())
        self.create_rectangle(0, 0, width - 1, height - 1, fill=INK, outline="")
        self.create_rectangle(3, 3, width - 4, height - 4, fill=TRACK, outline="")
        count = 28
        left = 6
        right = width - 6
        gap = 3
        block_width = max(2, (right - left - gap * (count - 1)) / count)
        filled = round(self.percent / 100 * count)
        for index in range(count):
            x1 = left + index * (block_width + gap)
            x2 = x1 + block_width
            color = PINK if index < filled else TRACK_LIGHT
            self.create_rectangle(x1, 7, x2, height - 8, fill=color, outline="")


class PixelStripe(tk.Canvas):
    COLORS = (PINK, CYAN, YELLOW, "#4B4763")

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, height=7, bg=HEADER, bd=0, highlightthickness=0)
        self.bind("<Configure>", lambda _event: self._draw())

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width()
        block = 32
        for index, x in enumerate(range(0, width, block)):
            color = self.COLORS[(index // 2) % len(self.COLORS)]
            self.create_rectangle(x, 0, min(width, x + block), 7, fill=color, outline="")


class PixelDialog(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        *,
        confirm: bool = False,
        danger: bool = False,
    ) -> None:
        super().__init__(parent)
        self.result = False
        self.overrideredirect(True)
        self.configure(bg=INK)
        self.resizable(False, False)
        self.transient(parent)
        self.attributes("-topmost", True)

        width, height = 500, 224
        self.geometry(f"{width}x{height}")

        border = tk.Frame(self, bg=SURFACE, highlightbackground=INK, highlightthickness=3)
        border.pack(fill=BOTH, expand=True)

        title_bar = tk.Frame(border, bg=HEADER, height=38)
        title_bar.pack(fill=X)
        title_bar.pack_propagate(False)
        tk.Label(
            title_bar,
            text=f"// {title}",
            bg=HEADER,
            fg=YELLOW if danger else CYAN,
            font=_font(12),
            anchor="w",
        ).pack(side=LEFT, padx=12)
        close = tk.Button(
            title_bar,
            text="X",
            command=self._cancel,
            bg=HEADER,
            fg=SURFACE,
            activebackground=PINK,
            activeforeground=INK,
            relief="flat",
            bd=0,
            font=_font(12),
            cursor="hand2",
            padx=12,
            pady=3,
        )
        close.pack(side=RIGHT, padx=5, pady=5)

        body = tk.Frame(border, bg=SURFACE)
        body.pack(fill=BOTH, expand=True, padx=18, pady=16)
        icon = tk.Canvas(body, width=36, height=48, bg=SURFACE, highlightthickness=0)
        icon.pack(side=LEFT, anchor="n", padx=(0, 14))
        icon.create_rectangle(5, 3, 31, 37, fill=YELLOW if danger else PINK, outline=INK, width=2)
        icon.create_rectangle(16, 9, 20, 26, fill=INK, outline="")
        icon.create_rectangle(16, 29, 20, 33, fill=INK, outline="")

        tk.Label(
            body,
            text=message,
            bg=SURFACE,
            fg=INK,
            font=_font(12),
            justify="left",
            anchor="nw",
            wraplength=390,
        ).pack(side=LEFT, fill=BOTH, expand=True, anchor="n")

        actions = tk.Frame(border, bg=SURFACE)
        actions.pack(fill=X, padx=18, pady=(0, 16))
        if confirm:
            cancel = PixelButton(
                actions,
                "取消",
                self._cancel,
                bg=FIELD,
                active_bg=PINK_LIGHT,
                fg=INK,
                padx=18,
                pady=7,
            )
            cancel.pack(side=RIGHT)
            ok = PixelButton(
                actions,
                "确定",
                self._accept,
                bg=PINK,
                active_bg=PINK_LIGHT,
                fg=INK,
                padx=18,
                pady=7,
            )
            ok.pack(side=RIGHT, padx=(0, 9))
        else:
            ok = PixelButton(
                actions,
                "知道了",
                self._accept,
                bg=PINK if not danger else YELLOW,
                active_bg=PINK_LIGHT,
                fg=INK,
                padx=20,
                pady=7,
            )
            ok.pack(side=RIGHT)

        self.bind("<Escape>", lambda _event: self._cancel())
        self.bind("<Return>", lambda _event: self._accept())
        self._center(parent, width, height)
        self.grab_set()
        self.after(30, self.focus_force)

    def _center(self, parent: tk.Misc, width: int, height: int) -> None:
        self.update_idletasks()
        if parent.winfo_viewable():
            x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        else:
            x = (self.winfo_screenwidth() - width) // 2
            y = (self.winfo_screenheight() - height) // 2
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

    def _accept(self) -> None:
        self.result = True
        self.destroy()

    def _cancel(self) -> None:
        self.result = False
        self.destroy()

    @classmethod
    def show_info(cls, parent: tk.Misc, title: str, message: str, *, danger: bool = False) -> None:
        dialog = cls(parent, title, message, danger=danger)
        parent.wait_window(dialog)

    @classmethod
    def ask_yes_no(cls, parent: tk.Misc, title: str, message: str) -> bool:
        dialog = cls(parent, title, message, confirm=True)
        parent.wait_window(dialog)
        return dialog.result


class DownloaderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.worker: threading.Thread | None = None
        self.cancel_event = threading.Event()
        self.last_output_dir: Path | None = None
        self.last_file: Path | None = None
        self.cookie_file: Path | None = None

        self.url_var = tk.StringVar()
        self.dir_var = tk.StringVar(value=str(default_download_dir()))
        self.quality_var = tk.StringVar(value=DEFAULT_QUALITY)
        self.cookie_var = tk.StringVar(value="不使用（公开视频）")
        self.status_var = tk.StringVar(value="准备就绪")
        self.detail_var = tk.StringVar(value="> 等待视频链接...")
        self.percent_var = tk.StringVar(value="0%")

        self._configure_window()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_window(self) -> None:
        self.root.title("哔哩下载器 // BILIDL")
        self.root.configure(bg=BG)
        try:
            self.root.iconbitmap(default=str(_asset_path("icon.ico")))
        except tk.TclError:
            pass
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        width = min(940, max(820, int(screen_width * 0.68)))
        height = min(780, max(660, int(screen_height * 0.88)))
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2 - 18)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(780, 650)
        self.root.option_add("*Font", _font(12))
        self.root.configure(cursor="arrow")
        self.root.after(20, self._apply_dark_titlebar)

    def _apply_dark_titlebar(self) -> None:
        if os.name != "nt":
            return
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2)
            enabled = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                20,
                ctypes.byref(enabled),
                ctypes.sizeof(enabled),
            )
            caption = ctypes.c_int(0x001C1110)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                35,
                ctypes.byref(caption),
                ctypes.sizeof(caption),
            )
        except (AttributeError, OSError):
            pass

    def _build_ui(self) -> None:
        self._build_header()
        self.body = tk.Frame(self.root, bg=BG)
        self.body.pack(fill=BOTH, expand=True, padx=32, pady=(16, 12))

        self._build_url_card()
        self._build_options_card()
        self._build_status_card()
        self._build_footer()

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=HEADER, height=108)
        header.pack(fill=X)
        header.pack_propagate(False)

        inner = tk.Frame(header, bg=HEADER)
        inner.pack(fill=BOTH, expand=True, padx=32, pady=17)

        logo = tk.Canvas(inner, width=66, height=66, bg=HEADER, highlightthickness=0)
        logo.pack(side=LEFT)
        logo.create_rectangle(2, 2, 63, 63, outline=SURFACE, width=2)
        pattern = (
            "1111110",
            "1100011",
            "1100011",
            "1111110",
            "1100011",
            "1100011",
            "1111110",
        )
        for row, bits in enumerate(pattern):
            for col, bit in enumerate(bits):
                if bit == "1":
                    x1 = 9 + col * 7
                    y1 = 9 + row * 7
                    logo.create_rectangle(x1, y1, x1 + 6, y1 + 6, fill=PINK, outline="")
        logo.create_rectangle(56, 6, 61, 11, fill=YELLOW, outline="")

        titles = tk.Frame(inner, bg=HEADER)
        titles.pack(side=LEFT, padx=(16, 0), pady=1)
        tk.Label(
            titles,
            text="BILIBILI VIDEO TOOL // 01",
            bg=HEADER,
            fg=CYAN,
            font=_font(12),
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            titles,
            text="哔哩下载器",
            bg=HEADER,
            fg=SURFACE,
            font=_font(24),
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))
        tk.Label(
            titles,
            text="PASTE  >>  DOWNLOAD  >>  PLAY",
            bg=HEADER,
            fg="#8D89A3",
            font=_font(12),
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        badges = tk.Frame(inner, bg=HEADER)
        badges.pack(side=RIGHT, pady=7)
        badge = tk.Frame(badges, bg=YELLOW, highlightbackground=INK, highlightthickness=2)
        badge.pack(anchor="e")
        tk.Label(
            badge,
            text=" MP4 READY ",
            bg=YELLOW,
            fg=INK,
            font=_font(12),
        ).pack(padx=6, pady=5)
        tk.Label(
            badges,
            text="H.264 + AAC / NO SETUP",
            bg=HEADER,
            fg="#8D89A3",
            font=_font(12),
        ).pack(anchor="e", pady=(6, 0))

        PixelStripe(self.root).pack(fill=X)

    def _section_header(self, parent: tk.Misc, number: str, title: str, caption: str) -> tk.Frame:
        row = tk.Frame(parent, bg=SURFACE)
        row.pack(fill=X)
        badge = tk.Frame(row, bg=INK, width=28, height=28)
        badge.pack(side=LEFT)
        badge.pack_propagate(False)
        tk.Label(
            badge,
            text=number,
            bg=INK,
            fg=PINK,
            font=_font(12),
        ).place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(
            row,
            text=title,
            bg=SURFACE,
            fg=INK,
            font=_font(16),
            anchor="w",
        ).pack(side=LEFT, padx=(10, 0))
        tk.Label(
            row,
            text=caption,
            bg=SURFACE,
            fg=MUTED,
            font=_font(12),
            anchor="w",
        ).pack(side=LEFT, padx=(10, 0))
        return row

    def _build_url_card(self) -> None:
        card = PixelCard(self.body, shadow=PINK_DARK)
        card.pack(fill=X)
        self._section_header(card.content, "01", "视频链接", "// VIDEO LINK")

        row = tk.Frame(card.content, bg=SURFACE)
        row.pack(fill=X, pady=(10, 0))

        field = tk.Frame(
            row,
            bg=FIELD,
            bd=0,
            highlightbackground=INK,
            highlightthickness=2,
        )
        field.pack(side=LEFT, fill=X, expand=True)
        self.url_entry = tk.Entry(
            field,
            textvariable=self.url_var,
            bg=FIELD,
            fg=INK,
            insertbackground=INK,
            selectbackground=PINK,
            selectforeground=INK,
            relief="flat",
            bd=0,
            font=_font(16),
        )
        self.url_entry.pack(fill=X, padx=11, pady=9)
        self.url_entry.bind("<Return>", lambda _event: self.start_download())
        self.url_entry.bind(
            "<FocusIn>",
            lambda _event: field.configure(highlightbackground=PINK),
        )
        self.url_entry.bind(
            "<FocusOut>",
            lambda _event: field.configure(highlightbackground=INK),
        )

        self.paste_btn = PixelButton(
            row,
            "粘贴",
            self.paste_url,
            bg=CYAN,
            active_bg="#9DF5EC",
            fg=INK,
            font_size=12,
            padx=18,
            pady=8,
        )
        self.paste_btn.pack(side=LEFT, padx=(10, 0))

        tk.Label(
            card.content,
            text="支持 bilibili.com、b23.tv 短链或包含链接的分享文案。也可直接输入 BV 号。",
            bg=SURFACE,
            fg=MUTED,
            font=_font(12),
            anchor="w",
        ).pack(anchor="w", pady=(7, 0))

    def _field_label(self, parent: tk.Misc, text: str) -> tk.Label:
        return tk.Label(
            parent,
            text=text,
            bg=SURFACE,
            fg=INK,
            font=_font(12),
            anchor="w",
        )

    def _build_options_card(self) -> None:
        card = PixelCard(self.body, shadow=CYAN_DARK)
        card.pack(fill=X, pady=(12, 0))
        self._section_header(card.content, "02", "保存设置", "// SAVE OPTIONS")

        fields = tk.Frame(card.content, bg=SURFACE)
        fields.pack(fill=X, pady=(9, 0))
        fields.columnconfigure(0, weight=1)
        fields.columnconfigure(1, weight=1)

        left = tk.Frame(fields, bg=SURFACE)
        left.grid(row=0, column=0, sticky="new", padx=(0, 22))
        self._field_label(left, "保存目录  /  SAVE TO").pack(anchor="w", pady=(0, 6))
        dir_row = tk.Frame(left, bg=SURFACE)
        dir_row.pack(fill=X)
        dir_box = tk.Frame(
            dir_row,
            bg=FIELD,
            highlightbackground=INK,
            highlightthickness=2,
        )
        dir_box.pack(side=LEFT, fill=X, expand=True)
        self.dir_entry = tk.Entry(
            dir_box,
            textvariable=self.dir_var,
            bg=FIELD,
            fg=INK,
            insertbackground=INK,
            selectbackground=PINK,
            selectforeground=INK,
            relief="flat",
            bd=0,
            font=_font(12),
        )
        self.dir_entry.pack(fill=X, padx=9, pady=9)
        self.dir_entry.xview_moveto(1)
        self.browse_btn = PixelButton(
            dir_row,
            "浏览",
            self.choose_directory,
            bg=YELLOW,
            active_bg="#FFE999",
            fg=INK,
            font_size=12,
            padx=12,
            pady=7,
        )
        self.browse_btn.pack(side=LEFT, padx=(8, 0))
        tk.Label(
            left,
            text="默认保存到 Downloads\\Bilibili",
            bg=SURFACE,
            fg=MUTED,
            font=_font(12),
            anchor="w",
        ).pack(anchor="w", pady=(6, 0))

        right = tk.Frame(fields, bg=SURFACE)
        right.grid(row=0, column=1, sticky="new")
        right.columnconfigure(0, weight=1)
        right.columnconfigure(1, weight=1)
        self._field_label(right, "输出画质  /  FORMAT").grid(
            row=0,
            column=0,
            sticky="w",
            pady=(0, 6),
        )
        self._field_label(right, "登录状态  /  COOKIES").grid(
            row=0,
            column=1,
            sticky="w",
            padx=(10, 0),
            pady=(0, 6),
        )
        self.quality_select = PixelSelect(
            right,
            self.quality_var,
            list(QUALITY_PRESETS.keys()),
        )
        self.quality_select.grid(row=1, column=0, sticky="ew")
        self.cookie_select = PixelSelect(
            right,
            self.cookie_var,
            ["不使用（公开视频）", *COOKIE_BROWSERS.keys(), COOKIE_FILE_CHOICE],
            on_change=self._on_cookie_selected,
        )
        self.cookie_select.grid(row=1, column=1, sticky="ew", padx=(10, 0))
        tk.Label(
            right,
            text="高清画质通常需要登录 B 站",
            bg=SURFACE,
            fg=MUTED,
            font=_font(12),
            anchor="w",
        ).grid(row=2, column=1, sticky="w", padx=(10, 0), pady=(6, 0))

    def _build_status_card(self) -> None:
        card = PixelCard(self.body, shadow=YELLOW_DARK, padding=(18, 13))
        card.pack(fill=BOTH, expand=True, pady=(12, 0))
        content = card.content

        top = tk.Frame(content, bg=SURFACE)
        top.pack(fill=X)
        left = tk.Frame(top, bg=SURFACE)
        left.pack(side=LEFT)
        self._section_header(left, "03", "下载状态", "// TRANSFER STATUS")
        tk.Label(
            left,
            textvariable=self.status_var,
            bg=SURFACE,
            fg=PINK_DARK,
            font=_font(16),
            anchor="w",
        ).pack(anchor="w", padx=(38, 0), pady=(3, 0))
        tk.Label(
            top,
            textvariable=self.percent_var,
            bg=SURFACE,
            fg=PINK_DARK,
            font=_font(24),
            anchor="e",
        ).pack(side=RIGHT, anchor="n", pady=(1, 0))

        self.progress = PixelProgress(content)
        self.progress.pack(fill=X, pady=(9, 9))

        terminal = tk.Frame(
            content,
            bg=TRACK,
            highlightbackground=INK,
            highlightthickness=2,
        )
        terminal.pack(fill=BOTH, expand=True)
        terminal_head = tk.Frame(terminal, bg=TRACK)
        terminal_head.pack(fill=X, padx=10, pady=(7, 2))
        tk.Label(
            terminal_head,
            text="LOG >>",
            bg=TRACK,
            fg=CYAN,
            font=_font(12),
            anchor="w",
        ).pack(side=LEFT)
        tk.Label(
            terminal_head,
            text="LOCAL / PRIVATE",
            bg=TRACK,
            fg="#77718F",
            font=_font(12),
            anchor="e",
        ).pack(side=RIGHT)
        self.detail_label = tk.Label(
            terminal,
            textvariable=self.detail_var,
            bg=TRACK,
            fg=TERMINAL_TEXT,
            font=_font(12),
            justify="left",
            anchor="nw",
            wraplength=770,
        )
        self.detail_label.pack(fill=BOTH, expand=True, padx=10, pady=(2, 9))

        actions = tk.Frame(content, bg=SURFACE)
        actions.pack(fill=X, pady=(10, 0))
        self.open_btn = PixelButton(
            actions,
            "打开文件夹",
            self.open_folder,
            bg=FIELD,
            active_bg=PINK_LIGHT,
            fg=INK,
            font_size=12,
            padx=16,
            pady=8,
        )
        self.open_btn.pack(side=LEFT)
        self.open_btn.set_enabled(False)

        self.download_btn = PixelButton(
            actions,
            "开始下载  >",
            self.start_download,
            bg=PINK,
            active_bg=PINK_LIGHT,
            fg=INK,
            font_size=12,
            padx=30,
            pady=9,
        )
        self.download_btn.pack(side=RIGHT)

    def _build_footer(self) -> None:
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill=X)
        tk.Label(
            footer,
            text="[ ! ] 请仅下载你有权保存的内容，并遵守哔哩哔哩平台规则与著作权法律。",
            bg=BG,
            fg="#8D89A3",
            font=_font(12),
        ).pack(pady=(7, 0))

    def paste_url(self) -> None:
        try:
            value = self.root.clipboard_get()
        except tk.TclError:
            PixelDialog.show_info(
                self.root,
                "剪贴板为空",
                "请先复制 B 站视频链接，再点击粘贴。",
            )
            return
        self.url_var.set(value.strip())
        self.url_entry.icursor(END)
        self.url_entry.focus_set()

    def choose_directory(self) -> None:
        selected = filedialog.askdirectory(
            parent=self.root,
            title="选择视频保存位置",
            initialdir=self.dir_var.get() or str(default_download_dir()),
        )
        if selected:
            self.dir_var.set(selected)
            self.dir_entry.xview_moveto(1)

    def _on_cookie_selected(self) -> None:
        if self.cookie_var.get() != COOKIE_FILE_CHOICE:
            self.cookie_file = None
            return
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="选择 cookies.txt 文件",
            filetypes=[("Netscape cookies", "*.txt"), ("所有文件", "*.*")],
        )
        if selected:
            self.cookie_file = Path(selected)
            self.cookie_select.set_value(COOKIE_FILE_LABEL)
        else:
            self.cookie_file = None
            self.cookie_select.set_value("不使用（公开视频）")

    def _cookie_options(self) -> tuple[str | None, Path | None]:
        label = self.cookie_var.get()
        if label == COOKIE_FILE_LABEL and self.cookie_file:
            return None, self.cookie_file
        return COOKIE_BROWSERS.get(label), None

    def _set_busy(self, busy: bool) -> None:
        entry_state = "disabled" if busy else "normal"
        self.url_entry.configure(state=entry_state)
        self.dir_entry.configure(state=entry_state)
        self.paste_btn.set_enabled(not busy)
        self.browse_btn.set_enabled(not busy)
        self.quality_select.set_enabled(not busy)
        self.cookie_select.set_enabled(not busy)
        if busy:
            self.download_btn.set_text("取消下载  X")
            self.download_btn.set_command(self.cancel_download)
            self.download_btn.set_style(TRACK_LIGHT, "#55506A", SURFACE)
            self.download_btn.set_enabled(True)
        else:
            self.download_btn.set_text("开始下载  >")
            self.download_btn.set_command(self.start_download)
            self.download_btn.set_style(PINK, PINK_LIGHT, INK)
            self.download_btn.set_enabled(True)

    def start_download(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        try:
            url = normalize_url(self.url_var.get())
        except ValueError as exc:
            PixelDialog.show_info(self.root, "链接有误", str(exc), danger=True)
            self.url_entry.focus_set()
            return
        destination = Path(self.dir_var.get().strip() or str(default_download_dir())).expanduser()
        try:
            destination.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            PixelDialog.show_info(
                self.root,
                "无法保存",
                f"无法创建保存目录：\n{exc}",
                danger=True,
            )
            return

        self.url_var.set(url)
        self.dir_var.set(str(destination))
        self.cancel_event.clear()
        self.last_file = None
        self.last_output_dir = destination
        self._set_busy(True)
        self.progress.set(0)
        self.percent_var.set("0%")
        self.status_var.set("正在解析视频…")
        self.detail_var.set("> 正在获取视频信息和可用画质，请稍候。")
        browser, cookie_file = self._cookie_options()
        quality = self.quality_var.get()

        self.worker = threading.Thread(
            target=self._download_worker,
            args=(url, destination, quality, browser, cookie_file),
            daemon=True,
        )
        self.worker.start()

    def _download_worker(
        self,
        url: str,
        destination: Path,
        quality: str,
        browser: str | None,
        cookie_file: Path | None,
    ) -> None:
        try:
            result = download_bilibili(
                url=url,
                output_dir=destination,
                quality=quality,
                cookie_browser=browser,
                cookie_file=cookie_file,
                progress_callback=lambda data: self.root.after(0, self._on_progress, data),
                cancel_event=self.cancel_event,
            )
            self.root.after(0, self._on_success, result)
        except DownloadCancelled:
            self.root.after(0, self._on_cancelled)
        except Exception as exc:
            self.root.after(0, self._on_error, humanize_error(exc))

    def _on_progress(self, data: dict[str, Any]) -> None:
        if self.worker is None or not self.worker.is_alive():
            return
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            percent = min(100.0, downloaded * 100 / total) if total else 0
            self.progress.set(percent)
            self.percent_var.set(f"{percent:.0f}%")
            self.status_var.set("正在下载…")
            speed = _format_speed(data.get("speed"))
            eta = _format_eta(data.get("eta"))
            fragments = ""
            if data.get("fragment_index") and data.get("fragment_count"):
                fragments = f"分片 {data['fragment_index']}/{data['fragment_count']}"
            details = "  |  ".join(
                part for part in (speed, f"剩余 {eta}" if eta else "", fragments) if part
            )
            if details:
                self.detail_var.set(f"> {details}")
        elif status == "finished":
            self.progress.set(100)
            self.percent_var.set("100%")
            self.status_var.set("正在合并音视频…")
            self.detail_var.set("> 数据下载完成，正在生成可直接播放的 MP4 文件。")

    def _on_success(self, result: Any) -> None:
        self._set_busy(False)
        self.last_output_dir = result.output_dir
        self.last_file = result.file_path
        self.progress.set(100)
        self.percent_var.set("100%")
        self.status_var.set("下载完成")
        if result.file_path:
            self.detail_var.set(f"> {result.title}\n> 已保存：{result.file_path}")
        else:
            self.detail_var.set(f"> {result.title}\n> 已保存到：{result.output_dir}")
        self.open_btn.set_enabled(True)

    def _on_cancelled(self) -> None:
        self._set_busy(False)
        self.progress.set(0)
        self.percent_var.set("0%")
        self.status_var.set("已取消")
        self.detail_var.set("> 本次下载已停止，可以修改链接后重新开始。")

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        self.progress.set(0)
        self.percent_var.set("0%")
        self.status_var.set("下载失败")
        self.detail_var.set(f"> ERROR: {message}")
        PixelDialog.show_info(self.root, "下载失败", message, danger=True)

    def cancel_download(self) -> None:
        if not self.worker or not self.worker.is_alive():
            return
        self.cancel_event.set()
        self.status_var.set("正在取消…")
        self.detail_var.set("> 正在停止当前下载，请稍候。")
        self.download_btn.set_enabled(False)

    def open_folder(self) -> None:
        target = self.last_file.parent if self.last_file else self.last_output_dir
        if not target or not target.exists():
            PixelDialog.show_info(self.root, "文件夹不存在", "保存文件夹暂时不可用。")
            return
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
        except OSError as exc:
            PixelDialog.show_info(self.root, "无法打开", str(exc), danger=True)

    def _on_close(self) -> None:
        if self.worker and self.worker.is_alive():
            should_close = PixelDialog.ask_yes_no(
                self.root,
                "正在下载",
                "当前下载尚未完成，确定要退出吗？",
            )
            if not should_close:
                return
            self.cancel_event.set()
        self.root.destroy()


def run() -> None:
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    _install_pixel_font()
    root = tk.Tk()

    global FONT_FAMILY
    if FONT_FAMILY not in tkfont.families(root):
        FONT_FAMILY = "Microsoft YaHei UI"
    DownloaderApp(root)
    root.mainloop()
