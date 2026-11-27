# Deploy VibeLens to Streamlit Community Cloud

This repository is prepared for a shared-operator college demonstration. Model weights stay on Hugging Face; neither GitHub nor the upload ZIP includes them. The app downloads only the tokenizer/config and required PyTorch weights through Transformers when an operator first starts real analysis. Fixture-only demonstration does not download a model.

## 1. Put the source on GitHub

Upload the source files from the repository, including hidden `.streamlit/config.toml`, `.streamlit/secrets.example.toml`, and `.gitignore`. Alternatively build the source-only ZIP:

```bash
python3.11 scripts/package_cloud.py
```

Extract `dist/VibeLens-streamlit-cloud.zip`. Its `VibeLens/` directory is the repository root: put `app.py`, `run.py`, `requirements.txt`, and `pyproject.toml` at the top level of your GitHub repository. The archive also contains the packaged Python modules, sample data, docs, and tests.

Do not upload `.venv/`, `models/`, `.cache/`, `storage/`, `.env`, or actual `.streamlit/secrets.toml`. The archive uses an explicit source allowlist and refuses model weight files or unexpectedly large source files. `.gitignore` also excludes weight extensions in other folders. Git ignores do not remove previously committed files: if your own repository has ever tracked a weight or secret, remove it from tracking/history before sharing, and rotate any exposed credential. This workspace had no Git repository at preparation time; no push, remote, or public deployment was created.

## 2. Create the app

1. Open [Streamlit Community Cloud](https://share.streamlit.io/) and connect your GitHub account/repository.
2. Create an app from the desired repository and branch.
3. Set the main file path to **`app.py`**.
4. In **Advanced settings**, select **Python 3.11**. The local launcher also supports 3.12, but 3.11 matches the verified environment.
5. Paste the contents of [`.streamlit/secrets.example.toml`](../.streamlit/secrets.example.toml) into the Secrets box. These must be **root-level** TOML settings, not a `[section]`.
6. Replace the empty `APP_PASSWORD` with a private password of at least 12 characters. Set `YOUTUBE_API_KEY` to your actual key for live mode; it may stay empty for synthetic demonstrations. Keep `VIBELENS_CLOUD = true` and `MODEL_LOCAL_ONLY = false`.
7. Deploy. Cloud reads the root `requirements.txt`, installs the project metadata's pinned runtime dependencies, and starts `app.py`. The Linux requirements select **CPU PyTorch**, avoiding NVIDIA/CUDA packages. Development tools are not installed.

No Hugging Face token is required for the public Cardiff model. Do not add weights to GitHub, Git LFS, or Streamlit Secrets. Do not add a paid inference API key: inference runs in the app's own Python process.

## 3. First launch and model download

- Sign in with the shared operator password. No database/manager is opened before this gate passes.
- The ordinary synthetic demonstration uses handwritten scores and works without downloading weights.
- For actual model inference, check **Use RoBERTa (downloads on first use)** in synthetic mode, or select **YouTube live**.
- Press Start. A preparation spinner explains the first Hugging Face download/load; the session is created after the model loads successfully. This avoids filling the chat queue while weights are downloading.
- Subsequent runs reuse the cached manager/model. Files are cached under `HF_HOME`; a cold rebuild or storage reset may require downloading again. Defaults pin the verified model commit and still record the resolved revision with predictions.
- A missing cache with `MODEL_LOCAL_ONLY = true` fails instead of downloading. Keep it false on Cloud.

The PyTorch weight file is about 500 MB. Installed dependencies, cache disk use, and model **RAM** use are different quantities. CPU dependencies and a default batch size of four reduce avoidable overhead; they do not prove this model fits the current Community Cloud memory allowance. Actual Cloud startup, memory fit, Linux inference, and YouTube egress still need checking after deployment. A process killed for memory cannot recover simply by retrying a download. Do not silently substitute a different model or fixture scores in live mode.

## 4. Data and access limitations

**SQLite and the Hugging Face cache are temporary on Community Cloud.** The app displays this warning in Cloud mode. Export sessions you want to keep. This change does not introduce an external database or claim durable hosted storage. For permanent saved sessions, a separate persistence change is required.

All authorized operators share one active collector, one SQLite database, and saved data. The shared-password gate is intended for a small trusted presentation group, not independent users or a production identity system. Prefer restricted Cloud app sharing when available. Signing out closes browser access but does not stop an active collector; stop monitoring first if collection should end. Restarting the app invalidates browser session state and interrupts active monitoring. Change secrets and restart when rotating settings/passwords.

## 5. Acceptance checklist after deployment

1. Confirm a fresh browser shows sign-in, never monitoring controls or exports.
2. Sign in and confirm the temporary-storage warning.
3. Start/stop the fixture demonstration; inspect the saved synthetic session and replay.
4. Enable RoBERTa on synthetic messages; check that a cold instance downloads from Hugging Face, loads the pinned revision, updates charts, and records actual model scores without a memory restart.
5. Test a suitable actual YouTube broadcast with valid credentials. Follow [the live procedure](VERIFICATION.md#remaining-real-youtube-acceptance-procedure); deployment preparation alone is not live verification.
6. Export a session before rebooting the app. After reboot, verify that the app can recover or start fresh without requiring repository weights. Do not rely on old SQLite records surviving.
7. Test sign-out and the shared-session behavior from another browser before inviting operators.

## Run from any supported laptop instead

After cloning and changing into the repository directory, run:

```bash
python3.11 run.py
```

Windows:

```powershell
py -3.11 run.py
```

No virtual-environment activation or manual pip command is needed. See the [README](../README.md) for prerequisites, optional credentials, and flags.

## Official deployment references

- [Cloud dependency installation and Python version](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)
- [Cloud Secrets settings](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
- [Streamlit root-level secrets and environment variables](https://docs.streamlit.io/develop/concepts/connections/secrets-management)
- [Community Cloud local storage is not guaranteed](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data)
- [Hugging Face cache behavior](https://huggingface.co/docs/huggingface_hub/en/guides/manage-cache)
- [Official PyTorch CPU packages](https://pytorch.org/get-started/previous-versions/)

Reviewed 2026-11-27. Linux/Python 3.11 dependency resolution passed using `torch==2.9.1+cpu` with no NVIDIA dependencies. This is a resolver check, not execution on a Linux Cloud server.
