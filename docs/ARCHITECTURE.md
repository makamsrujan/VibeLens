# Architecture

```mermaid
flowchart TD
    URL[YouTube URL or ID] --> Discover[Official videos.list discovery]
    Discover --> Stream[Official gRPC streamList collector]
    Poll[Optional official REST polling] --> Inbox
    Stream --> Inbox[SQLite durable inbox + atomic checkpoint]
    Synthetic[Explicit synthetic sample] --> Inbox
    Replay[Saved predictions + virtual clock] --> Inbox
    Inbox --> Dedup[Unique session ID + message ID]
    Dedup --> Queue[Bounded queue]
    Queue --> Worker[One inference worker / small batches]
    Queue --> Overflow[Overflow stored as skipped]
    Worker --> Language[Non-text and conservative English gate]
    Language --> Model[Cached local RoBERTa / or explicit fixture adapter]
    Model --> Predictions[SQLite predictions + scores + revision + timings]
    Predictions --> Aggregation[pandas publication-time windows]
    Aggregation --> UI[Streamlit timed fragment + Plotly]
    UI --> Markers[SQLite announcement markers]
    Markers --> Aggregation
    UI --> References[Manual held-out reference labels]
    References --> Metrics[Precision / recall / F1 / confusion matrix]
```

`youtube.py` handles validation, discovery, official transports, permanent/transient error mapping, continuation, and retry. The generated `proto/` client follows Google's streaming guide. No scraper or unofficial chat library is involved.

`runtime.py` owns the collector, queue, worker, stop events, and playback clock. A single cached `Manager` is shared by browser reruns/tabs. A per-database OS lease prevents duplicate application processes. One active run is allowed; it must finish draining before another starts. The transformer analyzer is reused by the manager and loads its weights once. Threads never call Streamlit UI APIs.

`store.py` creates short-lived SQLite connections in the calling thread. WAL allows simultaneous dashboard reads and serialized writes. Foreign keys and transactional page ingestion ensure row uniqueness and a durable checkpoint. The queue is bounded; the durable inbox is on disk and is not a second unbounded RAM queue.

`sentiment.py` separates English handling and transformer inference from explicit fixture/saved-score analysis. `aggregation.py` implements half-open UTC windows and missing-data rules. `evaluation.py` separates held-out class metrics from abstention coverage. `app.py` presents these results; timed reruns do not start workers.

Session lifecycle:

```mermaid
stateDiagram-v2
    [*] --> starting
    starting --> running
    running --> stopping: Stop / collector finishes / permanent error
    stopping --> stopped: user stop + queue drained
    stopping --> completed: synthetic or replay finished
    stopping --> ended: confirmed broadcast end
    stopping --> error: terminal API or worker failure
    starting --> interrupted: process restarted
    running --> interrupted: process restarted
    stopping --> interrupted: process restarted
```

`connection` is independent of lifecycle: connecting, connected, reconnecting, playback, error, disconnected. A stream waiting quietly remains connected. Processing pending, excluded, and skipped counts are independent of connection. A terminal state is published only after the collector exits and the inference worker finishes. Abrupt interruption preserves committed rows and marks unfinished processing failed on the next app start.

No author/channel/profile information is persisted. Predictions are attached to comment rows rather than a separate one-to-one table to keep the schema understandable. Session metadata, markers, human references, source provenance, and checkpoints remain explicit.
