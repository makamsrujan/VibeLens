# Verification evidence

Verified on **2026-11-27**, macOS ARM64, Python 3.11.15. All times in captured session records are UTC. These checks distinguish synthetic fixtures, actual local model inference, mocked APIs, and real external services.

| Check | Result | Evidence / limits |
|---|---|---|
| Install pinned core + development dependencies | Passed | Fresh `.venv`, all declared packages installed together |
| Default automated suite | **62 passed, 2 skipped** | [current pytest output](evidence/deployment-pytest.txt); external model/YouTube tests are skipped unless explicitly enabled |
| Optional actual model test | **1 passed, 1 deselected** | `RUN_MODEL_TESTS=1 MODEL_LOCAL_ONLY=true ... pytest -q tests/test_optional_integration.py -m model`; tested cached model reuse and smoke labels |
| Source lint | Passed | `ruff check app.py vibelens tests scripts --exclude '*_pb2*.py'` |
| Fixture-only offline CLI smoke | Passed | 36 rows persisted, completed state, no pending rows; no YouTube credentials or model inference used |
| Actual model download + local inference | Passed | [model smoke JSON](evidence/model-smoke.json) |
| Browser synthetic session with actual transformer inference | Passed | [saved evidence](evidence/synthetic-transformer.json), [dashboard](evidence/dashboard.jpg), [timeline](evidence/timeline.jpg) |
| Streamlit controls | Passed | AppTest exercised initial load, start, marker creation, stop, annotation, replay, deletion, and reopening the remaining session |
| Browser periodic refresh | Observed | Chat counts and proportions changed automatically during 10× synthetic playback, then session completed and Start became available |
| Wheel packaging | Built | Synthetic data, proto, and generated Python clients included in wheel; primary dashboard instructions run from source checkout |
| Actual YouTube discovery or streaming | **Not performed** | No credentials and suitable active livestream were supplied |
| Held-out live-chat accuracy evaluation | **Not performed** | No independently labelled held-out collected dataset available; no accuracy claim |

The 62 default tests include URL validation, missing/inactive chat, deduplication after reconnect, continuation token use, atomic checkpoint rollback, bounded backoff, permanent errors, polling interval compliance, generated gRPC wire conversion, non-text/end events, language exclusions, label mapping, uncertainty handling, window boundaries, missing timeline intervals, marker readiness, evaluation coverage, saved-state reopening, queue overflow accounting, duplicate-worker prevention, draining stop, late-stop races, inference failures, process leases, crash recovery, replay fidelity, playback clocks, and application controls. Mocked APIs do not establish live service compatibility.

## Measured local inference

Model: `cardiffnlp/twitter-roberta-base-sentiment-latest`, resolved commit `3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7`.

Three constructed smoke sentences produced positive, negative, and neutral predictions respectively. Initial download/load took approximately **62.88 seconds**. The following analyze call took **0.224 seconds** for three messages, approximately **13.42 messages/s**, including the initial language-detector work. Tokenization + forward inference alone averaged **12.73 ms per message** in that small batch. These are single local smoke measurements, not a controlled performance benchmark or accuracy estimate.

A separate browser run used **36 synthetic inputs and actual local inference** at 10× playback. Results: **27 classified**, **5 uncertain**, **3 unsupported**, **1 non-text**, **0 failed**, **0 skipped**, **0 pending**. Eligible counts: **12 positive**, **6 neutral**, **9 negative**. The 32 model-inferred comments (including uncertain predictions) yielded about **48.14 messages/s inference-only throughput**; median receipt-to-result delay was about **0.032 seconds**. This low-rate fixture replay includes varying batch sizes and a warm local environment. It does not estimate YouTube delivery latency, sustained high-load capacity, or generalization quality. No publication-to-result live delay is reported for historical synthetic timestamps.

## Remaining real YouTube acceptance procedure

1. Activate `.venv`. Copy `.env.example` to `.env`, set a valid `YOUTUBE_API_KEY`, enable the API in its project, and leave `YOUTUBE_OAUTH_TOKEN` empty for public-key testing. Download the model. Use the resolved commit above if reproducing this build.
2. Select a currently active public livestream that permits API access and has chat enabled. A standard upload or ended live archive is unsuitable. Record the video ID, UTC start/end of the check, transport, and redacted credential/project type; never record the key/token itself.
3. Run the separate external transport test, replacing the placeholder with that 11-character video ID:

   ```bash
   RUN_LIVE_TESTS=1 LIVE_VIDEO_ID=REPLACE_WITH_ID python -m pytest -q -m live
   ```

   It must receive an actual official streaming response within 45 seconds. A quiet stream with no response is inconclusive. This is a transport smoke, not the whole application acceptance test.

4. Start `streamlit run app.py --server.address 127.0.0.1`, choose **YouTube live → Streaming**, paste that URL/ID, and press Start. Confirm the video title and **LIVE** indicator, a connected collector, actual incoming messages, all three stored scores on eligible rows, and the resolved revision. Compare a few publication timestamps/texts with the actual broadcast chat; initial history may contain recent past messages.
5. Allow automatic updates for several minutes. Capture positive/neutral/negative counts, exclusions, backlog, receipt-to-result delay, publication-to-result delay, and throughput. Inspect whether initial history dominates short windows. Export the session JSON.
6. Add a labelled announcement marker. Wait through a selected 60- or 120-second after-window and the processing backlog. Confirm collecting-data, ready/insufficient-data states, counts, half-open timestamp boundaries, and lack of a causal claim.
7. Briefly interrupt network access during this local test, then restore it. Observe reconnect/backoff, continuation, and no duplicate message-ID counts in the exported session. A longer outage may exhaust five retries; start a new session in that case. Do not interpret that as successful recovery.
8. Stop. Verify the final state only appears after draining, then reopen and replay the saved session. Verify **REPLAY** mode with live source provenance and unchanged publication times/scores. Export and check duplicate IDs, statuses, markers, and model revision.
9. On a test broadcast you control, end the broadcast and verify a terminal `ended` state when confirmed by an event/response; if gRPC returns its ambiguous precondition error, verify the explicit ended-or-disabled terminal explanation and no retry loop. Test disabled chat or access denial only where a suitable controlled broadcast is available. Invalid credential/quota handling already has mocked coverage; do not deliberately burn quota to provoke exhaustion.
10. If streaming is unavailable in the actual environment, explicitly select Polling, repeat the collection/stop checks, and document fallback usage plus server-returned intervals and quota consumption. Success under polling does not establish gRPC streaming verification.
11. For quality evaluation, independently label a representative held-out collected set, freeze thresholds using a separate dev set, and export per-class precision/recall/F1, macro-F1, confusion matrix, sample counts, coverage, and exclusions. Do not present the three smoke sentences or invented fixtures as an accuracy study.

Attach evidence from this procedure before describing YouTube end-to-end integration as live-verified.

## Streamlit Cloud and clone-and-run preparation

The deployment update adds root `requirements.txt` (Linux CPU PyTorch), early Streamlit secrets configuration, a shared operator-password gate required in Cloud mode, a temporary-storage warning, and a source-only upload archive. `python3.11 run.py` bootstraps the local environment and starts Streamlit; no activation is required. The 62-test suite now also covers configuration precedence/type handling, fail-closed Cloud access before SQLite opens, correct/incorrect password and sign-out behavior, archive contents, and repeat/failed dependency installation.

A Linux x86_64/Python 3.11 dependency resolution selected `torch==2.9.1+cpu` with no `nvidia-*` packages. The separate real cached-model test passed again. These checks do not establish actual Cloud runtime memory fit or live YouTube connectivity. See [STREAMLIT_CLOUD.md](STREAMLIT_CLOUD.md) for deployment and acceptance instructions. No GitHub repository was pushed and no Cloud app was deployed during preparation.

A source-only ZIP was also extracted into a fresh temporary directory on macOS ARM64. Running `python3.11 run.py --install-only` created a new environment and installed the runtime dependencies successfully; a second run reused setup. The clean-copy Streamlit AppTest started/stopped the fixture demonstration and saved the session without a `models/` directory. The actual launcher started a local server on port 8502, whose health endpoint returned `ok`; that temporary server was then stopped. No weights were bundled or downloaded during fixture-only setup/use. Windows and Linux execution remain unverified.
