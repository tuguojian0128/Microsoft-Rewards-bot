"""Render the shared GUI on the target OS without using real account data."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
os.environ['MRS_DATA_DIR'] = tempfile.mkdtemp(prefix='mrs-ui-check-')
sys.path.insert(0, str(ROOT / 'gui'))
import app
from PIL import ImageGrab

out = ROOT / 'build_out' / 'ui-check' / app.pc.PLATFORM
out.mkdir(parents=True, exist_ok=True)
window = app.App()
results = []


def inspect(widget, problems):
    for child in widget.winfo_children():
        if not child.winfo_ismapped():
            continue
        if type(child).__name__.startswith('CTk') and child.winfo_manager() in ('pack', 'grid'):
            x, y = child.winfo_x(), child.winfo_y()
            w, h = child.winfo_width(), child.winfo_height()
            if x < -2 or y < -2 or x + w > widget.winfo_width() + 2 or y + h > widget.winfo_height() + 2:
                problems.append({'widget': str(child), 'kind': type(child).__name__,
                                 'bounds': [x, y, w, h],
                                 'parent': [widget.winfo_width(), widget.winfo_height()]})
        inspect(child, problems)


def run():
    for scale in (1.0, 1.25, 1.5):
        app.ctk.set_widget_scaling(scale)
        app.ctk.set_window_scaling(scale)
        window.geometry('1120x880+0+0')
        for index, name in enumerate(('账号管理', '任务设置', '运行', '关于')):
            window.tabs.set(name)
            window._on_tab_changed()
            until = time.monotonic() + 0.4
            while time.monotonic() < until:
                window.update()
                time.sleep(0.02)
            problems = []
            inspect(window.tabs.tab(name), problems)
            results.append({'scale': scale, 'tab': name, 'overflow': problems, 'font': app.FONT.actual('family')})
            if scale == 1.0:
                x, y = window.winfo_rootx(), window.winfo_rooty()
                ImageGrab.grab(bbox=(x, y, x + window.winfo_width(), y + window.winfo_height())).save(
                    out / ('tab-%d.png' % index))
    (out / 'layout.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    window.destroy()


window.after(700, run)
window.mainloop()
