# -*- coding: utf-8 -*-
"""Account table with shared column geometry and the same styling on both platforms."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, Dict, List, Optional

import customtkinter as ctk


class AccountTable(ctk.CTkFrame):
    COLUMNS = (('邮箱', 42), ('凭据', 20), ('区域', 10), ('代理', 28))
    ROW_HEIGHT = 48
    HEADER_HEIGHT = 40

    def __init__(self, master, *, colors: Dict[str, str], font, heading_font, small_font,
                 on_select: Callable[[int], None], on_edit: Callable[[], None]):
        super().__init__(master, fg_color=colors['surface'], border_color=colors['border_strong'],
                         border_width=1, corner_radius=8)
        self.colors = colors
        self.font = font
        self.heading_font = heading_font
        self.small_font = small_font
        self.on_select = on_select
        self.on_edit = on_edit
        self.accounts: List[Dict] = []
        self.selected_slot: Optional[int] = None
        self.column_edges: List[int] = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        options = dict(highlightthickness=0, bd=0, background=colors['surface'])
        self.header = tk.Canvas(self, **options)
        self.header.grid(row=0, column=0, sticky='ew', padx=1, pady=(1, 0))
        self.body = tk.Canvas(self, takefocus=True, yscrollincrement=24, **options)
        self.body.grid(row=1, column=0, sticky='nsew', padx=1)
        self.scrollbar = ctk.CTkScrollbar(self, command=self.body.yview,
                                         fg_color=colors['surface'],
                                         button_color=colors['border_strong'])
        self.scrollbar.grid(row=1, column=1, sticky='ns', padx=(0, 1))
        self.body.configure(yscrollcommand=self.scrollbar.set)
        self.footer = ctk.CTkLabel(self, text='', height=28, anchor='w',
                                  font=small_font, text_color=colors['muted'])
        self.footer.grid(row=2, column=0, columnspan=2, sticky='ew', padx=12, pady=(2, 3))
        self.header.bind('<Configure>', lambda _event: self._draw_table())
        self.body.bind('<Configure>', lambda _event: self._draw_table())
        self.body.bind('<Button-1>', self._click)
        self.body.bind('<Double-Button-1>', self._double_click)
        self.body.bind('<MouseWheel>', self._wheel)
        self.body.bind('<Button-4>', lambda _event: self._scroll(-1))
        self.body.bind('<Button-5>', lambda _event: self._scroll(1))
        self.body.bind('<Up>', lambda _event: self._move(-1))
        self.body.bind('<Down>', lambda _event: self._move(1))
        self.body.bind('<Return>', lambda _event: self._edit_selected())

    def _set_scaling(self, new_widget_scaling, new_window_scaling):
        super()._set_scaling(new_widget_scaling, new_window_scaling)
        if hasattr(self, 'header'):
            self.after_idle(self._draw_table)

    def set_accounts(self, accounts: List[Dict], selected_slot: Optional[int]) -> None:
        self.accounts = accounts
        self.selected_slot = selected_slot
        self._draw_table()

    def select(self, slot: Optional[int]) -> None:
        self.selected_slot = slot
        self._draw_table()

    def _fit_text(self, text: str, width: int, font) -> str:
        if font.measure(text) <= width:
            return text
        start, end = 0, len(text)
        while start < end:
            middle = (start + end + 1) // 2
            if font.measure(text[:middle] + '…') <= width:
                start = middle
            else:
                end = middle - 1
        return text[:start] + '…'

    @staticmethod
    def _values(account: Dict) -> List[str]:
        credentials = ['密码' if account['has_password'] else '免密']
        if account['has_totp']:
            credentials.append('TOTP')
        if account['has_recovery_email']:
            credentials.append('恢复邮箱')
        port = str(account.get('proxy_port') or '0')
        proxy = '本地直连'
        if account.get('proxy_url') and port not in ('', '0'):
            proxy = '%s:%s' % (account['proxy_url'], port)
        return [account['email'], ' / '.join(credentials), account['geo_locale'], proxy]

    def _draw_table(self) -> None:
        scale = self._get_widget_scaling()
        body_font = self._apply_font_scaling(self.font)
        heading_font = self._apply_font_scaling(self.heading_font)
        measure_font = tkfont.Font(root=self, font=body_font)
        header_height = round(self.HEADER_HEIGHT * scale)
        row_height = round(self.ROW_HEIGHT * scale)
        self.header.configure(height=header_height)
        width = self.body.winfo_width()
        if width <= 1:
            return
        padding = round(14 * scale)
        self.column_edges = [0]
        for _label, weight in self.COLUMNS:
            self.column_edges.append(self.column_edges[-1] + weight)
        self.column_edges = [round(width * weight / 100) for weight in self.column_edges]
        self.header.delete('all')
        self.body.delete('all')
        self.header.create_rectangle(0, 0, width, header_height,
                                     fill=self.colors['surface2'], outline='')
        for index, (label, _weight) in enumerate(self.COLUMNS):
            left, right = self.column_edges[index:index + 2]
            center = index == 2
            self.header.create_text((left + right) / 2 if center else left + padding,
                                     header_height / 2, text=label,
                                     anchor='center' if center else 'w', font=heading_font,
                                     fill=self.colors['ink2'])
        self.header.create_line(0, header_height - 1, width, header_height - 1,
                                fill=self.colors['border_strong'])

        height = max(len(self.accounts) * row_height, self.body.winfo_height())
        for index, account in enumerate(self.accounts):
            top = index * row_height
            selected = account['slot'] == self.selected_slot
            fill = self.colors['accent_soft'] if selected else (
                self.colors['surface'] if index % 2 == 0 else self.colors['surface2'])
            self.body.create_rectangle(0, top, width, top + row_height, fill=fill, outline='')
            if selected:
                self.body.create_rectangle(0, top, round(3 * scale), top + row_height,
                                           fill=self.colors['accent'], outline='')
            for column, text in enumerate(self._values(account)):
                left, right = self.column_edges[column:column + 2]
                center = column == 2
                self.body.create_text((left + right) / 2 if center else left + padding,
                                       top + row_height / 2,
                                       text=self._fit_text(str(text), max(0, right - left - 2 * padding), measure_font),
                                       font=body_font, anchor='center' if center else 'w',
                                       fill=self.colors['accent'] if selected else self.colors['ink'])
            self.body.create_line(0, top + row_height - 1, width, top + row_height - 1,
                                   fill=self.colors['border'])
        for edge in self.column_edges[1:-1]:
            self.header.create_line(edge, 0, edge, header_height, fill=self.colors['border'])
            self.body.create_line(edge, 0, edge, height, fill=self.colors['border'])
        # Canvas 内容不能盖住表格外框，两侧边线贯穿表头与空白行区域。
        for edge in (0, width - 1):
            self.header.create_line(edge, 0, edge, header_height,
                                     fill=self.colors['border_strong'])
            self.body.create_line(edge, 0, edge, height,
                                   fill=self.colors['border_strong'])
        if not self.accounts:
            self.body.create_text(width / 2, round(64 * scale), text='暂无账号，点击上方「+ 新增账号」添加',
                                   font=body_font, fill=self.colors['muted'])
        self.body.configure(scrollregion=(0, 0, width, height))
        if len(self.accounts) * row_height > self.body.winfo_height():
            self.scrollbar.grid()
        else:
            self.scrollbar.grid_remove()
        self.footer.configure(text='共 %d 个账号    双击账号可编辑' % len(self.accounts))

    def _click(self, event) -> None:
        row = int(self.body.canvasy(event.y) // round(self.ROW_HEIGHT * self._get_widget_scaling()))
        if 0 <= row < len(self.accounts):
            self.body.focus_set()
            self.on_select(self.accounts[row]['slot'])

    def _double_click(self, event) -> None:
        row = int(self.body.canvasy(event.y) // round(self.ROW_HEIGHT * self._get_widget_scaling()))
        if 0 <= row < len(self.accounts):
            self.on_select(self.accounts[row]['slot'])
            self.on_edit()

    def _edit_selected(self):
        if self.selected_slot is not None:
            self.on_edit()
        return 'break'

    def _move(self, amount: int):
        if self.accounts:
            current = next((i for i, account in enumerate(self.accounts)
                            if account['slot'] == self.selected_slot), -1)
            index = min(max(current + amount, 0), len(self.accounts) - 1)
            self.on_select(self.accounts[index]['slot'])
            row_height = round(self.ROW_HEIGHT * self._get_widget_scaling())
            top = index * row_height
            view_top = self.body.canvasy(0)
            if top < view_top or top + row_height > view_top + self.body.winfo_height():
                total = max(len(self.accounts) * row_height, 1)
                self.body.yview_moveto(max(0, top - row_height) / total)
        return 'break'

    def _scroll(self, steps: int):
        self.body.yview_scroll(steps, 'units')
        return 'break'

    def _wheel(self, event):
        delta = event.delta
        steps = -int(delta / 120) if abs(delta) >= 120 else -int(delta)
        return self._scroll(steps)
