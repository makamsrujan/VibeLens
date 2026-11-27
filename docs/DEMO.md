# Five-minute college presentation

**Before presenting:** install dependencies; run the tests. For actual NLP inference, download weights, run `model-smoke`, and enable local-only loading. Start Streamlit. The fixture-only demo remains available without any model or API credentials.

**0:00 — Problem.** “This project measures the sentiment expressed in incoming live-chat comments. It does not measure every viewer's feelings or prove that an announcement caused a change.” Show the data-source indicator.

**0:30 — Start.** Select Synthetic demonstration, 10× speed, and Start monitoring. State explicitly whether the demonstration uses handwritten fixture scores or real downloaded RoBERTa inference. Do not call synthetic chat live YouTube data.

**1:00 — Inspect.** Show positive/neutral/negative percentages and their eligible comment counts. Explain why unsupported and uncertain messages are excluded. Switch among 60 seconds, five minutes, and the whole session. Point out the deliberately empty minute and its missing-data gap.

**1:45 — Mark.** During playback, enter “Presentation announcement” and press Mark this moment. In Broadcast moments select 15 or 30 seconds. Explain collecting-data and insufficient-data states. The included marker at virtual 12:04 UTC has data on both sides for the default 60-second comparison once playback progresses far enough.

**2:30 — Evidence.** Open Comment inspector. Inspect a negative comment, a non-English exclusion, and the uncertain fixture. Explain that a 0.85 score is a model output (or a handwritten fixture in the default demo), not 85% guaranteed correctness or sentiment intensity.

**3:00 — Save and replay.** Stop collection, reopen the saved session, then replay at 30×. Show REPLAY mode and synthetic provenance. Original timestamps and predictions are retained; no new live comments are claimed. Export the full session JSON.

**3:45 — Evaluation.** Stop replay, return to the original saved session, label a comment, and show how a held-out test set would generate precision/recall/F1 and a confusion matrix. State that this tiny demonstration is not an accuracy study. Explain independent labelling, a fixed threshold, test isolation, and coverage.

**4:30 — Architecture and limitations.** Show the architecture diagram: collector → durable inbox → bounded queue → local model → SQLite → dashboard. Explain backlog, skipped counts, reconnect tokens, and message-ID deduplication. Mention sarcasm, mixed language, target ambiguity, and the need for actual live verification.

**If showing YouTube:** run the separate live acceptance checks first. Use a suitable active public broadcast and valid credentials, select YouTube live, paste its URL, and monitor real messages. Never switch a synthetic indicator to live for presentation purposes.
