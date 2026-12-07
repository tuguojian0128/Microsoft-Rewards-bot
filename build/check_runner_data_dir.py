"""Start a harmless fixture child through the real GUI runner."""
import json
from pathlib import Path
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gui'))
from runner import BotRunner

with tempfile.TemporaryDirectory(prefix='mrs-runner-data-') as tmp:
    data = Path(tmp, 'user-data')
    data.mkdir()
    fixture = Path(tmp, 'fixture.py')
    fixture.write_text('import os,json\nprint(json.dumps({"data":os.environ["MRS_DATA_DIR"],"cwd":os.getcwd()}))\n')
    runner = BotRunner()
    lines, exits = [], []
    done = threading.Event()
    runner.on_line = lines.append
    def on_exit(code):
        exits.append(code)
        done.set()
    runner.on_exit = on_exit
    runner.start(sys.executable, str(data), env_overrides={'MRS_DATA_DIR': str(Path(tmp, 'wrong'))}, entry=str(fixture))
    try:
        assert done.wait(15), 'fixture child did not exit'
        assert exits == [0], (exits, lines)
        result = json.loads(lines[0])
        assert Path(result['data']).resolve() == data.resolve()
        assert Path(result['cwd']).resolve() == data.resolve()
    finally:
        runner.stop()
print('GUI runner data directory passed: child data root and working directory agree.')
