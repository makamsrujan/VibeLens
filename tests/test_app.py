"""Exercise the real Streamlit script and persistence through user controls."""
import os
import subprocess
import sys


def test_dashboard_start_marker_stop_annotate_replay_and_delete(tmp_path):
    script = r'''
import time
from streamlit.testing.v1 import AppTest

def button(app, label):
    return next(b for b in app.button if b.label == label)

def selectbox(app, label):
    return next(s for s in app.selectbox if s.label == label)

def healthy(app):
    assert not app.exception, [e.message for e in app.exception]

app = AppTest.from_file("app.py", default_timeout=20).run()
healthy(app)
button(app, "Start monitoring").click().run()
healthy(app)
assert any(m.value == "Running" for m in app.metric)
next(t for t in app.text_input if t.label == "Announcement or event label").set_value("UI test marker")
button(app, "Mark this moment").click().run()
healthy(app)
button(app, "Stop active session").click().run()
healthy(app)
assert any(m.value == "Stopped" for m in app.metric)
button(app, "Save reference label").click().run()
healthy(app)
assert any("Test labels: 1" in c.value for c in app.caption)
button(app, "Replay saved session").click().run()
healthy(app)
assert any("REPLAY MODE" in m.value for m in app.markdown)
button(app, "Stop active session").click().run()
healthy(app)
next(c for c in app.checkbox if c.label == "Confirm deletion of selected session").check().run()
button(app, "Delete local session").click().run()
healthy(app)
assert len(selectbox(app, "Saved sessions").options) == 1
'''
    env = dict(os.environ, VIBELENS_DB=str(tmp_path / "ui.sqlite3"))
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
