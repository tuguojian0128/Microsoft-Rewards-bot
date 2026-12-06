# -*- coding: utf-8 -*-
"""Microsoft Rewards 助手 - 桌面配置与运行面板 (Plan B)

A customtkinter shell around the existing Node backend. It edits `.env`
(accounts) and `config.json` (task settings) directly, so no Control API
daemon has to be running, and it can launch `node dist/index.js` itself.

Run with:  python gui/app.py
"""

from __future__ import annotations

import os
import queue
import re
import sys
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox
from typing import Dict, List, Optional

import customtkinter as ctk

if not getattr(sys, 'frozen', False):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import authorization_utils  # noqa: E402
import autostart  # noqa: E402
import browser_guard  # noqa: E402
import config_store as cs  # noqa: E402
import env_store  # noqa: E402
import platform_compat as pc  # noqa: E402
import poweroff  # noqa: E402
import ui_theme  # noqa: E402
import user_data  # noqa: E402
from client_version import APP_NAME, APP_VERSION  # noqa: E402
from runner import BotRunner, classify, detect_node, detect_system_chrome, missing_chromium_hint  # noqa: E402


def _resolve_paths() -> tuple:
    """返回 (GUI 源码目录, 程序安装目录)。

    打包后 install_root 会自己处理 .app 的 Resources 跳转，见 platform_compat。
    """
    root = pc.install_root()
    gui_dir = os.path.join(root, 'gui')
    if not os.path.isdir(gui_dir):
        gui_dir = os.path.dirname(os.path.abspath(__file__))
    return gui_dir, root


GUI_DIR, ROOT = _resolve_paths()

# 账号与配置放在用户数据目录，不跟安装目录走 —— 换版本不用重输密码。
# node 后端以该目录为 cwd 启动，因此它读到的 .env / config.json / sessions
# 与这里完全一致（Load.ts 优先查 cwd，SessionStore 按 cwd 解析 sessionPath）。
DATA_ROOT = user_data.ensure_data_root()
ENV_PATH = os.path.join(DATA_ROOT, '.env')
CONFIG_PATH = os.path.join(DATA_ROOT, 'config.json')
CONFIG_EXAMPLE = os.path.join(ROOT, 'config.example.json')
ENTRY_JS = os.path.join(ROOT, 'dist', 'index.js')

# 老用户升级：安装目录里若有旧数据，复制到用户数据目录
try:
    user_data.migrate_from_app_root()
    user_data.ensure_env_template()
except Exception:  # noqa: BLE001 - 迁移失败不该挡住启动
    pass


def _ensure_config_seed() -> None:
    """数据目录里没有 config.json 时，从随包的 config.example.json 落一份。

    node 后端以数据目录为 cwd 启动，Load.ts 找不到 config.json 会直接抛错退出，
    所以这一步必须在用户点「开始」之前完成。
    """
    if os.path.exists(CONFIG_PATH):
        return
    try:
        cs.save(CONFIG_PATH, cs.load(CONFIG_PATH, CONFIG_EXAMPLE))
    except Exception:  # noqa: BLE001
        pass


_ensure_config_seed()

EMAIL_RE = re.compile(r'^[\w.+-]+@[\w-]+\.[\w.-]+$')

SCOPE_ALL = '全部账号'

GEO_CHOICES = ['CN', 'auto', 'US', 'HK', 'TW', 'JP', 'GB', 'DE', 'FR', 'NL', 'SG', 'AU', 'CA']
LANG_CHOICES = ['zh-CN', 'en', 'en-US', 'en-GB', 'zh-TW', 'ja', 'ko', 'de', 'fr', 'nl', 'pt-BR']

# 统一视觉规范，所有颜色都从这里取，不再散落 'gray50' / PANEL
ui_theme.apply()
ACCENT = ui_theme.C['accent']
DANGER = ui_theme.C['danger']
INK = ui_theme.C['ink']
INK2 = ui_theme.C['ink2']
MUTED = ui_theme.C['muted']
SURFACE = ui_theme.C['surface']
SURFACE2 = ui_theme.C['surface2']
BORDER = ui_theme.C['border']
PANEL = ui_theme.C['surface2']
SELECT = ui_theme.C['accent_soft']
SUCCESS = ui_theme.C['success']
SUCCESS_HOVER = ui_theme.C['success_hover']
DANGER_HOVER = ui_theme.C['danger_hover']

# 链接参数
# UPSTREAM_URL = 'https://github.com/TheNetsky/Microsoft-Rewards-Script'
HELP_URL = 'https://qm.qq.com/q/DjWIh6HLMW'

# CTkFont needs a live Tk root, so these are built right after App() exists.
FONT: Optional[ctk.CTkFont] = None
FONT_BOLD: Optional[ctk.CTkFont] = None
FONT_TITLE: Optional[ctk.CTkFont] = None
FONT_H2: Optional[ctk.CTkFont] = None
FONT_SMALL: Optional[ctk.CTkFont] = None
FONT_MONO: Optional[ctk.CTkFont] = None


def _init_fonts() -> None:
    global FONT, FONT_BOLD, FONT_TITLE, FONT_H2, FONT_SMALL, FONT_MONO
    if FONT is not None:
        return
    family = pc.ui_font_family()
    mono = pc.mono_font_family()
    FONT = ctk.CTkFont(family=family, size=14)
    FONT_BOLD = ctk.CTkFont(family=family, size=14, weight='bold')
    FONT_TITLE = ctk.CTkFont(family=family, size=19, weight='bold')
    FONT_H2 = ctk.CTkFont(family=family, size=15, weight='bold')
    FONT_SMALL = ctk.CTkFont(family=family, size=12)
    FONT_MONO = ctk.CTkFont(family=mono, size=12)


def _build_time() -> str:
    """构建时间：打包后取可执行文件的修改时间，源码运行时取 app.py 的修改时间。"""
    try:
        target = sys.executable if getattr(sys, 'frozen', False) else os.path.abspath(__file__)
        return time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(target)))
    except Exception:  # noqa: BLE001
        return '未知'


def _platform_label() -> str:
    """关于页上显示的平台串。"""
    if pc.IS_WINDOWS:
        return 'Windows 10/11 64 位'
    if pc.IS_MACOS:
        import platform as _pf

        machine = _pf.machine()
        arch = 'Apple 芯片' if machine == 'arm64' else 'Intel'
        ver = _pf.mac_ver()[0] or ''
        return f'macOS {ver}（{arch}）'.strip()
    return pc.PLATFORM


class App(ctk.CTk):
    def __init__(self) -> None:
        if pc.load_ui_fonts():
            ctk.ThemeManager.theme['CTkFont']['family'] = pc.ui_font_family()
        super().__init__()
        _init_fonts()
        self.title(APP_NAME)
        self.geometry('1120x880')
        self.minsize(1000, 720)
        self.configure(fg_color=ui_theme.C['window'])

        pc.apply_dpi_awareness()
        self._tray = None
        # 手动点「停止」不算「跑完」，不触发关机
        self._stopped_by_user = False

        self.config_data: Dict = cs.load(CONFIG_PATH, CONFIG_EXAMPLE)
        self.accounts: List[Dict] = []
        self.selected_slot: Optional[int] = None
        self._row_frames: Dict[int, ctk.CTkFrame] = {}
        self.log_queue: 'queue.Queue[str]' = queue.Queue()
        self.runner = BotRunner()
        self.runner.on_line = lambda line: self.log_queue.put(line)
        self.runner.on_exit = lambda code: self.log_queue.put(f'__EXIT__{code}')

        # 更新检查状态

        self._build_layout()
        self.reload_accounts()
        self._load_tasks_into_ui()
        self._refresh_run_controls()
        self.after(120, self._drain_logs)
        # 启动后稍等界面画完再查版本，避免和首屏渲染抢资源

        if os.environ.get('MRS_LICENSE_PREVIEW') == '1':
            self.after(300, lambda: authorization_utils.prompt_license(self))

        self.protocol('WM_DELETE_WINDOW', self._on_close)

    # ---------------------------------------------------------------- layout
    def _build_layout(self) -> None:
        self.configure(fg_color=ui_theme.C['window'])

        header = ctk.CTkFrame(self, fg_color='transparent')
        header.pack(fill='x', padx=22, pady=(16, 10))

        left = ctk.CTkFrame(header, fg_color='transparent')
        left.pack(side='left')
        ctk.CTkLabel(left, text=APP_NAME, font=FONT_TITLE, text_color=INK).pack(side='left')
        ver = ctk.CTkFrame(left, fg_color=SELECT, corner_radius=10)
        ver.pack(side='left', padx=(10, 0))
        ctk.CTkLabel(ver, text=f'v{APP_VERSION}', font=FONT_SMALL,
                     text_color=ACCENT).pack(padx=9, pady=2)
        ctk.CTkLabel(header, text=f'{_platform_label()}  ·  本地控制面板',
                     font=FONT_SMALL, text_color=MUTED).pack(side='right', pady=(6, 0))
        ui_theme.hairline(self, padx=22, pady=(0, 2))

        self.tabs = ctk.CTkTabview(
            self,
            anchor='w',
            fg_color=SURFACE,
            border_width=1,
            border_color=BORDER,
            corner_radius=12,
            segmented_button_fg_color=SURFACE2,
            segmented_button_selected_color=ACCENT,
            segmented_button_selected_hover_color=ui_theme.C['accent_hover'],
            segmented_button_unselected_color=SURFACE2,
            segmented_button_unselected_hover_color=BORDER,
            text_color=INK2,
            command=self._on_tab_changed,
        )
        self.tabs.pack(fill='both', expand=True, padx=18, pady=(10, 8))
        for name in ('账号管理', '任务设置', '运行', '关于'):
            self.tabs.add(name)
        # 演示 / 排障用：MRS_TAB=任务设置 可让窗口直接停在指定页
        wanted = os.environ.get('MRS_TAB', '').strip()
        if wanted in ('账号管理', '任务设置', '运行', '关于'):
            self.tabs.set(wanted)
            self._on_tab_changed()
        seg = getattr(self.tabs, '_segmented_button', None)
        if seg is not None:
            seg.configure(font=FONT_BOLD, height=32)
            ui_theme.style_segmented(seg, self.tabs.get())
            self.join_group_button = ctk.CTkButton(
                self.tabs, text='加入群聊', width=104, height=28,
                font=FONT_BOLD, corner_radius=8,
                command=lambda: self._open_download(HELP_URL),
            )

            def position_group_button(_event=None):
                scale = self.tabs._get_widget_scaling()
                self.join_group_button.place(
                    x=(seg.winfo_x() + seg.winfo_width()) / scale + 8,
                    y=(seg.winfo_y() + seg.winfo_height() / 2) / scale,
                    anchor='w',
                )
                self.join_group_button.lift()

            tk.Misc.bind(seg, '<Configure>', position_group_button, add='+')
            self.after_idle(position_group_button)

        self._build_accounts_tab()
        self._build_tasks_tab()
        self._build_run_tab()
        self._build_about_tab()

        self.status = ctk.CTkLabel(self, text='就绪', font=FONT_SMALL,
                                   text_color=MUTED, anchor='w')
        self.status.pack(fill='x', padx=22, pady=(0, 12))

    def _on_tab_changed(self) -> None:
        """标签切换后重刷分段按钮的字色（选中白字 / 未选深字）。"""
        ui_theme.style_segmented(getattr(self.tabs, '_segmented_button', None), self.tabs.get())

    def _set_status(self, text: str, color: str = MUTED) -> None:
        self.status.configure(text=text, text_color=color)

    # --------------------------------------------------------------- tab 1
    def _build_accounts_tab(self) -> None:
        frame = self.tabs.tab('账号管理')

        bar = ctk.CTkFrame(frame, fg_color='transparent')
        bar.pack(fill='x', padx=14, pady=(12, 8))
        for text, width, cmd, color in (
            ('+ 新增账号', 110, self._add_account, ACCENT),
            ('编辑', 80, self._edit_account, None),
            ('删除', 80, self._delete_account, DANGER),
            ('刷新', 80, self.reload_accounts, None),
        ):
            kwargs = {'fg_color': color, 'hover_color': color} if color else {}
            ctk.CTkButton(bar, text=text, width=width, font=FONT, command=cmd, **kwargs).pack(
                side='left', padx=(0, 8)
            )
        ctk.CTkLabel(
            bar,
            text='凭据保存在 .env，列表不显示密码',
            font=FONT_SMALL,
            text_color=MUTED,
        ).pack(side='right')

        head = ctk.CTkFrame(frame, fg_color='transparent')
        head.pack(fill='x', padx=14)
        for label, width in (('邮箱', 320), ('区域', 70), ('语言', 90), ('代理', 190), ('凭据', 150)):
            ctk.CTkLabel(head, text=label, width=width, anchor='w', font=FONT_SMALL,
                         text_color=MUTED).pack(side='left')

        self.acc_list = ctk.CTkScrollableFrame(frame, label_text='已配置账号', label_font=FONT)
        self.acc_list.pack(fill='both', expand=True, padx=14, pady=(2, 14))

    def reload_accounts(self) -> None:
        try:
            self.accounts = env_store.list_accounts(ENV_PATH)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror('读取失败', f'无法解析 .env：\n{exc}')
            self.accounts = []
        if self.selected_slot not in {item['slot'] for item in self.accounts}:
            self.selected_slot = None
        self._render_accounts()
        self._refresh_scope_options()
        self._refresh_run_controls()

    def _render_accounts(self) -> None:
        for child in self.acc_list.winfo_children():
            child.destroy()
        self._row_frames.clear()

        if not self.accounts:
            ctk.CTkLabel(
                self.acc_list,
                text='还没有配置账号。点击「+ 新增账号」开始，写入后会在 .env 生成 ACCOUNT_N_* 字段。',
                font=FONT,
                text_color=MUTED,
                wraplength=760,
                justify='left',
            ).pack(anchor='w', padx=10, pady=24)
            return

        for acc in self.accounts:
            row = ctk.CTkFrame(self.acc_list, corner_radius=6, height=34)
            row.pack(fill='x', pady=3)
            row.pack_propagate(False)
            self._row_frames[acc['slot']] = row

            creds = []
            creds.append('密码' if acc['has_password'] else '免密')
            if acc['has_totp']:
                creds.append('TOTP')
            if acc['has_recovery_email']:
                creds.append('恢复邮箱')

            proxy = acc['proxy_url'] or '—'
            if acc['proxy_url'] and acc['proxy_port']:
                proxy = f"{acc['proxy_url']}:{acc['proxy_port']}"

            for text, width in (
                (acc['email'], 320),
                (acc['geo_locale'], 70),
                (acc['lang_code'], 90),
                (proxy, 190),
                (' / '.join(creds), 150),
            ):
                ctk.CTkLabel(row, text=text, width=width, anchor='w', font=FONT).pack(side='left', padx=2)

            self._bind_row_click(row, acc['slot'])
        self._paint_selection()

    def _bind_row_click(self, widget: tk.Misc, slot: int) -> None:
        widget.bind('<Button-1>', lambda _e: self._select(slot))
        for child in widget.winfo_children():
            self._bind_row_click(child, slot)

    def _select(self, slot: int) -> None:
        self.selected_slot = slot
        self._paint_selection()
        self._sync_scope_from_selection()
        self._refresh_run_controls()

    def _paint_selection(self) -> None:
        for slot, row in self._row_frames.items():
            selected = slot == self.selected_slot
            row.configure(fg_color=(SELECT if selected else PANEL))

    # --- account dialog
    def _add_account(self) -> None:
        slot = env_store.next_free_slot(ENV_PATH)
        data = self._account_dialog(slot, None)
        if data is None:
            return
        env_store.upsert_account(ENV_PATH, slot, data)
        self.selected_slot = slot
        self.reload_accounts()
        self._set_status(f'已保存账号 #{slot}：{data["EMAIL"]}', SUCCESS)

    def _edit_account(self) -> None:
        if self.selected_slot is None:
            messagebox.showinfo('提示', '先在列表里选中一个账号。')
            return
        existing = next((a for a in self.accounts if a['slot'] == self.selected_slot), None)
        data = self._account_dialog(self.selected_slot, existing)
        if data is None:
            return
        env_store.upsert_account(ENV_PATH, self.selected_slot, data)
        self.reload_accounts()
        self._set_status(f'已更新账号 #{self.selected_slot}', SUCCESS)

    def _delete_account(self) -> None:
        if self.selected_slot is None:
            messagebox.showinfo('提示', '先在列表里选中一个账号。')
            return
        existing = next((a for a in self.accounts if a['slot'] == self.selected_slot), None)
        email = existing['email'] if existing else f'#{self.selected_slot}'
        if not messagebox.askyesno('确认删除', f'确定删除账号 {email} 吗？\n（.env 中该槽位会被注释掉，可手工恢复）'):
            return
        env_store.delete_account(ENV_PATH, self.selected_slot)
        self.selected_slot = None
        self.reload_accounts()
        self._set_status(f'已删除账号 {email}', SUCCESS)

    def _account_dialog(self, slot: int, existing: Optional[Dict]) -> Optional[Dict[str, Optional[str]]]:
        dialog = ctk.CTkToplevel(self)
        dialog.title(f'账号 #{slot}' if existing is None else f'编辑账号 #{slot}')
        dialog.geometry('560x620')
        dialog.resizable(False, True)
        dialog.transient(self)
        dialog.grab_set()

        result: Dict[str, Optional[str]] = {}

        body = ctk.CTkScrollableFrame(dialog, fg_color='transparent')
        body.pack(fill='both', expand=True, padx=18, pady=14)

        def field(label: str, widget: tk.Misc, hint: str = '') -> None:
            wrap = ctk.CTkFrame(body, fg_color='transparent')
            wrap.pack(fill='x', pady=(0, 10))
            ctk.CTkLabel(wrap, text=label, font=FONT_BOLD).pack(anchor='w')
            widget.pack(fill='x', pady=(3, 0))
            if hint:
                ctk.CTkLabel(wrap, text=hint, font=FONT_SMALL, text_color=MUTED,
                             wraplength=500, justify='left').pack(anchor='w')

        ent_email = ctk.CTkEntry(body, font=FONT, placeholder_text='name@outlook.com')
        field('邮箱 *', ent_email)
        if existing:
            ent_email.insert(0, existing['email'])

        ent_pwd = ctk.CTkEntry(body, font=FONT, show='●')
        field('密码', ent_pwd, '留空表示不修改。无密码 / 仅用 Authenticator 的账号可留空。')
        if existing and existing['has_password']:
            ent_pwd.configure(placeholder_text='（已保存，留空不修改）')

        ent_totp = ctk.CTkEntry(body, font=FONT, show='●')
        field('TOTP 密钥', ent_totp, '两步验证的 secret（非每次的 6 位数字）。留空表示不修改。')
        if existing and existing['has_totp']:
            ent_totp.configure(placeholder_text='（已保存，留空不修改）')

        ent_recover = ctk.CTkEntry(body, font=FONT)
        field('恢复邮箱', ent_recover, '选填，用于登录验证时自动选择。')
        if existing and existing['has_recovery_email']:
            ent_recover.configure(placeholder_text='（已保存，留空表示清除）')

        region_row = ctk.CTkFrame(body, fg_color='transparent')
        region_row.pack(fill='x', pady=(0, 10))
        ctk.CTkLabel(region_row, text='区域 / 语言', font=FONT_BOLD).pack(anchor='w')
        inner = ctk.CTkFrame(region_row, fg_color='transparent')
        inner.pack(fill='x', pady=(3, 0))
        cmb_geo = ctk.CTkComboBox(inner, values=GEO_CHOICES, font=FONT, width=150)
        cmb_geo.pack(side='left')
        cmb_lang = ctk.CTkComboBox(inner, values=LANG_CHOICES, font=FONT, width=150)
        cmb_lang.pack(side='left', padx=10)
        ctk.CTkLabel(inner, text='国内账号建议 CN + zh-CN', font=FONT_SMALL,
                     text_color=MUTED).pack(side='left')
        cmb_geo.set((existing or {}).get('geo_locale', 'CN') or 'CN')
        cmb_lang.set((existing or {}).get('lang_code', 'zh-CN') or 'zh-CN')

        proxy_header = ctk.CTkFrame(body, fg_color='transparent')
        proxy_header.pack(fill='x', pady=(8, 4))
        ctk.CTkLabel(proxy_header, text='代理（选填）', font=FONT_BOLD).pack(side='left')
        ctk.CTkButton(
            proxy_header, text='购买代理', width=88, height=28,
            font=FONT_SMALL, corner_radius=8,
            command=lambda: self._open_download('https://console.27ip.com/login?ref=CZPFYS'),
        ).pack(side='right')
        ent_proxy_url = ctk.CTkEntry(body, font=FONT, placeholder_text='http://127.0.0.1 或 socks5://...')
        field('代理地址', ent_proxy_url)
        ent_proxy_port = ctk.CTkEntry(body, font=FONT, placeholder_text='8080')
        field('代理端口', ent_proxy_port, '不填写或填 0 使用本地直连。')
        ent_proxy_user = ctk.CTkEntry(body, font=FONT)
        field('代理用户名', ent_proxy_user, 'SOCKS 代理不支持带认证的写法。')
        ent_proxy_pwd = ctk.CTkEntry(body, font=FONT, show='●')
        field('代理密码', ent_proxy_pwd)
        if existing:
            ent_proxy_url.insert(0, existing['proxy_url'])
            ent_proxy_port.insert(0, str(existing['proxy_port']))
            if existing['has_proxy_credentials']:
                ent_proxy_user.configure(placeholder_text='（已保存，留空不修改）')
                ent_proxy_pwd.configure(placeholder_text='（已保存，留空不修改）')

        chk_mobile = ctk.CTkCheckBox(body, text='保存移动端浏览器指纹', font=FONT)
        chk_mobile.pack(anchor='w', pady=(6, 2))
        chk_desktop = ctk.CTkCheckBox(body, text='保存桌面端浏览器指纹', font=FONT)
        chk_desktop.pack(anchor='w')
        if existing:
            if existing['save_fingerprint_mobile']:
                chk_mobile.select()
            if existing['save_fingerprint_desktop']:
                chk_desktop.select()
        else:
            chk_mobile.select()
            chk_desktop.select()

        def submit() -> None:
            email = ent_email.get().strip()
            if not EMAIL_RE.match(email):
                messagebox.showwarning('邮箱格式不对', f'请填写有效邮箱地址：\n{email}')
                return
            result.update(
                {
                    'EMAIL': email,
                    # empty string = leave the stored secret untouched
                    'PASSWORD': ent_pwd.get().strip() or (None if existing else ''),
                    'TOTP_SECRET': ent_totp.get().strip() or None,
                    'RECOVERY_EMAIL': ent_recover.get().strip() or (None if existing else ''),
                    'GEO_LOCALE': cmb_geo.get().strip() or 'auto',
                    'LANG_CODE': cmb_lang.get().strip() or 'en',
                    'PROXY_URL': ent_proxy_url.get().strip(),
                    'PROXY_PORT': ent_proxy_port.get().strip() or '0',
                    'PROXY_USERNAME': ent_proxy_user.get().strip() or None,
                    'PROXY_PASSWORD': ent_proxy_pwd.get().strip() or None,
                    'SAVE_FINGERPRINT_MOBILE': 'true' if chk_mobile.get() else 'false',
                    'SAVE_FINGERPRINT_DESKTOP': 'true' if chk_desktop.get() else 'false',
                }
            )
            dialog.destroy()

        footer = ctk.CTkFrame(dialog, fg_color='transparent')
        footer.pack(fill='x', padx=18, pady=(0, 16))
        ui_theme.secondary_button(footer, '取消', dialog.destroy,
                                  width=90, font=FONT).pack(side='right', padx=(8, 0))
        ctk.CTkButton(footer, text='保存', width=90, font=FONT, command=submit).pack(side='right')

        dialog.wait_window()
        return result or None

    # --------------------------------------------------------------- tab 2
    def _build_tasks_tab(self) -> None:
        frame = self.tabs.tab('任务设置')
        frame.configure(fg_color=SURFACE)

        # ── 速度档位 ─────────────────────────────────────────────────
        top = ctk.CTkFrame(frame, fg_color='transparent')
        top.pack(fill='x', padx=18, pady=(12, 0))
        ctk.CTkLabel(top, text='速度档位', font=FONT_H2, text_color=INK).pack(side='left')
        self.preset_var = tk.StringVar(value='标准')
        self.preset_bar = ctk.CTkSegmentedButton(
            top,
            values=cs.PRESET_ORDER + ['自定义'],
            variable=self.preset_var,
            font=FONT,
            height=34,
            command=self._on_preset,
        )
        self.preset_bar.pack(side='right')

        self.preset_hint = ctk.CTkLabel(frame, text='', font=FONT_SMALL,
                                        text_color=MUTED, anchor='w', justify='left')
        self.preset_hint.pack(fill='x', padx=20, pady=(4, 0))

        # ── 任务开关 ─────────────────────────────────────────────────
        head = ctk.CTkFrame(frame, fg_color='transparent')
        head.pack(fill='x', padx=18, pady=(12, 5))
        ctk.CTkLabel(head, text='任务开关', font=FONT_H2, text_color=INK).pack(side='left')
        self.worker_count = ctk.CTkLabel(head, text='', font=FONT_SMALL,
                                         text_color=ACCENT, fg_color=SELECT,
                                         corner_radius=10)
        self.worker_count.pack(side='right')

        box = ctk.CTkFrame(
            frame,
            fg_color=SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=BORDER,
        )
        box.pack(fill='x', padx=18, pady=(0, 4))

        # 12 个开关排 3 列 x 4 行，卡片随勾选状态换底色，一眼看出开了哪些
        COLS = 3
        grid = ctk.CTkFrame(box, fg_color='transparent')
        grid.pack(fill='x', padx=12, pady=12)
        grid.grid_columnconfigure(tuple(range(COLS)), weight=1, uniform='tasks')

        self.worker_vars: Dict[str, tk.BooleanVar] = {}
        self.worker_cells: Dict[str, ctk.CTkFrame] = {}
        self.worker_chks: Dict[str, ctk.CTkCheckBox] = {}
        for i, (key, label, tip) in enumerate(cs.WORKER_FIELDS):
            var = tk.BooleanVar(value=False)
            self.worker_vars[key] = var
            cell = ctk.CTkFrame(grid, corner_radius=10, fg_color=SURFACE,
                                border_width=1, border_color=BORDER)
            cell.grid(row=i // COLS, column=i % COLS, sticky='nsew',
                      padx=(0, 8) if i % COLS < COLS - 1 else 0, pady=3)
            chk = ctk.CTkCheckBox(
                cell, text=label, variable=var, font=FONT_BOLD,
                checkbox_width=18, checkbox_height=18,
                corner_radius=5, border_width=2, text_color=INK,
                command=self._on_worker_toggle,
            )
            chk.pack(anchor='w', padx=12, pady=(7, 0))
            ctk.CTkLabel(cell, text=tip, font=FONT_SMALL, text_color=MUTED,
                         wraplength=290, justify='left', anchor='w').pack(
                             anchor='w', padx=12, pady=(1, 7))
            self.worker_cells[key] = cell
            self.worker_chks[key] = chk

        # ── 搜索节奏 ─────────────────────────────────────────────────
        pace = ctk.CTkFrame(frame, fg_color='transparent')
        pace.pack(fill='x', padx=18, pady=(10, 0))
        ctk.CTkLabel(pace, text='搜索节奏', font=FONT_H2, text_color=INK).pack(side='left')
        self.delay_var = tk.StringVar(value='官方默认')
        self.delay_bar = ctk.CTkSegmentedButton(
            pace,
            values=cs.DELAY_ORDER + ['自定义'],
            variable=self.delay_var,
            font=FONT,
            height=34,
            command=self._on_delay_preset,
        )
        self.delay_bar.pack(side='right')

        self.delay_hint = ctk.CTkLabel(frame, text='', font=FONT_SMALL,
                                       text_color=MUTED, anchor='w', justify='left')
        self.delay_hint.pack(fill='x', padx=20, pady=(4, 0))

        # ── 运行选项 ─────────────────────────────────────────────────
        opt = ctk.CTkFrame(frame, fg_color=SURFACE2, corner_radius=12,
                           border_width=1, border_color=BORDER)
        opt.pack(fill='x', padx=18, pady=(10, 12))

        row1 = ctk.CTkFrame(opt, fg_color='transparent')
        row1.pack(fill='x', padx=14, pady=(9, 6))
        self.var_headless = tk.BooleanVar(value=False)
        self.var_debug = tk.BooleanVar(value=False)
        self.var_humanize = tk.BooleanVar(value=False)
        for text, var in (
            ('无头模式（不弹浏览器窗口）', self.var_headless),
            ('调试日志', self.var_debug),
            ('拟人化（随机完成度 + 静默时段）', self.var_humanize),
        ):
            ctk.CTkSwitch(row1, text=text, variable=var, font=FONT,
                          text_color=INK2).pack(side='left', padx=(0, 20))

        ui_theme.hairline(opt, padx=14, pady=(0, 6))

        row2 = ctk.CTkFrame(opt, fg_color='transparent')
        row2.pack(fill='x', padx=14, pady=(0, 9))
        ctk.CTkLabel(row2, text='并发账号数', font=FONT, text_color=INK2).pack(side='left')
        self.cmb_clusters = ctk.CTkOptionMenu(
            row2, values=[str(i) for i in range(1, 9)],
            width=96, height=34, font=FONT, dropdown_font=FONT,
            dynamic_resizing=False, corner_radius=8,
            fg_color=SURFACE, button_color=BORDER,
            button_hover_color=ui_theme.C['border_strong'], text_color=INK,
        )
        self.cmb_clusters.pack(side='left', padx=(8, 18))
        ctk.CTkLabel(row2, text='浏览器', font=FONT, text_color=INK2).pack(side='left')
        self.cmb_channel = ctk.CTkOptionMenu(
            row2, values=['chromium', 'chrome', 'msedge'],
            width=164, height=34, font=FONT, dropdown_font=FONT,
            dynamic_resizing=False, corner_radius=8,
            fg_color=SURFACE, button_color=BORDER,
            button_hover_color=ui_theme.C['border_strong'], text_color=INK,
        )
        self.cmb_channel.pack(side='left', padx=8)
        ui_theme.secondary_button(row2, '重新载入', self._load_tasks_into_ui,
                                  width=92, height=32, font=FONT).pack(side='right', padx=(8, 0))
        ctk.CTkButton(row2, text='保存设置', width=104, height=32, font=FONT_BOLD,
                      corner_radius=8, command=self._save_tasks).pack(side='right')

    def _paint_worker_cells(self) -> None:
        """按勾选状态刷新卡片底色、边框和启用计数。"""
        enabled = 0
        for key, var in self.worker_vars.items():
            cell = self.worker_cells.get(key)
            if cell is None:
                continue
            on = bool(var.get())
            enabled += int(on)
            cell.configure(
                fg_color=SELECT if on else SURFACE,
                border_color=ui_theme.C['accent_border'] if on else BORDER,
            )
            chk = self.worker_chks.get(key)
            if chk is not None:
                chk.configure(text_color=INK if on else INK2)
        if hasattr(self, 'worker_count'):
            self.worker_count.configure(
                text=f'  已启用 {enabled} / {len(self.worker_vars)} 项  '
            )

    def _load_tasks_into_ui(self) -> None:
        self.config_data = cs.load(CONFIG_PATH, CONFIG_EXAMPLE)
        simple = cs.get_simple(self.config_data)
        for key, var in self.worker_vars.items():
            var.set(bool(simple['workers'].get(key, False)))
        self.var_headless.set(simple['headless'])
        self.var_debug.set(simple['debugLogs'])
        self.var_humanize.set(simple['humanize'])
        self.cmb_clusters.set(str(simple['clusters']))
        self.cmb_channel.set(simple['browserChannel'])
        preset = cs.detect_preset(self.config_data)
        self.preset_var.set(preset)
        self.preset_hint.configure(text=cs.PRESET_HINTS.get(preset, '当前为自定义组合，保存后以实际开关为准。'))

        delay = cs.detect_delay_preset(self.config_data)
        self.delay_var.set(delay)
        self.delay_hint.configure(
            text=cs.DELAY_HINTS.get(delay, '当前为自定义间隔，保存后以 config.json 中的实际值为准。')
        )
        self._paint_worker_cells()
        ui_theme.style_segmented(self.preset_bar, preset)
        ui_theme.style_segmented(self.delay_bar, delay)

    def _on_preset(self, value: str) -> None:
        if value == '自定义':
            self.preset_hint.configure(text='当前为自定义组合，保存后以实际开关为准。')
        else:
            for key, enabled in cs.PRESET_WORKERS[value].items():
                self.worker_vars[key].set(enabled)
            self.preset_hint.configure(text=cs.PRESET_HINTS.get(value, ''))
        self._paint_worker_cells()
        ui_theme.style_segmented(self.preset_bar, value)

    def _on_delay_preset(self, value: str) -> None:
        self.delay_hint.configure(
            text=cs.DELAY_HINTS.get(value, '当前为自定义间隔，保存后以 config.json 中的实际值为准。')
        )
        ui_theme.style_segmented(self.delay_bar, value)

    def _on_worker_toggle(self) -> None:
        workers = {key: var.get() for key, var in self.worker_vars.items()}
        matched = ''
        for name in cs.PRESET_ORDER:
            if workers == cs.PRESET_WORKERS[name]:
                matched = name
                break
        self.preset_var.set(matched or '自定义')
        self.preset_hint.configure(
            text=cs.PRESET_HINTS.get(matched, '当前为自定义组合，保存后以实际开关为准。')
        )
        self._paint_worker_cells()
        ui_theme.style_segmented(self.preset_bar, self.preset_var.get())

    def _save_tasks(self) -> None:
        simple = {
            'headless': self.var_headless.get(),
            'debugLogs': self.var_debug.get(),
            'humanize': self.var_humanize.get(),
            'clusters': int(self.cmb_clusters.get() or 1),
            'browserChannel': self.cmb_channel.get() or 'chromium',
            'workers': {key: var.get() for key, var in self.worker_vars.items()},
            'delay_preset': self.delay_var.get(),
        }
        cs.apply_simple(self.config_data, simple)
        try:
            cs.save(CONFIG_PATH, self.config_data)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror('保存失败', f'写入 config.json 出错：\n{exc}')
            return
        self._set_status(f'已保存 config.json（旧版本已备份为 config.json.bak）', SUCCESS)
        self._refresh_browser_status()

    def _refresh_browser_status(self) -> None:
        """Show whether the configured browser channel is actually usable."""
        channel = str((self.config_data or {}).get('browserChannel') or 'chromium')
        if channel == 'chrome':
            if detect_system_chrome():
                self.lbl_browser.configure(
                    text='浏览器：使用系统 Google Chrome（已检测到，无需额外下载）',
                    text_color=ACCENT,
                )
            else:
                self.lbl_browser.configure(
                    text='⚠ 未检测到系统 Google Chrome：请先安装 Chrome，否则任务无法启动',
                    text_color=DANGER,
                )
        elif channel == 'msedge':
            self.lbl_browser.configure(
                text='浏览器：系统 Microsoft Edge（实验性选项，访问积分页面可能崩溃）',
                text_color=MUTED,
            )
        else:
            self.lbl_browser.configure(
                text='浏览器：内置补丁版 Chromium（需要本机已下载浏览器组件）',
                text_color=MUTED,
            )

    # --------------------------------------------------------------- tab 3
    def _build_run_tab(self) -> None:
        frame = self.tabs.tab('运行')

        bar = ctk.CTkFrame(frame, fg_color='transparent')
        bar.pack(fill='x', padx=16, pady=(14, 8))
        self.btn_start = ctk.CTkButton(bar, text='开始', width=110, font=FONT_BOLD,
                                       fg_color=SUCCESS, hover_color=SUCCESS_HOVER,
                                       command=self._start)
        self.btn_start.pack(side='left')
        self.btn_stop = ctk.CTkButton(bar, text='停止', width=90, font=FONT,
                                      fg_color=DANGER, hover_color=DANGER_HOVER, state='disabled',
                                      command=self._stop)
        self.btn_stop.pack(side='left', padx=8)

        ctk.CTkLabel(bar, text='跑哪个账号', font=FONT).pack(side='left', padx=(16, 0))
        self.scope_var = tk.StringVar(value=SCOPE_ALL)
        self.cmb_scope = ctk.CTkComboBox(bar, values=[SCOPE_ALL], variable=self.scope_var,
                                         width=300, font=FONT)
        self.cmb_scope.pack(side='left', padx=6)
        self.lbl_scope = ctk.CTkLabel(bar, text='', font=FONT_SMALL, text_color=MUTED)
        self.lbl_scope.pack(side='left')
        # Driven by the variable, not by `command=` - `command` only fires when the
        # user picks from the dropdown, so programmatic set() would leave the hint stale.
        self.scope_var.trace_add('write', lambda *_: self._refresh_run_controls())

        cards = ctk.CTkFrame(frame, fg_color='transparent')
        cards.pack(fill='x', padx=16, pady=(0, 10))
        self.stat_state = self._stat_card(cards, '状态', '空闲')
        self.stat_account = self._stat_card(cards, '当前账号', '—')
        self.stat_points = self._stat_card(cards, '本次获得', '0')

        opt_row = ctk.CTkFrame(frame, fg_color='transparent')
        opt_row.pack(fill='x', padx=16, pady=(0, 8))

        power_cfg = poweroff.load_settings(self.config_data)
        self.var_poweroff = tk.BooleanVar(value=power_cfg.get('enabled', False))
        self.chk_poweroff = ctk.CTkCheckBox(
            opt_row, text='跑完自动关机', variable=self.var_poweroff,
            font=FONT_SMALL, command=self._on_poweroff_toggle,
        )
        self.chk_poweroff.pack(side='left')
        if not poweroff.can_schedule():
            self.chk_poweroff.configure(state='disabled')

        self.var_autostart = tk.BooleanVar(value=autostart.is_enabled())
        self.chk_autostart = ctk.CTkCheckBox(
            opt_row, text='开机自启', variable=self.var_autostart,
            font=FONT_SMALL, command=self._on_autostart_toggle,
        )
        self.chk_autostart.pack(side='left', padx=(20, 0))
        if not autostart.is_supported():
            self.chk_autostart.configure(state='disabled')

        self.lbl_autostart = ctk.CTkLabel(
            opt_row, text=autostart.status_text(), font=FONT_SMALL, text_color=MUTED
        )
        self.lbl_autostart.pack(side='left', padx=(10, 0))

        self.lbl_browser = ctk.CTkLabel(frame, text='', font=FONT_SMALL, justify='left')
        self.lbl_browser.pack(anchor='w', padx=16, pady=(0, 8))
        self._refresh_browser_status()

        log_head = ctk.CTkFrame(frame, fg_color='transparent')
        log_head.pack(fill='x', padx=16, pady=(4, 2))
        ctk.CTkLabel(log_head, text='运行日志', font=FONT_BOLD).pack(side='left')
        self.var_autoscroll = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(log_head, text='自动滚动', variable=self.var_autoscroll,
                        font=FONT_SMALL).pack(side='right')
        ui_theme.secondary_button(log_head, '清空', self._clear_log,
                                  width=70, font=FONT_SMALL).pack(side='right', padx=(0, 10))

        self.log = ctk.CTkTextbox(frame, font=FONT_MONO, wrap='none', activate_scrollbars=True)
        self.log.pack(fill='both', expand=True, padx=16, pady=(0, 16))
        self.log.tag_config('error', foreground='#C0392B')
        self.log.tag_config('warn', foreground='#B9770E')
        self.log.tag_config('ok', foreground=SUCCESS)
        self.log.tag_config('info', foreground=INK)
        self.log.configure(state='disabled')

    def _stat_card(self, parent: tk.Misc, title: str, value: str) -> ctk.CTkLabel:
        card = ctk.CTkFrame(parent, corner_radius=8, fg_color=PANEL, width=220, height=62)
        card.pack(side='left', padx=(0, 10))
        card.pack_propagate(False)
        ctk.CTkLabel(card, text=title, font=FONT_SMALL, text_color=MUTED).pack(anchor='w', padx=12, pady=(7, 0))
        label = ctk.CTkLabel(card, text=value, font=FONT_BOLD)
        label.pack(anchor='w', padx=12)
        return label

    # --- run scope (which account to run) ----------------------------------
    def _scope_options(self) -> List[str]:
        return [SCOPE_ALL] + ['#%d  %s' % (acc['slot'], acc['email']) for acc in self.accounts]

    def _refresh_scope_options(self) -> None:
        """Rebuild the account picker and keep the current choice if still valid."""
        options = self._scope_options()
        current = self.cmb_scope.get()
        self.cmb_scope.configure(values=options)
        self.cmb_scope.set(current if current in options else SCOPE_ALL)

    def _selected_scope_slot(self) -> Optional[int]:
        """Slot number chosen in the run tab, or None for 'all accounts'."""
        value = self.cmb_scope.get().strip()
        if not value or value == SCOPE_ALL:
            return None
        match = re.match(r'#(\d+)', value)
        return int(match.group(1)) if match else None

    def _sync_scope_from_selection(self) -> None:
        """Mirror the account-manager selection into the run tab picker."""
        if self.selected_slot is None:
            return
        acc = next((a for a in self.accounts if a['slot'] == self.selected_slot), None)
        if acc is not None:
            self.cmb_scope.set('#%d  %s' % (acc['slot'], acc['email']))

    def _refresh_run_controls(self) -> None:
        running = self.runner.running
        self.btn_start.configure(state='disabled' if running else 'normal')
        self.btn_stop.configure(state='normal' if running else 'disabled')

        slot = self._selected_scope_slot()
        if slot is None:
            self.lbl_scope.configure(
                text='共 %d 个账号，按编号从小到大依次执行' % len(self.accounts) if self.accounts
                else '尚未添加账号，请到「账号管理」添加',
                text_color=MUTED,
            )
            return
        acc = next((a for a in self.accounts if a['slot'] == slot), None)
        if acc is None:
            self.lbl_scope.configure(text='该账号已不存在，请重新选择', text_color=DANGER)
        else:
            self.lbl_scope.configure(text='只跑 %s' % acc['email'], text_color=MUTED)

    def _start(self) -> None:
        self._stopped_by_user = False
        # 授权门槛：开源构建没有 license_keys.py → is_authorized() 恒为 True，不打扰
        if not authorization_utils.is_authorized():
            if not authorization_utils.prompt_license(self):
                self._set_status('未授权，已取消运行', DANGER)
                return
        node_exe = detect_node()
        if not node_exe or not os.path.isfile(node_exe):
            messagebox.showerror('运行组件缺失', '内置运行组件缺失，请重新安装完整的 MRS助手。')
            return
        if not os.path.isfile(ENTRY_JS):
            messagebox.showwarning(
                '尚未构建',
                f'缺少 dist/index.js。\n\n请先在项目目录执行：\n\n  npm install\n  npm run build\n\n路径：{ENTRY_JS}',
            )
            return
        if str((self.config_data or {}).get('browserChannel') or 'chromium') == 'chrome' \
                and not detect_system_chrome():
            messagebox.showwarning(
                '缺少浏览器',
                '当前浏览器设置为「系统 Chrome」，但本机未检测到 Google Chrome。\n\n'
                '请先安装 Chrome，或在「任务设置」里把浏览器改回 chromium。',
            )
            return
        if not self.accounts:
            messagebox.showinfo('没有账号', '请先在「账号管理」里添加至少一个账号。')
            return

        # 系统浏览器若在后台常驻，会占住配置目录导致 CDP 建不起来
        channel = str((self.config_data or {}).get('browserChannel') or 'chromium')
        if channel == 'chromium' and missing_chromium_hint():
            messagebox.showwarning('浏览器组件未就绪', '内置 Chromium 尚未安装完成，请等待浏览器组件安装后再开始任务。')
            return
        ok, hint = browser_guard.preflight(channel)
        if not ok:
            if messagebox.askyesno('浏览器还在运行', hint + '\n\n要现在结束这些进程吗？'):
                done, msg = browser_guard.kill_browser_processes(channel)
                self._append_log(msg, 'ok' if done else 'warn')
                if not done:
                    if not messagebox.askyesno('继续吗', f'{msg}\n\n仍然继续运行（可能失败）？'):
                        return
            elif not messagebox.askyesno('继续吗', '浏览器仍在运行，任务可能启动失败。确定继续？'):
                return

        slot = self._selected_scope_slot()
        if slot is not None and slot not in {a['slot'] for a in self.accounts}:
            messagebox.showinfo('账号不存在', '所选账号已不存在，请重新选择要跑的账号。')
            return
        scope = SCOPE_ALL if slot is None else \
            next(a['email'] for a in self.accounts if a['slot'] == slot)

        try:
            overrides = env_store.child_env_for_slot(ENV_PATH, slot)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror('读取 .env 失败', str(exc))
            return

        self._clear_log()
        try:
            # cwd 设为用户数据目录：node 侧 Load.ts 优先读 cwd/.env，
            # SessionStore 也按 cwd 解析 sessions 路径，两边才不会读写两份文件。
            self.runner.start(node_exe, DATA_ROOT, env_overrides=overrides, entry=ENTRY_JS)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror('启动失败', str(exc))
            return

        self.stat_state.configure(text='运行中')
        self.stat_points.configure(text='0')
        self._append_log(f'$ node {os.path.relpath(ENTRY_JS, ROOT)}   [{scope}]', 'info')
        self._refresh_run_controls()
        self._set_status('任务运行中…', ACCENT)

    def _stop(self) -> None:
        self._stopped_by_user = True
        self.runner.stop()
        self._append_log('已请求停止…', 'warn')
        self._set_status('正在停止…')

    # ---------------------------------------------------- 跑完关机 / 开机自启
    def _on_poweroff_toggle(self) -> None:
        enabled = bool(self.var_poweroff.get())
        poweroff.apply_settings(self.config_data, {'enabled': enabled})
        try:
            cs.save(CONFIG_PATH, self.config_data)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror('保存失败', f'写 config.json 失败：{exc}')
            self.var_poweroff.set(not enabled)
            return
        self._set_status('跑完关机：已开启' if enabled else '跑完关机：已关闭')

    def _on_autostart_toggle(self) -> None:
        want = bool(self.var_autostart.get())
        ok, message = autostart.toggle(want)
        if not ok:
            messagebox.showerror('设置失败', message)
            self.var_autostart.set(autostart.is_enabled())
        else:
            self._set_status(message)
        self.lbl_autostart.configure(text=autostart.status_text())

    def _maybe_power_off(self, exit_code: int) -> None:
        """进程结束后按设置决定要不要关机。"""
        enabled = bool(self.var_poweroff.get()) if hasattr(self, 'var_poweroff') else False
        if not poweroff.should_power_off(enabled, exit_code, getattr(self, '_stopped_by_user', False)):
            return
        self._show_poweroff_countdown()

    def _show_poweroff_countdown(self) -> None:
        """60 秒倒计时，可取消。

        Windows 先把系统定时器登记上（shutdown /t 60），关掉 GUI 也会关；
        macOS 系统层没有免费的延时关机命令，倒计时由这里负责。
        """
        total = poweroff.COUNTDOWN_SECONDS
        state = {'cancelled': False, 'scheduled': False}

        dlg = ctk.CTkToplevel(self)
        dlg.title('即将关机')
        dlg.resizable(False, False)
        dlg.geometry('420x190')
        dlg.transient(self)
        dlg.protocol('WM_DELETE_WINDOW', lambda: _cancel())
        try:
            dlg.grab_set()
        except Exception:  # noqa: BLE001
            pass

        body = ctk.CTkFrame(dlg, fg_color='transparent')
        body.pack(fill='both', expand=True, padx=24, pady=(18, 10))
        ctk.CTkLabel(body, text='任务已结束，电脑即将关机', font=FONT_TITLE, anchor='w').pack(fill='x')
        tip = ctk.CTkLabel(
            body,
            text=f'{total} 秒后关机（成功失败都会关），点下面的按钮可以中止。',
            font=FONT_SMALL, text_color=MUTED, anchor='w', justify='left', wraplength=360,
        )
        tip.pack(fill='x', pady=(6, 0))
        info = ctk.CTkLabel(body, text='', font=FONT_SMALL, text_color=DANGER, anchor='w',
                            justify='left', wraplength=360)
        info.pack(fill='x', pady=(6, 0))

        btns = ctk.CTkFrame(dlg, fg_color='transparent')
        btns.pack(fill='x', padx=24, pady=(0, 16))

        def _cancel() -> None:
            if state['cancelled']:
                return
            state['cancelled'] = True
            if state['scheduled']:
                ok, err = poweroff.cancel_shutdown()
                if not ok:
                    info.configure(text=f'取消失败：{err}')
                    state['cancelled'] = False
                    return
            try:
                dlg.grab_release()
                dlg.destroy()
            except Exception:  # noqa: BLE001
                pass
            self._set_status('已取消关机', ACCENT)

        ctk.CTkButton(btns, text='取消关机', width=110, height=32, font=FONT_BOLD,
                      fg_color=DANGER, hover_color=DANGER_HOVER,
                      command=_cancel).pack(side='right')

        def _fire() -> None:
            if state['cancelled']:
                return
            ok, err = poweroff.schedule_shutdown(0)
            if not ok:
                info.configure(text=f'关机失败：{err}')
                return
            try:
                dlg.destroy()
            except Exception:  # noqa: BLE001
                pass

        def _tick(remain: int) -> None:
            if state['cancelled']:
                return
            if remain <= 0:
                _fire()
                return
            tip.configure(text=f'{remain} 秒后关机（成功失败都会关），点下面的按钮可以中止。')
            dlg.after(1000, _tick, remain - 1)

        # Windows 先登记系统级定时器；失败就纯靠界面倒计时
        if pc.IS_WINDOWS:
            ok, err = poweroff.schedule_shutdown(total)
            state['scheduled'] = ok
            if not ok:
                info.configure(text=f'系统定时器登记失败（{err}），改由界面倒计时执行')

        dlg.after(300, _tick, total)
        try:
            dlg.lift()
            dlg.focus_force()
        except Exception:  # noqa: BLE001
            pass

    # --- log plumbing
    def _clear_log(self) -> None:
        self.log.configure(state='normal')
        self.log.delete('1.0', 'end')
        self.log.configure(state='disabled')

    def _append_log(self, text: str, tag: str = 'info') -> None:
        self.log.configure(state='normal')
        self.log.insert('end', text + '\n', tag)
        if int(float(self.log.index('end'))) > 4000:
            self.log.delete('1.0', '600.0')
        if self.var_autoscroll.get():
            self.log.see('end')
        self.log.configure(state='disabled')

    def _drain_logs(self) -> None:
        try:
            while True:
                line = self.log_queue.get_nowait()
                if line.startswith('__EXIT__'):
                    code = line[len('__EXIT__'):]
                    self._append_log(f'=== 进程结束，退出码 {code} ===', 'ok' if code == '0' else 'error')
                    self.stat_state.configure(text='空闲')
                    self._refresh_run_controls()
                    self._set_status(f'任务结束（退出码 {code}）')
                    try:
                        self._maybe_power_off(int(code))
                    except (TypeError, ValueError):
                        pass
                    continue
                tag = classify(line)
                self._append_log(line, tag)
                self._update_live_stats(line)
        except queue.Empty:
            pass
        self.after(120, self._drain_logs)

    def _update_live_stats(self, line: str) -> None:
        from runner import BALANCE_RE, EMAIL_RE, GAIN_RE

        email = EMAIL_RE.search(line)
        if email and ('account' in line.lower() or '账号' in line):
            self.stat_account.configure(text=email.group(0))
        gained = GAIN_RE.search(line)
        if gained:
            self.stat_points.configure(text=gained.group(1))
        balance = BALANCE_RE.search(line)
        if balance:
            self.stat_points.configure(text=f'{gained.group(1) if gained else "0"}（余额 {balance.group(1)}）')

    # --------------------------------------------------------------- tab 4
    def _build_about_tab(self) -> None:
        frame = self.tabs.tab('关于')
        box = ctk.CTkFrame(frame, fg_color='transparent')
        box.pack(fill='both', expand=True, padx=16, pady=(12, 10))
        self.about_box = box

        wrap = 860

        def card(title: str, bg: str = PANEL, border: Optional[str] = None,
                 title_color: str = INK) -> ctk.CTkFrame:
            outer = ctk.CTkFrame(
                box,
                corner_radius=8,
                fg_color=bg,
                border_width=1 if border else 0,
                border_color=border or bg,
            )
            outer.pack(fill='x', pady=(0, 9))
            ctk.CTkLabel(
                outer, text=title, font=FONT_BOLD, text_color=title_color, anchor='w'
            ).pack(fill='x', padx=16, pady=(12, 2))
            return outer

        def para(parent: ctk.CTkFrame, text: str, color: str = INK2, bottom: int = 12) -> None:
            ctk.CTkLabel(
                parent,
                text=text,
                font=FONT,
                text_color=color,
                anchor='w',
                justify='left',
                wraplength=wrap,
            ).pack(fill='x', padx=16, pady=(0, bottom))

        # ---- 头部：名称 / 版本 / 快捷操作
        head = ctk.CTkFrame(box, corner_radius=8, fg_color=SELECT)
        head.pack(fill='x', pady=(0, 9))
        ctk.CTkLabel(
            head, text=APP_NAME, font=FONT_TITLE, text_color=INK, anchor='w'
        ).pack(fill='x', padx=16, pady=(14, 0))
        ctk.CTkLabel(
            head,
            text=f'版本 v{APP_VERSION}　·　构建于 {_build_time()}　·　{_platform_label()}',
            font=FONT_SMALL,
            text_color=MUTED,
            anchor='w',
        ).pack(fill='x', padx=16, pady=(2, 10))

        row = ctk.CTkFrame(head, fg_color='transparent')
        row.pack(anchor='w', padx=16, pady=(0, 14))
        ctk.CTkButton(
            row,
            text='打开数据目录',
            width=112,
            height=30,
            font=FONT,
            fg_color='transparent',
            border_width=1,
            border_color=BORDER,
            text_color=INK2,
            hover_color=SURFACE2,
            command=self._open_data_dir,
        ).pack(side='left', padx=(10, 0))
        ctk.CTkButton(
            row,
            text='不会用看这里',
            width=126,
            height=30,
            font=FONT,
            fg_color='transparent',
            border_width=1,
            border_color=BORDER,
            text_color=INK2,
            hover_color=SURFACE2,
            command=lambda: self._open_download(HELP_URL),
        ).pack(side='left', padx=(10, 0))

        # ---- 功能
        about = card('关于')
        para(
            about,
            '· 二次开发与维护：zp。\n'
            '· 本软件是基于开源项目Microsoft-Rewards-Script v4 China版本的二次开发，添加了GUI界面方便使用。\n'
            '· 软件完全免费，不包含任何广告或弹窗，不收集任何个人信息。\n'
            '· 羊毛群：志鹏.羊毛大学　·　QQ群号：976449312\n'
        )
        # ---- 上手
        # para(
        #     card('怎么用'),
        #     '1. 「账号管理」填微软账号邮箱与密码；开了两步验证的，再填 TOTP 密钥\n'
        #     '2. 「任务设置」选速度档位与任务开关；浏览器保持 chrome 即可，直接用系统安装的 Google Chrome\n'
        #     '3. 「运行」选择账号后点开始。首次运行会在弹出的浏览器里要求手动登录一次，'
        #     '之后交给 sessions 里的会话自动完成\n'
        #     '4. 建议每天固定时间跑一次；跑之前别手动用同一个号搜太多，否则配额会先被消耗掉',
        # )

        # ---- 数据与隐私
        # para(
        #     card('数据与隐私'),
        #     '· 所有数据只存在本机程序目录，不上传云端：\n'
        #     '      .env（账号密码，明文）、sessions（登录状态）、config.json（任务设置）、logs（运行日志）\n'
        #     '· sessions 目录删掉就要重新登录；换电脑时把整个程序目录拷过去即可（含 .env 与 sessions）\n'
        #     '· .env 是明文保存密码的，不要把程序目录连同 .env 一起发给别人',
        # )

        # ---- 免责声明（醒目色块）
        warn = card('免责声明', bg='#FFF7E8', border='#E3B04B', title_color='#8A5300')
        para(
            warn,
            '· 使用自动化脚本获取 Rewards 积分可能违反 Microsoft 服务条款，存在积分被清零、'
            '账号被限制功能或永久封禁的风险。是否使用、用在哪个账号上，请你自行判断并承担后果\n'
            '· 因使用或无法使用本软件而造成的账号异常、积分损失、数据丢失或其它任何直接、间接损失，'
            '作者不承担任何责任\n'
            '· 本项目仅供学习与技术交流，请在使用后 24 小时内删除，并优先使用微软官方服务；'
            '使用者应自行遵守所在地法律法规与微软服务条款',
            color='#6B4A0F',
            bottom=14,
        )

        # ---- 致谢
        para(
            card('致谢与技术栈'),
            '· 上游项目：TheNetsky / Microsoft-Rewards-Script（v4 架构，GPL-3.0 许可）；\n'
            '  本项目是其国内本地化分支（V4-china），同样以 GPL-3.0 开源，修改点见仓库 README\n'
            '· 浏览器自动化：Patchright（Playwright 反检测内核）；编程语言：TypeScript / Node.js 24\n'
            '· 图形界面：Python + customtkinter；打包：PyInstaller\n',
            bottom=8,
        )

    def _open_root_dir(self) -> None:
        try:
            pc.open_in_file_manager(ROOT)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror('打开失败', f'{exc}\n\n目录：{ROOT}')

    def _open_data_dir(self) -> None:
        """打开用户数据目录（.env / config.json / sessions 都在这儿）。"""
        try:
            path = user_data.ensure_data_root()
            pc.open_in_file_manager(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror('打开失败', f'{exc}\n\n目录：{DATA_ROOT}')

    def _open_download(self, url: str) -> None:
        """打开关于页的项目说明与支持链接。"""
        if url:
            try:
                webbrowser.open(url)
            except Exception as exc:
                messagebox.showerror('打开链接失败', str(exc))

    # ---------------------------------------------------------------- close
    def _on_close(self) -> None:
        if self.runner.running:
            if not messagebox.askyesno('仍在运行', '任务还在运行，确定停止并退出吗？'):
                return
            self.runner.stop()
        self.destroy()


def selftest_report() -> int:
    """打包后自检：不弹窗口，把关键路径打到 stdout。

    用法：MRS_SELFTEST=1 "/Applications/MRS助手.app/Contents/MacOS/MRS助手"
    """
    from runner import missing_chromium_hint

    frozen = bool(getattr(sys, 'frozen', False))
    node_ver = ''
    try:
        import subprocess

        _node = detect_node()
        if _node:
            node_ver = subprocess.run(
                [_node, '-v'], capture_output=True, text=True, timeout=5
            ).stdout.strip()
    except Exception:  # noqa: BLE001 - 自检不该因为探测失败而中断
        pass
    lines = [
        'MRS助手 自检',
        '  版本        : v%s' % APP_VERSION,
        '  平台        : %s' % pc.PLATFORM,
        '  运行方式    : %s' % ('打包' if frozen else '源码'),
        '  node 版本   : %s' % (node_ver or '(未知)'),
        '  可执行      : %s' % sys.executable,
        '  安装目录    : %s' % ROOT,
        '  app bundle  : %s' % (pc.app_bundle_root() or '(不适用)'),
        '  数据目录    : %s' % DATA_ROOT,
        '  dist/index  : %s' % ('存在' if os.path.isfile(ENTRY_JS) else '缺失 ' + ENTRY_JS),
        '  随包 node   : %s' % (pc.node_binary() or '(无，需系统 node)'),
        '  node 探测   : %s' % (detect_node() or '(无)'),
        '  Chrome      : %s' % (detect_system_chrome() or '(未安装)'),
        '  Edge        : %s' % (pc.detect_system_edge() or '(未安装)'),
        '  浏览器缓存  : %s' % (missing_chromium_hint() or '已就绪'),
        '  开机自启    : %s' % autostart.status_text(),
        '  授权        : %s' % ('已授权' if authorization_utils.is_authorized() else '未授权'),
    ]

    checks = [
        ('customtkinter 可导入', bool(ctk)),
        ('config.example.json 在', os.path.isfile(CONFIG_EXAMPLE)),
        ('dist/index.js 在', os.path.isfile(ENTRY_JS)),
        ('node_modules 在', os.path.isdir(os.path.join(ROOT, 'node_modules'))),
        ('node 可执行', bool(detect_node() and os.path.isfile(detect_node()))),
        ('数据目录可写', os.access(DATA_ROOT, os.W_OK)),
    ]
    print('\n'.join(lines))
    print('  ---')
    failed = 0
    for name, ok in checks:
        print('  [%s] %s' % ('OK' if ok else '!!', name))
        if not ok:
            failed += 1
    print('  ---')
    print('  结论: %s' % ('全部通过' if failed == 0 else f'{failed} 项未通过'))
    return 0 if failed == 0 else 1


def main() -> None:
    if os.environ.get('MRS_SELFTEST'):
        sys.exit(selftest_report())
    app = App()
    app.mainloop()


if __name__ == '__main__':
    main()
