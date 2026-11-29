"""A方向的ttk控件外观与中文模态弹窗；保留原生键盘、焦点、禁用态及Combobox行为。"""

import tkinter as tk
from tkinter import ttk
from typing import Any, List, Optional, Sequence, Tuple

from src.theme import COLORS, resolve_font_family


def install_control_elements(root, style, colors: dict) -> None:
    """为现有ttk布局安装可拉伸圆角边界，图像跟随根窗口释放。"""
    from PIL import Image, ImageDraw, ImageTk

    images = []

    def surface(fill, border):
        image = Image.new('RGBA', (80, 80), colors['surface'])
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((1, 1, 78, 78), radius=16, fill=fill, outline=border, width=2)
        image = image.resize((24, 24), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(image, master=root)
        images.append(photo)
        return photo

    definitions = {
        'TButton': (
            colors['surface'], colors['hover'], colors['text'], colors['border']),
        'Secondary.TButton': (
            colors['surface'], colors['hover'], colors['text'], colors['border']),
        'Primary.TButton': (
            colors['primary'], colors['primary_hover'], colors['surface'], colors['primary']),
        'Accent.TButton': (
            colors['primary'], colors['primary_hover'], colors['surface'], colors['primary']),
        'Danger.TButton': (
            colors['danger_soft'], colors['danger_soft_hover'],
            colors['danger_dark'], colors['danger_soft']),
    }
    for index, (name, (fill, hover, foreground, border)) in enumerate(definitions.items()):
        element = f'Puff{index}.Button.border'
        normal, active = surface(fill, border), surface(hover, border)
        disabled = surface(colors['bg'], colors['border'])
        focused = surface(fill, colors['primary'] if fill == colors['surface'] else colors['text'])
        style.element_create(element, 'image', normal,
                             ('disabled', disabled), ('pressed', active), ('active', active),
                             ('focus', focused),
                             border=5, sticky='nsew')
        style.layout(name, [(element, {'sticky': 'nsew', 'children': [
            ('Button.padding', {'sticky': 'nsew', 'children': [
                ('Button.label', {'sticky': 'nsew'})]})]})])
        style.configure(name, foreground=foreground, padding=(8, 3), borderwidth=0)
        style.map(name, foreground=[
            ('disabled', colors['text_secondary']), ('!disabled', foreground)])

    normal = surface(colors['surface'], colors['border'])
    focus = surface(colors['surface'], colors['primary'])
    disabled = surface(colors['bg'], colors['border'])
    style.element_create('Puff.Entry.border', 'image', normal,
                         ('disabled', disabled), ('focus', focus), border=5, sticky='nsew')
    style.layout('TEntry', [('Puff.Entry.border', {'sticky': 'nsew', 'children': [
        ('Entry.padding', {'sticky': 'nsew', 'children': [
            ('Entry.textarea', {'sticky': 'nsew'})]})]})])
    arrow = Image.new('RGBA', (40, 40), (0, 0, 0, 0))
    ImageDraw.Draw(arrow).line([(12, 16), (20, 24), (28, 16)],
                              fill=colors['text_secondary'], width=3)
    down = ImageTk.PhotoImage(arrow.resize((20, 20), Image.Resampling.LANCZOS), master=root)
    images.append(down)
    style.element_create('Puff.Combobox.downarrow', 'image', down, sticky='')
    style.layout('TCombobox', [('Puff.Entry.border', {'sticky': 'nsew', 'children': [
        ('Puff.Combobox.downarrow', {'side': 'right', 'sticky': 'ns'}),
        ('Combobox.padding', {'sticky': 'nsew', 'children': [
            ('Combobox.textarea', {'sticky': 'nsew'})]})]})])
    # ttkbootstrap支持原有style名称；所有图像必须保持Python引用。
    root._puffline_control_images = images


def style_text_widget(widget, *, padx: int = 8, pady: int = 6) -> None:
    """为白底主题中的 tk.Text / tk.Listbox 补充细边框与聚焦高亮。"""
    options = {
        'bg': COLORS['surface'],
        'fg': COLORS['text'],
        'relief': tk.FLAT,
        'borderwidth': 0,
        'highlightthickness': 1,
        'highlightbackground': COLORS['border'],
        'highlightcolor': COLORS['focus'],
        'selectbackground': COLORS['primary_soft'],
        'selectforeground': COLORS['primary'],
    }
    if isinstance(widget, tk.Text):
        options['padx'] = padx
        options['pady'] = pady
        options['insertbackground'] = COLORS['text']
    try:
        widget.configure(**options)
    except tk.TclError:
        pass


def _resolve_dialog_parent(parent=None):
    """定位弹窗应依附的顶层窗口，避免被当前模态子窗口挡住。"""
    if parent is not None:
        try:
            if parent.winfo_exists():
                return parent.winfo_toplevel()
        except Exception:
            pass
    root = getattr(tk, '_default_root', None)
    if root is None:
        return None
    try:
        if not root.winfo_exists():
            return None
        grabbed = root.grab_current()
        if grabbed is not None and grabbed.winfo_exists():
            return grabbed.winfo_toplevel()
        focused = root.focus_displayof()
        if focused is not None and focused.winfo_exists():
            return focused.winfo_toplevel()
    except tk.TclError:
        pass
    return root


def _center_modal_window(dialog: tk.Toplevel, parent=None, min_w: int = 340, min_h: int = 150):
    """按父窗口居中并限制在屏幕可见区内。"""
    dialog.update_idletasks()
    screen_w = max(dialog.winfo_screenwidth(), 320)
    screen_h = max(dialog.winfo_screenheight(), 240)
    width = min(max(dialog.winfo_reqwidth(), min_w), max(320, screen_w - 40))
    height = min(max(dialog.winfo_reqheight(), min_h), max(200, screen_h - 80))
    if parent is not None:
        try:
            parent.update_idletasks()
            x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        except tk.TclError:
            x = (screen_w - width) // 2
            y = (screen_h - height) // 2
    else:
        x = (screen_w - width) // 2
        y = (screen_h - height) // 2
    x = max(12, min(x, max(12, screen_w - width - 12)))
    y = max(24, min(y, max(24, screen_h - height - 32)))
    dialog.geometry(f"{width}x{height}+{x}+{y}")


_DIALOG_BADGES = {
    'info': ('i', COLORS['info'], COLORS['primary_soft']),
    'warning': ('!', COLORS['stale_text'], '#FFF3E0'),
    'error': ('×', COLORS['danger_dark'], COLORS['danger_soft']),
    'question': ('?', COLORS['primary'], COLORS['primary_soft']),
}


class ChineseMessageDialog:
    """统一浅色主题的中文消息与确认对话框，消除 macOS 英文按钮。"""

    def __init__(
        self,
        parent,
        title: str,
        message: str,
        buttons: Sequence[Tuple[str, Any, str]],
        *,
        kind: str = 'info',
        default_index: int = 0,
        escape_value: Any = None,
    ):
        self.result = escape_value
        self._escape_value = escape_value
        self._default_index = max(0, min(default_index, len(buttons) - 1))
        self._button_specs = list(buttons)
        self._buttons: List[ttk.Button] = []
        self._values: List[Any] = []
        self._parent = _resolve_dialog_parent(parent)
        self._prev_grab = None
        if self._parent is not None:
            try:
                self._prev_grab = self._parent.grab_current()
            except tk.TclError:
                self._prev_grab = None

        self.dialog = tk.Toplevel(self._parent)
        self.dialog.title(title)
        self.dialog.configure(bg=COLORS['surface'])
        self.dialog.resizable(False, False)
        if self._parent is not None:
            self.dialog.transient(self._parent)
        self.dialog.protocol("WM_DELETE_WINDOW", self._on_escape)

        self._build(message, kind)
        self._bind_keys()
        _center_modal_window(self.dialog, self._parent)

        try:
            self.dialog.lift()
            self.dialog.grab_set()
        except tk.TclError:
            pass
        if self._buttons:
            self._buttons[self._default_index].focus_set()

    def _build(self, message: str, kind: str) -> None:
        family = resolve_font_family()
        container = ttk.Frame(self.dialog, padding=(20, 18, 20, 16))
        container.pack(fill=tk.BOTH, expand=True)

        body = ttk.Frame(container)
        body.pack(fill=tk.BOTH, expand=True)

        symbol, fg, bg = _DIALOG_BADGES.get(kind, _DIALOG_BADGES['info'])
        badge = tk.Label(
            body,
            text=symbol,
            width=2,
            height=1,
            bg=bg,
            fg=fg,
            font=(family, -15, 'bold'),
            padx=4,
            pady=2,
        )
        badge.pack(side=tk.LEFT, anchor=tk.N, padx=(0, 14), pady=(2, 0))

        msg_label = ttk.Label(
            body,
            text=str(message),
            justify=tk.LEFT,
            wraplength=380,
        )
        msg_label.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        footer = ttk.Frame(container)
        footer.pack(fill=tk.X, pady=(18, 0))

        btn_holder = ttk.Frame(footer)
        btn_holder.pack(side=tk.RIGHT)
        for index, (label, value, style_name) in enumerate(self._button_specs):
            btn = ttk.Button(
                btn_holder,
                text=label,
                style=style_name,
                width=max(6, len(label) + 2),
                command=lambda val=value: self._choose(val),
            )
            btn.pack(side=tk.LEFT, padx=(8 if index > 0 else 0, 0))
            self._buttons.append(btn)
            self._values.append(value)

    def _bind_keys(self) -> None:
        self.dialog.bind('<Escape>', lambda e: self._on_escape())
        self.dialog.bind('<Return>', self._on_return)
        self.dialog.bind('<Left>', lambda e: self._move_focus(-1))
        self.dialog.bind('<Right>', lambda e: self._move_focus(1))

    def _move_focus(self, delta: int) -> str:
        if not self._buttons:
            return 'break'
        focused = self.dialog.focus_get()
        current = self._buttons.index(focused) if focused in self._buttons else self._default_index
        self._buttons[(current + delta) % len(self._buttons)].focus_set()
        return 'break'

    def _on_return(self, _event=None) -> str:
        focused = self.dialog.focus_get()
        if focused in self._buttons:
            idx = self._buttons.index(focused)
            self._choose(self._values[idx])
        elif self._values:
            self._choose(self._values[self._default_index])
        return 'break'

    def _on_escape(self) -> None:
        self._choose(self._escape_value)

    def _choose(self, value: Any) -> None:
        self.result = value
        try:
            self.dialog.destroy()
        except tk.TclError:
            pass
        self._restore_grab()

    def _restore_grab(self) -> None:
        if self._prev_grab is not None:
            try:
                if self._prev_grab.winfo_exists():
                    self._prev_grab.grab_set()
            except tk.TclError:
                pass

    def show(self) -> Any:
        """阻塞等待用户选择并返回结果。"""
        self.dialog.wait_window()
        return self.result


class ChineseStringDialog:
    """中文单行输入对话框，替代英文 OK/Cancel 的 simpledialog.askstring。"""

    def __init__(
        self,
        parent,
        title: str,
        prompt: str,
        initialvalue: str = "",
    ):
        self.result: Optional[str] = None
        self._parent = _resolve_dialog_parent(parent)
        self._prev_grab = None
        if self._parent is not None:
            try:
                self._prev_grab = self._parent.grab_current()
            except tk.TclError:
                self._prev_grab = None

        self.dialog = tk.Toplevel(self._parent)
        self.dialog.title(title)
        self.dialog.configure(bg=COLORS['surface'])
        self.dialog.resizable(False, False)
        if self._parent is not None:
            self.dialog.transient(self._parent)
        self.dialog.protocol("WM_DELETE_WINDOW", self._cancel)

        container = ttk.Frame(self.dialog, padding=(20, 18, 20, 16))
        container.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            container,
            text=prompt,
            justify=tk.LEFT,
            wraplength=380,
        ).pack(anchor=tk.W, pady=(0, 10))

        self.value_var = tk.StringVar(value=str(initialvalue or ""))
        self.entry = ttk.Entry(container, textvariable=self.value_var, width=32)
        self.entry.pack(fill=tk.X, pady=(0, 16))

        footer = ttk.Frame(container)
        footer.pack(fill=tk.X)
        self.btn_ok = ttk.Button(
            footer,
            text="确定",
            style="Primary.TButton",
            width=8,
            command=self._confirm,
        )
        self.btn_ok.pack(side=tk.RIGHT, padx=(8, 0))
        self.btn_cancel = ttk.Button(
            footer,
            text="取消",
            style="Secondary.TButton",
            width=8,
            command=self._cancel,
        )
        self.btn_cancel.pack(side=tk.RIGHT)

        self.dialog.bind('<Return>', lambda e: self._confirm())
        self.dialog.bind('<Escape>', lambda e: self._cancel())

        _center_modal_window(self.dialog, self._parent, min_w=380, min_h=150)
        try:
            self.dialog.lift()
            self.dialog.grab_set()
        except tk.TclError:
            pass
        self.entry.focus_set()
        self.entry.select_range(0, tk.END)
        self.entry.icursor(tk.END)

    def _confirm(self) -> None:
        self.result = self.value_var.get()
        self._close()

    def _cancel(self) -> None:
        self.result = None
        self._close()

    def _close(self) -> None:
        try:
            self.dialog.destroy()
        except tk.TclError:
            pass
        if self._prev_grab is not None:
            try:
                if self._prev_grab.winfo_exists():
                    self._prev_grab.grab_set()
            except tk.TclError:
                pass

    def show(self) -> Optional[str]:
        self.dialog.wait_window()
        return self.result


class _LocalizedMessageBox:
    """兼容 tkinter.messagebox 签名的中文消息弹窗门面。"""

    def showinfo(self, title: str = "提示", message: str = "", **options) -> str:
        dialog = ChineseMessageDialog(
            options.get('parent'),
            title,
            message,
            [("确定", "ok", "Primary.TButton")],
            kind='info',
            default_index=0,
            escape_value="ok",
        )
        return dialog.show()

    def showwarning(self, title: str = "警告", message: str = "", **options) -> str:
        dialog = ChineseMessageDialog(
            options.get('parent'),
            title,
            message,
            [("确定", "ok", "Primary.TButton")],
            kind='warning',
            default_index=0,
            escape_value="ok",
        )
        return dialog.show()

    def showerror(self, title: str = "错误", message: str = "", **options) -> str:
        dialog = ChineseMessageDialog(
            options.get('parent'),
            title,
            message,
            [("确定", "ok", "Primary.TButton")],
            kind='error',
            default_index=0,
            escape_value="ok",
        )
        return dialog.show()

    def askyesno(self, title: str = "确认", message: str = "", **options) -> bool:
        default_index = 1 if options.get('default') == 'no' else 0
        dialog = ChineseMessageDialog(
            options.get('parent'),
            title,
            message,
            [("是", True, "Primary.TButton"), ("否", False, "Secondary.TButton")],
            kind='question',
            default_index=default_index,
            escape_value=False,
        )
        return bool(dialog.show())

    def askyesnocancel(
        self, title: str = "确认", message: str = "", **options
    ) -> Optional[bool]:
        default_map = {'yes': 0, 'no': 1, 'cancel': 2}
        default_index = default_map.get(options.get('default'), 0)
        dialog = ChineseMessageDialog(
            options.get('parent'),
            title,
            message,
            [
                ("是", True, "Primary.TButton"),
                ("否", False, "Secondary.TButton"),
                ("取消", None, "Secondary.TButton"),
            ],
            kind='question',
            default_index=default_index,
            escape_value=None,
        )
        return dialog.show()


class _LocalizedSimpleDialog:
    """兼容 tkinter.simpledialog.askstring 签名的中文输入弹窗门面。"""

    def askstring(
        self, title: str, prompt: str, *, initialvalue: str = "", parent=None, **_options
    ) -> Optional[str]:
        dialog = ChineseStringDialog(parent, title, prompt, initialvalue=initialvalue)
        return dialog.show()


cn_messagebox = _LocalizedMessageBox()
cn_simpledialog = _LocalizedSimpleDialog()
