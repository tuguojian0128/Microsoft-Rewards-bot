"""Exercise Start with unsaved UI settings, without starting tasks or using real accounts."""
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'gui'))

with tempfile.TemporaryDirectory(prefix='mrs-gui-startup-') as data:
    os.environ['MRS_DATA_DIR'] = data
    Path(data, '.env').write_text('ACCOUNT_1_EMAIL=fixture@outlook.test\n', encoding='utf-8')
    import app

    app.authorization_utils.is_authorized = lambda: True
    app.detect_node = lambda: sys.executable  # The subprocess is stubbed below.
    app.missing_chromium_hint = lambda: ''
    app.browser_guard.preflight = lambda _channel: (True, '')
    def unexpected_dialog(*args, **kwargs):
        raise AssertionError(('unexpected dialog', args))

    for name in ('showwarning', 'showerror', 'showinfo', 'askyesno'):
        setattr(app.messagebox, name, unexpected_dialog)
    window = app.App()
    starts = []
    window.runner.start = lambda *_args, **_kwargs: starts.append(
        json.loads(Path(app.CONFIG_PATH).read_text(encoding='utf-8'))
    )
    try:
        for value in (False, True):
            window.var_headless.set(value)
            window._start()
            assert starts[-1]['headless'] is value, 'Start used a stale headless setting'

        original_save = app.cs.save

        def cannot_save(*_args, **_kwargs):
            raise OSError('fixture: read-only config')

        app.cs.save = cannot_save
        app.messagebox.showerror = lambda *_args: None
        previous_starts = len(starts)
        window._start()
        assert len(starts) == previous_starts, 'Start must stop if current settings cannot be saved'
        app.cs.save = original_save
        print('GUI startup passed: both unsaved headless choices and failed-save handling.')
    finally:
        window.destroy()
