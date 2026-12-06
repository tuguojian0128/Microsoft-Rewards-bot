"""Exercise the shared table with fake accounts at common display scales."""
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'gui'))


def flush(window):
    until = time.monotonic() + 0.25
    while time.monotonic() < until:
        window.update()
        time.sleep(0.01)


with tempfile.TemporaryDirectory(prefix='mrs-table-check-') as data:
    os.environ['MRS_DATA_DIR'] = data
    import app

    window = app.App()
    try:
        window.accounts = [dict(
            slot=i,
            email=('very.long.account.name.' * 12 if i == 3 else f'rewards.user{i}') + '@outlook.test',
            geo_locale='CN', lang_code='zh-CN',
            proxy_url='' if i % 2 else 'socks5://proxy.example.test',
            proxy_port='' if i % 2 else '1080',
            has_password=True, has_totp=i == 2, has_recovery_email=i == 3,
            has_proxy_credentials=False,
            save_fingerprint_mobile=False, save_fingerprint_desktop=False,
        ) for i in range(1, 35)]
        window._render_accounts()
        window._refresh_scope_options()
        window.geometry('1120x880+0+0')
        flush(window)
        table = window.account_table
        table._click(SimpleNamespace(y=table.ROW_HEIGHT * 1.5))
        assert window.selected_slot == 2
        edits = []
        table.on_edit = lambda: edits.append(window.selected_slot)
        table._double_click(SimpleNamespace(y=table.ROW_HEIGHT * 1.5))
        assert edits == [2]
        table._move(1)
        assert window.selected_slot == 3

        for scale in (1.0, 1.25, 1.5):
            app.ctk.set_widget_scaling(scale)
            app.ctk.set_window_scaling(scale)
            flush(window)
            assert table.header.winfo_width() == table.body.winfo_width(), 'header and rows are misaligned'
            assert table.body.xview() == (0.0, 1.0), 'table must not scroll horizontally'
            assert len(table.column_edges) == 5
            assert table.scrollbar.winfo_ismapped(), 'overflowing rows must have a scrollbar'
            texts = [table.body.itemcget(item, 'text') for item in table.body.find_all()
                     if table.body.type(item) == 'text']
            assert any('…' in text for text in texts), 'long values must fit inside the column'

        app.ctk.set_widget_scaling(1.0)
        app.ctk.set_window_scaling(1.0)
        table.set_accounts(window.accounts[:1], None)
        flush(window)
        assert not table.scrollbar.winfo_ismapped(), 'one row must not leave a scrollbar gutter'
        assert table.header.winfo_width() == table.body.winfo_width()
        assert table.winfo_width() - (table.body.winfo_x() + table.body.winfo_width()) <= 2
        headings = [table.header.itemcget(item, 'text') for item in table.header.find_all()
                    if table.header.type(item) == 'text']
        assert headings == ['邮箱', '凭据', '区域', '代理'], headings
        assert table._values(window.accounts[0]) == ['rewards.user1@outlook.test', '密码', 'CN', '本地直连']
        table.set_accounts([], None)
        flush(window)
        assert '共 0 个账号' in table.footer.cget('text')
        print('Account table passed: selection, editing, columns, 100/125/150% scaling, overflow, one/zero rows.')
    finally:
        window.destroy()
