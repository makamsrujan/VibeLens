# VibeLens

**Real-Time Social Media Sentiment Analysis Using NLP and Python: YouTube Live Chat**

A local Streamlit application that collects official YouTube live chat, classifies English comments with Cardiff NLP's RoBERTa sentiment model, and saves an auditable timeline in SQLite. Includes announcement comparisons, saved-session replay, reference annotation, evaluation, and JSON exports. No generative API or paid inference service is needed.

## Clone and run with one command

Install **Python 3.11 or 3.12** and Git. Python 3.11 on macOS ARM64 is verified; Windows and Linux runtime execution are not yet verified. The deployment dependencies have been resolved for Linux x86_64. Intel Macs may lack a compatible wheel for the pinned PyTorch release.

Clone your GitHub repository and enter its directory (replace `YOUR_REPOSITORY_URL`):

```bash
git clone YOUR_REPOSITORY_URL
cd VibeLens
python3.11 run.py
```

On Windows, use `py -3.11 run.py`. If `python3` already points to Python 3.11 or 3.12, `python3 run.py` also works. No environment activation is needed. The launcher creates `.venv`, installs pinned dependencies on first run or dependency changes, and opens the local app at [localhost:8501](http://localhost:8501). Stop with **Ctrl+C**. Repeated launches reuse the environment.

First setup needs internet and disk space for PyTorch and the Python dependencies. Model weights download separately from Hugging Face on **first actual model use**, not from GitHub. Start with **Synthetic demonstration → Start monitoring** for a credential-free fixture demonstration without a model download. Enable **Use RoBERTa (downloads on first use)** for actual model inference. This sample is invented chat; its default fixture scores do not establish model quality.

Optional launcher flags:

```bash
python3.11 run.py --port 8502
python3.11 run.py --install-only
python3.11 run.py --no-browser
python3.11 run.py --reinstall
```

If setup fails, check the output and Python's `venv`/`pip` support. Some Linux distributions require their `python3-venv` package. The launcher does not remove existing environments automatically. Use a Python version supported by this project and rename an incompatible `.venv` before retrying.

For YouTube credentials, optionally create `.env` from `.env.example`, set the key, and restart the app. No credentials are required to open the application or run the synthetic demonstration.

For manual development setup:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e '.[dev]'
streamlit run app.py --server.address 127.0.0.1
```

## Deploy to Streamlit Community Cloud

Follow [the deployment guide](docs/STREAMLIT_CLOUD.md). Choose `app.py`, Python 3.11, and paste [the example secrets](.streamlit/secrets.example.toml) into Cloud's Secrets settings with your own operator password and optional YouTube key. The hosted app requires a shared operator password in Cloud mode. Model weights, environments, credentials, and saved SQLite sessions stay out of GitHub.

Cloud uses `requirements.txt` to install runtime dependencies and CPU PyTorch. The model is fetched from Hugging Face with a progress spinner before real analysis starts and is reused within the application process. Hosted SQLite storage and model caches can disappear on restart; the UI warns operators to export sessions. Cloud memory fit and actual live integration remain to be verified after deployment.

Create a source-only upload archive if needed:

```bash
python3.11 scripts/package_cloud.py
```

This produces `dist/VibeLens-streamlit-cloud.zip` containing a `VibeLens/` top-level folder, excluding model weights and private/local runtime data.

The source and generated protocol are included; protoc is **not required to run** the project. Core and development dependency versions are pinned in `pyproject.toml`. They were installed together and tested on macOS ARM64 with CPython 3.11.15. PyTorch 2.9.1 supports loading this model's PyTorch checkpoint with the pinned Transformers 4.57.1; Streamlit 1.51 supports the timed fragment used for refreshing. Other platforms are not verified here. For Linux CPU-only deployments, install the matching CPU build of PyTorch from its official package index before installing the project to avoid downloading unused CUDA libraries.

## Download and verify the actual NLP model

The first download needs internet access and approximately 500 MB for PyTorch weights, plus tokenizer/cache files. Allow several GB for the environment and adequate free RAM (4 GB free recommended). In the activated environment:

```bash
python -m vibelens.cli download-model
python -m vibelens.cli model-smoke
```

After the cache is populated, set `MODEL_LOCAL_ONLY=true` in `.env` for strictly cached loading, then select **Use RoBERTa (downloads on first use)** in synthetic mode. Live sessions always use RoBERTa. The dashboard prepares the model before creating a real-analysis session and reuses it across reruns and subsequent sessions in the same process; direct worker/CLI use can still load lazily. A warm model makes the presentation smoother. Download failure produces `failed` processing statuses; it never substitutes fixture predictions in live mode.

`MODEL_REVISION` defaults to the verified commit in the example configuration and application setup; its resolved immutable commit is recorded with predictions. Set it to `main` explicitly only when you want to evaluate a newer revision. For exact reproduction, put the exported 40-character commit in `MODEL_REVISION`; the verified commit for this build was `3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7`. `HF_HOME` controls the local model cache. Restart Streamlit after changing settings. In the dashboard, known root-level Streamlit secrets take precedence over `.env`/environment settings.

## Connect YouTube

1. Create/select a Google Cloud project, enable **YouTube Data API v3**, and create an API key. Restrict its API access to YouTube Data API v3. Application restrictions must fit a local server-side client; a browser-referrer-only key is inappropriate for this Python collector.
2. Replace `YOUTUBE_API_KEY` in `.env`. Never commit this file. No key is needed for the offline demonstration.
3. Choose an active public livestream with chat enabled and access permitted for your credentials. Open the dashboard, select **YouTube live**, paste its watch/live URL, shortened link, or video ID, and start monitoring.
4. The application calls `videos.list(part=snippet,liveStreamingDetails)`, extracts `activeLiveChatId`, and opens Google's documented gRPC `liveChatMessages.streamList` service over TLS. It requests `id` and `snippet`, not author profiles.
5. The **Polling · explicit fallback** option uses official REST `liveChatMessages.list`. It is never selected silently. It waits at least the returned `pollingIntervalMillis`, propagates page tokens, and can consume quota quickly. Check your project's actual quota in Cloud Console; do not assume a particular daily allowance.

The official streaming guide permits API keys or OAuth access tokens. Public read access starts with a key. Private or otherwise user-authorized access needs OAuth with the required YouTube permission, generally `youtube.readonly` for read operations; OAuth does not bypass content restrictions. This project accepts an **existing, short-lived** token in `YOUTUBE_OAUTH_TOKEN` and prioritizes it over the key. Obtaining/refreshing OAuth tokens is outside this local college project's UI. On expiration the collector stops; replace the token and restart the app. It does not post messages, moderate chat, or request write permissions.

### Collection and lifecycle

- One active collector and one inference worker per database/application process. A cached manager survives Streamlit reruns. An OS file lease prevents a second process from starting collectors against the same database.
- A complete response is inserted into a durable SQLite inbox in one transaction with its checkpoint. `(session_id, message_id)` prevents double counting on reconnect. Then newly inserted messages enter a bounded in-memory queue.
- Queue capacity defaults to 500. Overflow records remain stored with `skipped` status and a visible count. They are not retried automatically. Batch size defaults to 16. The app displays pending counts and receipt-to-result delay.
- Network/service failures reconnect with bounded exponential backoff (1, 2, 4, 8, 16 seconds for five consecutive failures), resuming the latest token. A successful response resets the consecutive failure count. Permanent credentials, access, malformed-token, and quota failures stop collection.
- gRPC `RESOURCE_EXHAUSTED` cannot safely be assumed to mean a temporary rate limit; this implementation stops and asks the user to inspect quota. REST `rateLimitExceeded` is retried with backoff.
- A quiet connected stream remains connected; keepalive detects broken transport peers. Last response time, connection status, and backlog are separate. No comments does not by itself mean failure. There is no guarantee of recovery from every network black hole before the transport detects it.
- `offlineAt`, an ended-chat event, or REST `liveChatEnded` ends the session. Google documents gRPC `FAILED_PRECONDITION` as unable to distinguish ended from disabled chat; this yields a clear terminal error explaining both possibilities, without retries.
- Stop cancels gRPC or waits for bounded REST requests, then drains queued inference before allowing another session. If inference is downloading/loading, shutdown may take longer; the UI remains `stopping`. Do not force-kill if you want the queue drained.
- `atexit` attempts shutdown on normal process exit. After an abrupt crash/restart, stale sessions become `interrupted`, pending rows become `failed`, and saved rows/checkpoints remain inspectable. Sessions are not automatically resumed after a process restart.
- Browser refreshes/disconnects do not stop collection. Reopen the page and press Stop, or shut down the application process. This is a local, single-operator application; browser tabs share the active run.

## Interpret the dashboard

All times are **UTC**. Windows use **publication time**, not ingestion time. A window is `[start, end)`; the marker timestamp belongs to the after-window. For a sentiment class:

```text
percentage = classified messages in that class / all status=classified messages × 100
```

Only `classified` is eligible. `uncertain`, `unsupported`, `non_text`, `failed`, `skipped`, and `pending` are excluded and displayed separately. The uncertain row retains its top class and all scores, but does not enter the neutral count. Zero eligible messages shows `—`; empty timeline minutes have gaps, not zero-percent sentiment. In nonempty minutes an absent class is legitimately 0%. Charts show message counts, not unique commenters. The application collects no author identities and makes no unique-viewer estimates.

Overview windows: last 60 seconds, last five minutes, and the whole session. Timeline bins are one minute. Low samples are flagged below five eligible messages; no dramatic automatic alerts are implemented.

Mark an announcement in **Broadcast moments**. Choose a 15–300-second window on each side. The app shows `collecting data` until the after-window finishes and pending comments in the window are processed. A stopped session without the full after-window shows `after-window incomplete`; fewer than five eligible comments on either side shows `insufficient data`. Comparisons describe an association, never a causal effect. Dropped/unsupported comments and connection gaps can bias the observed sample; consult exclusions and collector status before interpreting a comparison.

## NLP and language policy

- Model: [`cardiffnlp/twitter-roberta-base-sentiment-latest`](https://huggingface.co/cardiffnlp/twitter-roberta-base-sentiment-latest), an English tweet-trained classifier. Read the model card and respect its CC BY 4.0 terms and attribution.
- Use `AutoTokenizer` / `AutoModelForSequenceClassification`, PyTorch evaluation/inference mode, dynamic padded batches, and up to 512 tokens. Long comments are truncated to model capacity; original text remains stored.
- Read and validate the model's `id2label` mapping (negative/neutral/positive). Do not guess if it changes.
- Model-card preprocessing replaces mentions with `@user` and URL tokens with `http`. Negations, case, punctuation, and emojis remain. Store both original and normalized text.
- Softmax outputs for all three labels are **model scores**, not calibrated probabilities, guaranteed correctness, or sentiment intensity. `UNCERTAINTY_THRESHOLD` (default 0.60) applies to the largest score.
- Conservative language gate: reject non-Latin script, known Hindi/Kannada romanized cues, fewer than three alphabetic words, or `langdetect` results other than English with detector score at least 0.90. Detector score is a heuristic, not a calibration guarantee. Emoji-only and many valid one-word English comments are intentionally unsupported. Language exclusions are visible with reasons.
- **This is not a reliable Hinglish or code-switch detector.** Hindi, Kannada, and mixed-language comments are unsupported by the model policy; common cues are screened, but uncued romanization can pass incorrectly. Short texts can be misdetected. No English prediction should be taken as proof the input was English. Validate language handling on the actual audience before interpreting results.

The model predicts **sentiment expressed in a comment**. It cannot reliably identify sentiment toward a celebrity or announcement, establish factual truth, or infer the feelings of all viewers. Common failure cases include sarcasm, mixed sentiment, ambiguous short messages, multilingual text, quoted abuse, domain slang, and sentiment aimed at a different subject. No model training or fine-tuning occurs.

## Saved sessions, replay, export, and deletion

Use **Saved sessions** to reopen any run; stop the active run before replaying. Replay creates a new `replay` session linked to the source, at 1×–100× speed. It retains original timestamps, exclusions, scores, model revisions, and markers, routes messages through the same bounded queue/storage/aggregation/dashboard, and advances a virtual clock through empty intervals. It reuses saved predictions rather than pretending to perform new inference. Replay of synthetic data stays labelled as synthetic-origin. Reference labels are not duplicated into replay test sets. For new inference on invented inputs, use the synthetic mode's real-model option.

Use **Reference lab & export** to download `vibelens-session-v1` JSON with session metadata/settings, comments/predictions, timing fields, references, markers, and checkpoint. No API key or token is stored. A continuation token is not an authentication credential. A JSON schema is described in [docs/EXPORT.md](docs/EXPORT.md). This project exports files; it does not import arbitrary exported JSON back into the database.

```bash
python -m vibelens.cli export SESSION_ID --output session.json
python -m vibelens.cli evaluate SESSION_ID --output evaluation.json
```

Delete only a stopped/saved session using the sidebar confirmation checkbox. SQLite foreign keys cascade to its comments and markers. Replay copies are independent; deleting the source does not delete existing copies.

## Evaluation and tests

Use the reference lab to assign human labels and a **dev** or **test** split. Label independently of displayed predictions, agree on an annotation guide, and reserve a held-out test set before threshold tuning. For a fair estimate, sample across the broadcast instead of cherry-picking; report sample size, provenance, class balance, and annotation disagreements. Mixed/unsupported texts can be reference-labelled, but remain excluded from model class metrics.

The report includes per-class precision/recall/F1/support, macro-F1, and a 3×3 confusion matrix (rows = references, columns = predictions; order negative/neutral/positive). Class metrics include only reference-labelled, eligible classified rows in the selected test split. Uncertain, unsupported, failed, and skipped exclusions are reported along with evaluation coverage, so abstention cannot silently inflate a claim. A class with no support has zero-valued undefined metrics; interpret these with its support count. No held-out live-chat set has been labelled in this build, so **no live-chat accuracy is claimed**.

```bash
python -m pytest -q
# Separate real model test; requires downloaded weights, no YouTube access:
RUN_MODEL_TESTS=1 MODEL_LOCAL_ONLY=true python -m pytest -q -m model
# Separate real YouTube smoke; consumes quota and needs a suitable active broadcast:
RUN_LIVE_TESTS=1 LIVE_VIDEO_ID=REPLACE_WITH_ID python -m pytest -q -m live
python -m vibelens.cli demo-smoke
ruff check app.py vibelens tests --exclude '*_pb2*.py'
```

The optional live test loads `.env`, performs discovery, and requires one actual streaming response within 45 seconds. A quiet stream without a response is inconclusive; choose a suitable stream. This transport smoke alone does not prove live-to-dashboard end-to-end behavior; complete the [live acceptance procedure](docs/VERIFICATION.md).

See [verification evidence](docs/VERIFICATION.md), [architecture](docs/ARCHITECTURE.md), [college demonstration script](docs/DEMO.md), and [project report](docs/PROJECT_REPORT.md).

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `YOUTUBE_API_KEY` | empty | Public-read credentials |
| `YOUTUBE_OAUTH_TOKEN` | empty | Existing OAuth token; takes precedence |
| `VIBELENS_DB` | `storage/vibelens.sqlite3` | Local SQLite path |
| `HF_HOME` | project `models/huggingface` | Download/cache location |
| `MODEL_REVISION` | verified commit | Immutable model revision; configurable |
| `MODEL_LOCAL_ONLY` | `false` | Prevent model downloads during inference |
| `UNCERTAINTY_THRESHOLD` | `0.60` | Minimum maximum-class model score |
| `QUEUE_CAPACITY` | `500` local / `100` Cloud | Pending in-memory message limit |
| `BATCH_SIZE` | `16` local / `4` Cloud | Maximum inference batch |
| `VIBELENS_CLOUD` | `false` | Require operator password and show temporary-storage warning |
| `APP_PASSWORD` | empty locally | Shared operator access; at least 12 characters in Cloud mode |

## Troubleshooting

| Symptom | Check/action |
|---|---|
| No active chat | Broadcast must currently be live, with chat enabled and accessible. Ordinary uploaded videos and archived chat replay are not live-chat API sources. |
| Invalid key / permission denied | Confirm API enabled, API restrictions, matching project, key type, and content access. Check OAuth expiration if used. |
| Quota/rate errors | Inspect Cloud Console. Stop polling. Wait for the applicable quota reset or choose a supported transport; do not keep restarting permanent errors. |
| Connected, no comments | May be quiet. Inspect connection and last response separately. The server can initially send recent history, not the full broadcast history. |
| Backlog / skipped rows | Warm the model first, reduce other CPU load, or adjust batch/capacity within available RAM. Skipped rows are counted and are not in sentiment percentages. |
| Model load failure | Run `download-model` with internet, verify `HF_HOME`, available RAM/disk, and matching revision. For cached inference use `MODEL_LOCAL_ONLY=true`. |
| `roberta.pooler` unused-weight warning | Observed with this checkpoint's classification loader; local inference tests verify classification output. |
| Another process owns database | Stop the other app instance or choose a different `VIBELENS_DB`. Do not delete the lock file under a running process. |
| Many unsupported messages | Expected under the conservative English policy, especially short or multilingual chat. Do not relabel them neutral. |
| Marker after-window incomplete | Wait for the window and backlog; if collection ended early, that comparison cannot be completed from missing data. |
| Start button still disabled | A run may be draining. Observe state; the dashboard refreshes every two seconds and updates controls when completion is detected. |

This is a local educational application, not a multiuser hosted service. Keep the bind address local. For long, high-volume broadcasts, the full-session DataFrame reads and per-row SQLite writes are deliberate simplicity tradeoffs; use shorter sessions and monitor memory/backlog. There is no summarization, automatic moderation, generated response, topic modelling, or causal inference.
