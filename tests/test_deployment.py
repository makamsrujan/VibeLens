"""Deployment settings, fail-closed access, portable bootstrap, and safe upload contents."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib
import zipfile

import pytest

from vibelens.access import password_matches
from vibelens.config import configure, VERIFIED_REVISION


def load_script(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cloud_settings_accept_toml_types_and_use_small_batches():
    env = {"YOUTUBE_API_KEY": "old"}
    assert configure({"VIBELENS_CLOUD": True, "YOUTUBE_API_KEY": "new", "UNKNOWN_SECRET": "ignored"}, env)
    assert env["YOUTUBE_API_KEY"] == "new"
    assert env["MODEL_LOCAL_ONLY"] == "false"
    assert env["MODEL_REVISION"] == VERIFIED_REVISION
    assert env["BATCH_SIZE"] == "4" and env["QUEUE_CAPACITY"] == "100"
    assert "UNKNOWN_SECRET" not in env


def test_local_defaults_and_overrides_are_preserved():
    env = {"HF_HOME": "/custom/cache", "BATCH_SIZE": "8", "MODEL_LOCAL_ONLY": "TRUE"}
    assert not configure(environ=env)
    assert env["HF_HOME"] == "/custom/cache" and env["BATCH_SIZE"] == "8"
    assert env["MODEL_LOCAL_ONLY"] == "true" and env["QUEUE_CAPACITY"] == "500"
    with pytest.raises(ValueError):
        configure({"MODEL_LOCAL_ONLY": "perhaps"}, {})
    with pytest.raises(ValueError):
        configure({"HF_HOME": {"not": "scalar"}}, {})


def test_password_comparison_handles_unicode():
    assert password_matches("a-private-ಪದ", "a-private-ಪದ")
    assert not password_matches("a-private-ಪದ", "wrong")


def test_cloud_gate_runs_before_database_and_supports_sign_in(tmp_path):
    script = r'''
import os
from pathlib import Path
from streamlit.testing.v1 import AppTest

def button(app, label):
    return next(b for b in app.button if b.label == label)

app = AppTest.from_file("app.py", default_timeout=20)
app.secrets["VIBELENS_CLOUD"] = True
app.secrets["APP_PASSWORD"] = ""
app.run()
assert not app.exception
assert any("Cloud setup incomplete" in e.value for e in app.error)
assert not Path(os.environ["VIBELENS_DB"]).exists()
app.secrets["APP_PASSWORD"] = "test-operator-password"
app.run()
assert not app.exception
assert any(t.value == "VibeLens operator sign-in" for t in app.title)
assert not any(b.label == "Start monitoring" for b in app.button)
app.text_input[0].set_value("incorrect")
button(app, "Sign in").click().run()
assert any("Incorrect" in e.value for e in app.error)
assert not Path(os.environ["VIBELENS_DB"]).exists()
app.text_input[0].set_value("test-operator-password")
button(app, "Sign in").click().run()
assert not app.exception, [e.message for e in app.exception]
assert any(b.label == "Start monitoring" for b in app.button)
assert any("storage is temporary" in w.value for w in app.warning)
button(app, "Sign out").click().run()
assert not app.exception
assert any(t.value == "VibeLens operator sign-in" for t in app.title)
'''
    env = dict(os.environ, VIBELENS_DB=str(tmp_path / "cloud.sqlite3"))
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr


def test_upload_archive_excludes_local_secrets_weights_and_state():
    package = load_script("cloud_package", "scripts/package_cloud.py")
    archive = package.build_archive()
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
    assert "VibeLens/requirements.txt" in names and "VibeLens/run.py" in names
    assert "VibeLens/.streamlit/secrets.example.toml" in names
    assert "VibeLens/vibelens/data/synthetic.json" in names
    for name in names:
        relative = name.removeprefix("VibeLens/")
        assert not relative.startswith(("models/", "storage/", ".venv/", ".cache/", ".git/"))
        assert relative not in (".env", ".streamlit/secrets.toml")
        assert Path(name).suffix not in package.WEIGHTS


def test_cloud_dependency_selection():
    contents = Path("requirements.txt").read_text()
    assert "--find-links https://download.pytorch.org/whl/cpu/torch/" in contents
    assert 'torch==2.9.1+cpu ; sys_platform == "linux"' in contents
    assert "--extra-index-url" not in contents
    assert ".[dev]" not in contents
    example = tomllib.loads(Path(".streamlit/secrets.example.toml").read_text())
    assert example["MODEL_LOCAL_ONLY"] is False and example["MODEL_REVISION"] == VERIFIED_REVISION


def test_launcher_prepares_once_and_reinstalls_changed_requirements(tmp_path, monkeypatch):
    launcher = load_script("launcher", "run.py")
    (tmp_path / "pyproject.toml").write_text("[project]\n")
    (tmp_path / "requirements.txt").write_text(".\n")
    python = launcher.environment_python(tmp_path / ".venv")
    python.parent.mkdir(parents=True)
    python.touch()
    calls = []
    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(launcher.subprocess, "run", run)
    assert launcher.prepare(tmp_path) == python
    def installs():
        return [c for c in calls if "install" in c]
    assert len(installs()) == 1
    launcher.prepare(tmp_path)
    assert len(installs()) == 1
    (tmp_path / "requirements.txt").write_text("# changed\n.\n")
    launcher.prepare(tmp_path)
    assert len(installs()) == 2
    marker = tmp_path / ".venv" / ".vibelens-dependencies.json"
    assert json.loads(marker.read_text())["fingerprint"] == launcher.dependency_fingerprint(tmp_path)


def test_failed_install_is_not_recorded_as_success(tmp_path, monkeypatch):
    launcher = load_script("failed_launcher", "run.py")
    for name in ("pyproject.toml", "requirements.txt"):
        (tmp_path / name).write_text(".\n")
    python = launcher.environment_python(tmp_path / ".venv")
    python.parent.mkdir(parents=True)
    python.touch()
    def run(command, **kwargs):
        if "install" in command:
            raise subprocess.CalledProcessError(1, command)
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(launcher.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        launcher.prepare(tmp_path)
    assert not (tmp_path / ".venv" / ".vibelens-dependencies.json").exists()
