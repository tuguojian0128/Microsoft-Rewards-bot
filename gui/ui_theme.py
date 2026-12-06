# -*- coding: utf-8 -*-
"""MRS助手 的统一视觉规范。

改这里一处就能改全局：文件里内嵌一套浅色配色，启动时把它覆盖到
customtkinter 的 ThemeManager 内存字典里（不额外依赖主题 json 文件，
所以 PyInstaller 打包不用加 datas）。

设计原则：
  1. 大面积用近白的冷灰，卡片纯白 + 细边框，告别 CTk 默认的 gray86 灰底
  2. 文字分三级（主 / 次 / 弱），不再到处写 'gray50'
  3. 蓝色只用在「选中 / 主操作」，选中态靠底色 + 边框双重提示
  4. 圆角统一 8~12，间距统一 4 的倍数
"""

from __future__ import annotations

from typing import Dict, Optional

import customtkinter as ctk
from customtkinter.windows.widgets.theme import ThemeManager

C: Dict[str, str] = {
    'window': '#F4F6FA',          # 窗口底
    'surface': '#FFFFFF',          # 卡片 / 面板
    'surface2': '#F1F4F9',         # 次级填充（未选中分段、输入框底）
    'border': '#E3E9F1',           # 细边框
    'border_strong': '#C9D3E0',    # 输入控件边框
    'ink': '#1B2733',              # 主文字
    'ink2': '#33445C',             # 次文字
    'muted': '#6B7A8D',            # 说明文字
    'faint': '#9AA7B8',            # 弱化文字
    'accent': '#2F6FED',           # 品牌蓝
    'accent_hover': '#245BC7',
    'accent_soft': '#F2F7FF',      # 选中卡片底
    'accent_border': '#D5E4FF',
    'success': '#1E8449',
    'success_hover': '#186A3B',
    'danger': '#C0392B',
    'danger_hover': '#96281B',
    'warn': '#B9770E',
    'pink': '#E0507A',
}


def _l(light: str, dark: Optional[str] = None) -> list:
    """主题字典里的颜色都是 [light, dark] 两元组。"""
    return [light, dark or light]


def apply() -> None:
    """加载内置主题后原地覆盖配色，必须在创建任何控件之前调用。"""
    ctk.set_appearance_mode('light')
    ctk.set_default_color_theme('blue')  # 先拿到完整的字段结构
    t = ThemeManager.theme

    def patch(widget: str, **props) -> None:
        if widget in t:
            t[widget].update(props)

    patch('CTk', fg_color=_l(C['window'], '#161B22'))
    patch('CTkToplevel', fg_color=_l(C['window'], '#161B22'))
    patch(
        'CTkFrame',
        corner_radius=10,
        fg_color=_l(C['surface'], '#20262F'),
        top_fg_color=_l(C['surface'], '#20262F'),
        border_color=_l(C['border'], '#333B45'),
    )
    patch(
        'CTkButton',
        corner_radius=8,
        fg_color=_l(C['accent'], '#1F6AA5'),
        hover_color=_l(C['accent_hover'], '#144870'),
        border_color=_l(C['border'], '#565B5E'),
        text_color=_l('#FFFFFF'),
        text_color_disabled=_l('#B9C4D3', 'gray60'),
    )
    patch('CTkLabel', text_color=_l(C['ink'], '#DCE4EE'), border_color=_l(C['border'], '#333B45'))
    patch(
        'CTkEntry',
        corner_radius=8,
        border_width=1,
        fg_color=_l(C['surface'], '#343638'),
        border_color=_l(C['border_strong'], '#565B5E'),
        text_color=_l(C['ink'], '#DCE4EE'),
        placeholder_text_color=_l(C['faint'], 'gray62'),
    )
    patch(
        'CTkComboBox',
        corner_radius=8,
        border_width=1,
        fg_color=_l(C['surface'], '#343638'),
        border_color=_l(C['border_strong'], '#565B5E'),
        button_color=_l(C['surface2'], '#565B5E'),
        button_hover_color=_l(C['border'], '#7A848D'),
        text_color=_l(C['ink'], '#DCE4EE'),
    )
    patch('CTkOptionMenu',
          corner_radius=8,
          fg_color=_l(C['surface'], '#343638'),
          button_color=_l(C['surface2'], '#565B5E'),
          text_color=_l(C['ink'], '#DCE4EE'))
    patch(
        'CTkCheckBox',
        corner_radius=5,
        border_width=2,
        fg_color=_l(C['accent'], '#1F6AA5'),
        border_color=_l(C['border_strong'], '#949A9F'),
        hover_color=_l(C['accent_hover'], '#144870'),
        checkmark_color=_l('#FFFFFF', 'gray90'),
        text_color=_l(C['ink'], '#DCE4EE'),
        text_color_disabled=_l(C['faint'], 'gray45'),
    )
    patch(
        'CTkSwitch',
        fg_color=_l(C['border_strong'], '#4A4D50'),
        progress_color=_l(C['accent'], '#1F6AA5'),
        button_color=_l(C['surface'], '#D5D9DE'),
        button_hover_color=_l(C['surface2'], 'gray100'),
        text_color=_l(C['ink'], '#DCE4EE'),
    )
    patch(
        'CTkSegmentedButton',
        corner_radius=8,
        border_width=0,
        fg_color=_l(C['surface2'], 'gray29'),
        selected_color=_l(C['accent'], '#1F6AA5'),
        selected_hover_color=_l(C['accent_hover'], '#144870'),
        unselected_color=_l(C['surface2'], 'gray29'),
        unselected_hover_color=_l(C['border'], 'gray41'),
        text_color=_l(C['ink2'], '#DCE4EE'),
        text_color_disabled=_l(C['faint'], 'gray60'),
    )
    patch('CTkScrollableFrame', label_fg_color=_l(C['surface'], 'gray23'))
    patch(
        'CTkScrollbar',
        fg_color=_l(C['surface'], 'gray23'),
        button_color=_l(C['border_strong'], 'gray60'),
        button_hover_color=_l(C['faint'], 'gray70'),
    )
    patch(
        'CTkTextbox',
        corner_radius=8,
        border_width=1,
        fg_color=_l(C['surface'], 'gray17'),
        border_color=_l(C['border'], '#333B45'),
        text_color=_l(C['ink'], '#DCE4EE'),
    )
    patch('CTkProgressBar', fg_color=_l(C['surface2'], 'gray29'),
          progress_color=_l(C['accent'], '#1F6AA5'),
          border_color=_l(C['border'], '#333B45'))
    patch('CTkSlider', fg_color=_l(C['surface2'], 'gray29'),
          progress_color=_l(C['accent'], '#1F6AA5'),
          button_color=_l(C['accent'], '#1F6AA5'),
          button_hover_color=_l(C['accent_hover'], '#144870'))
    patch('DropdownMenu', fg_color=_l(C['surface'], 'gray29'),
          hover_color=_l(C['accent_soft'], 'gray41'),
          text_color=_l(C['ink'], '#DCE4EE'))


def style_segmented(seg, selected: str) -> None:
    """分段按钮选中/未选文字分色。

    CTk 的 CTkSegmentedButton 只给所有按钮一个 text_color，切换时又只改底色，
    所以这里手动给每个按钮设字色，并在每次切换后重新调用。
    """
    if seg is None:
        return
    buttons = getattr(seg, '_buttons_dict', None)
    if not buttons:
        return
    for value, btn in buttons.items():
        on = value == selected
        try:
            btn.configure(
                fg_color=C['accent'] if on else C['surface2'],
                hover_color=C['accent_hover'] if on else C['border'],
                text_color='#FFFFFF' if on else C['ink2'],
            )
        except Exception:  # noqa: BLE001 - 控件刚创建还没画完时忽略
            pass


def hairline(parent, **pack_kw):
    """1px 分隔线。"""
    line = ctk.CTkFrame(parent, height=1, corner_radius=0, fg_color=C['border'])
    line.pack(fill='x', **pack_kw)
    return line


def secondary_button(parent, text: str, command, **kw):
    """描边式次要按钮，替代默认灰底按钮。"""
    font = kw.pop('font', None)
    opts = {'font': font} if font is not None else {}
    return ctk.CTkButton(
        parent,
        text=text,
        fg_color='transparent',
        hover_color=C['surface2'],
        border_width=1,
        border_color=C['border_strong'],
        text_color=C['ink2'],
        corner_radius=8,
        command=command,
        **opts,
        **kw,
    )
