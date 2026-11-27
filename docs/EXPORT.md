# Export format: vibelens-session-v1

UTF-8 JSON, one object per export. UTC timestamps use ISO 8601 with explicit offsets. `null` is distinct from zero or an empty object. JSON is used rather than CSV so all three scores, provenance, markers, and session settings are preserved without spreadsheet formula interpretation.

| Top-level field | Meaning |
|---|---|
| `format` | `vibelens-session-v1` |
| `exported_at` | UTC export timestamp |
| `session` | Session row: ID, live/replay/synthetic mode, source link/provenance, title, video ID if applicable, lifecycle/connection/detail, start/end, publication-time cursor, last response, checkpoint, model/revision, JSON-encoded `settings` |
| `comments` | Comment/prediction records, ordered by publication time and message ID |
| `markers` | ID, session ID, short label, UTC marker timestamp |

Comment fields include `message_id`, `text` (original), `normalized` (model input), `kind`, `published_at`, `received_at`, `processed_at`, `status`, `label`, `scores` (object keyed by negative/neutral/positive), `language`, `reason`, `model_id`, `revision`, `inference_ms`, `queue_delay_ms`, `publication_delay_ms`, optional `fixture`, `reference_label`, and `reference_split`.

`queue_delay_ms` is the historical column name for **receipt-to-result latency**, including queue wait, language checks, first model load when relevant, and inference. It is not queue wait alone. `publication_delay_ms` is publication-to-result elapsed time; in replay/synthetic mode old original timestamps make it unsuitable as a live latency metric. The dashboard shows publication delay only for live sessions. `inference_ms` is batch tokenization + forward time divided by the number of inferred comments, excluding language checks and loading. Replay retains originating inference timing; it is not a new throughput measurement. Fixture inference time is zero.

Processing statuses: `classified` is eligible for class percentages; `uncertain`, `unsupported`, `non_text`, `failed`, `skipped`, and `pending` are not. A saved uncertain prediction may have a top `label` and three `scores` without being eligible. Excluded or failed messages can have no label/scores. All stored non-text events have empty text under the text-only collection policy.

Reference splits are `dev` and `test`. No reference label means unlabelled. Evaluation exports are separate JSON reports with labelled/evaluated counts, coverage, exclusions by status, label order, per-class and aggregate metrics, and a confusion matrix. No evaluated rows yields `null` metrics rather than fabricated zeros.
