# Real-Time Social Media Sentiment Analysis Using NLP and Python: YouTube Live Chat

## Abstract

VibeLens is a local educational application for examining sentiment expressed in YouTube live-chat messages over time. It combines official live-chat collection, an English-focused pretrained transformer, bounded background processing, SQLite persistence, and an automatically updating Streamlit dashboard. Users can mark broadcast events, compare comment sentiment in nearby windows, revisit sessions, replay saved predictions, annotate references, and export evaluation evidence. The completed implementation was tested with mocked YouTube responses, synthetic data, actual locally downloaded transformer weights, and browser interaction. Actual YouTube service access and held-out live-chat accuracy were not verified because the required credentials, suitable broadcast, and independently labelled dataset were unavailable.

## Problem and scope

Fast-moving live chat is difficult to follow manually. A stream of positive, neutral, and negative message labels can reveal how the observed conversation changes. The project focuses on message-level sentiment and transparent denominators. It does not summarize chat, generate replies, model topics, moderate users, establish factual truth, identify every comment's target, or infer the feelings of all viewers.

A useful result must distinguish absent data from neutral sentiment, a quiet collector from a failed connection, uncertainty from a firm classification, and synthetic/replayed messages from live observations. These distinctions are built into the interface and storage model.

## Objectives

1. Discover active live chat using the official YouTube API and consume its streaming transport.
2. Run English sentiment inference locally, preserving model identity, original text, normalized input, and all class scores.
3. Process and persist messages without duplicate counting, with visible backlog and overflow accounting.
4. Visualize publication-time sentiment proportions and counts, including missing intervals.
5. Compare windows around user-labelled markers without claiming causation.
6. Support safe stop, saved inspection, replay, export, deletion, reference annotation, and held-out evaluation.
7. Document what was verified and what remains unverified.

## Background and NLP approach

The initial classifier is Cardiff NLP's `twitter-roberta-base-sentiment-latest`. Its model card describes an English tweet-based model and maps label IDs 0, 1, and 2 to negative, neutral, and positive. VibeLens validates the actual model configuration before inference. This choice uses a pretrained social-text model without training from scratch; transfer from tweets to YouTube chat still requires evaluation.

Text normalization follows the model card: mentions become `@user`; URL tokens become `http`. Negation, emojis, case, and punctuation are preserved. The tokenizer pads small batches dynamically and truncates at 512 tokens. PyTorch executes the model in evaluation and inference mode. Softmax produces three model scores, and a maximum score below the configurable threshold (default 0.60) results in `uncertain`. These outputs are not established calibrated probabilities or a measure of sentiment intensity.

A conservative language gate excludes non-Latin script, known Hindi/Kannada romanized cues, very short text with fewer than three alphabetic words, and detector results below the English policy threshold. This is an explicit practical policy with limitations: it rejects some valid English and can miss uncued code-switching or romanization. Such exclusions are recorded and never counted as neutral. Non-text events and empty messages are also excluded.

## Design and implementation

See the [architecture diagram](ARCHITECTURE.md). The main flow is:

```text
URL → videos.list → activeLiveChatId → official streamList collector
    → transactional SQLite inbox + checkpoint → bounded queue
    → English gate + local RoBERTa → saved predictions
    → pandas windows → Streamlit / Plotly dashboard
```

Collection uses Google's documented gRPC protocol and TLS endpoint, with API-key or existing OAuth-token metadata. Public read access starts with an API key. Explicit REST polling is available as a fallback and respects the returned interval. No scraper is used. A response checkpoint advances only in the transaction that durably stores its messages. The session/message-ID primary key removes retransmissions after reconnect.

The dashboard prepares/downloads the model before starting actual analysis. A background collector and one worker separate I/O, inference, persistence, and presentation. A cached manager prevents reruns from launching duplicate workers, and a database process lease prevents a second app process from doing so. A bounded queue defaults to 500 entries; overflow remains stored with `skipped` status. Inference batches default to 16. The interface reports pending counts and delay. SQLite uses WAL and short-lived per-operation connections with foreign keys.

Transient service/network failures use bounded exponential backoff and continuation. Permanent errors stop. End events or explicit offline timestamps produce a final session state. Google's gRPC precondition error cannot distinguish ended from disabled chat, so the application states that ambiguity and stops rather than retrying endlessly. Normal stop cancels collection and drains pending work. Restart recovery marks orphaned sessions interrupted and unfinished messages failed.

The dashboard refreshes through a timed Streamlit fragment. It includes session controls, mode provenance, status, overview windows, per-minute charts with gaps, comment filters, markers, comparisons, annotation/evaluation, and exports. Replay preserves original publication times and saved predictions, passes them through the same queue/storage/aggregation path, and advances a virtual clock through quiet intervals. It is explicitly identified as replay, including the source mode.

## Data and aggregation

The bundled 36-message dataset is entirely synthetic. Its default predictions are handwritten fixtures for deterministic offline demonstrations. The same inputs can instead exercise the actual transformer. Neither version is evidence of accuracy on naturally occurring chat.

Only `status=classified` enters sentiment percentages. For each class, its count is divided by the total eligible count, multiplied by 100. Uncertain, unsupported, non-text, failed, skipped, and pending counts remain separate. Empty windows have missing percentages, not fabricated zero values. Publication timestamps determine all half-open UTC windows. Counts are message-level; author identities and unique-commenter measures are not collected.

Announcement comparisons use `[marker−window, marker)` and `[marker, marker+window)`. They wait for the after-window and pending processing, require at least five eligible comments on both sides, and expose incomplete/insufficient-data states. Missing observations and exclusions can bias the sample. Changes are described as temporal associations, not causal effects.

## Evaluation method

A human can assign reference labels and dev/test splits in the application. A practical study should create independent annotation instructions, collect representative messages across broadcasts, resolve ambiguous labels, reserve a held-out test set before tuning, and report source conditions and class balance. The UI supports labels but cannot enforce independent judgement or prevent an evaluator from inspecting predictions.

Evaluation reports per-class precision, recall, F1, support, macro-F1, and a confusion matrix in negative/neutral/positive order. It measures only eligible classified reference-labelled test messages and reports labelled/evaluated counts, exclusions, and coverage. This makes abstention explicit. Test-set metrics from synthetic or replayed data must not be described as live-chat generalization accuracy.

Receipt-to-result latency includes queueing, language checks, first model load where relevant, and inference. Live publication-to-result latency also includes delivery/history delay. Inference-only throughput excludes language detection and loading. Replay retains original inference timing and does not represent a new inference benchmark.

## Results actually obtained

Verified locally on 2026-11-27, CPython 3.11.15, macOS ARM64:

| Validation | Observed outcome |
|---|---|
| Dependency installation | Pinned core/development environment installed successfully |
| Automated tests | 62 passed; 2 opt-in external tests skipped by default |
| Separate cached transformer test | 1 passed; actual weights loaded locally and reused |
| Source lint | Passed |
| Offline fixture demonstration | 36 messages persisted; completed state; no pending rows |
| Streamlit workflow | Start, marker, stop, annotation, replay, deletion and saved-session inspection passed |
| Browser real-model synthetic demonstration | 36 synthetic inputs: 27 classified, 5 uncertain, 3 unsupported, 1 non-text; zero failed/skipped/pending |
| Model reproducibility | Resolved commit recorded: `3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7` |
| Packaging | Wheel built with sample data and generated official protocol client |
| Real YouTube access | Not performed |
| Held-out live-chat quality metrics | Not available; no accuracy claimed |

In a three-sentence actual model smoke, the constructed positive/negative/neutral examples received those labels. Initial download/load took about 62.88 seconds; the subsequent three-message analyze call took 0.224 seconds (13.42 messages/s including language-detector initialization). In the separate warm browser synthetic run, inference-only throughput was about 48.14 messages/s across 32 inferred comments, with median receipt-to-result delay near 0.032 seconds. These are local observations with different batch/initialization conditions, not comparative benchmarks. They cannot establish production capacity, platform-independent performance, YouTube delivery latency, or accuracy.

The browser sample's eligible messages were 12 positive, 6 neutral, and 9 negative. These distributions describe only these invented inputs and model decisions. See [verification evidence and exact remaining live steps](VERIFICATION.md) and the raw JSON/text artifacts linked there.

## Limitations and threats to validity

Sarcasm, quoted abuse, mixed sentiment, short slang, multilingual/code-switched text, target ambiguity, and domain differences can produce wrong predictions. Model confidence is uncalibrated. Conservative language exclusions and uncertainty thresholds change coverage and may systematically omit audience groups. Frequent commenters can dominate message-level proportions. API initial history is incomplete, and disconnects or overflow can lose observations. Before/after differences have many possible causes and are not an experiment.

Fixture-only demonstrations validate software paths but not inference. Constructed smoke sentences validate real model operation but not held-out quality. Mocked APIs validate client behavior but not current credentials or real-service access. Local timing at modest sample rate does not establish sustained throughput under a busy broadcast. The single-operator database and whole-session DataFrame reads favor student readability over large-scale performance.

## Future work

Collect an ethically handled, independently labelled held-out live-chat dataset and report quality with coverage. Improve and evaluate multilingual/code-switch handling before adding language models. Consider threshold calibration on development data with explicit calibration evaluation, optimized batching for sustained load, paginated reads for long sessions, and OAuth refresh support. Fine-tuning is an optional extension requiring a suitable dataset and evaluation, not part of this implementation.

## References

Current official integration/library sources and third-party attribution are listed in [SOURCES.md](SOURCES.md) and [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md). Installation, API configuration, limitations, and troubleshooting are in the [README](../README.md).

## Deployment and portability update

Streamlit Community Cloud deployment is prepared with CPU-only Linux dependency selection, a secrets template, shared operator sign-in, and explicit temporary-storage disclosure. Model weights are downloaded from Hugging Face and are excluded from Git/source archives. A standard-library launcher provides `python3.11 run.py` (Windows: `py -3.11 run.py`) for local setup and launch. Cloud hosting has not yet been executed; memory capacity and real YouTube access must be validated on the deployed instance. See [the deployment guide](STREAMLIT_CLOUD.md).
