"""Build a source-only upload ZIP; never include model weights, secrets, or local sessions."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = ("app.py", "run.py", "pyproject.toml", "requirements.txt", "README.md",
              ".gitignore", ".env.example", "THIRD_PARTY_NOTICES.md")
WEIGHTS = {".bin", ".safetensors", ".pt", ".pth", ".onnx", ".h5", ".ckpt"}


def source_files(root=ROOT):
    files = [root / name for name in ROOT_FILES]
    files += [root / ".streamlit" / name for name in ("config.toml", "secrets.example.toml")]
    for directory in ("vibelens", "tests", "scripts", "docs"):
        files.extend(p for p in (root / directory).rglob("*") if p.is_file()
                     and "__pycache__" not in p.parts and p.suffix != ".pyc")
    for path in files:
        if path.suffix in WEIGHTS or path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError(f"Refusing model/binary or unexpectedly large source file: {path.relative_to(root)}")
    return sorted(set(files))


def build_archive(root=ROOT):
    destination = root / "dist" / "VibeLens-streamlit-cloud.zip"
    destination.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in source_files(root):
            archive.write(path, "VibeLens/" + path.relative_to(root).as_posix())
    return destination


if __name__ == "__main__":
    print(build_archive())
