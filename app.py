"""Run with: streamlit run app.py"""
import json
import os
from datetime import timedelta

from dotenv import load_dotenv

# Read Cloud secrets before libraries initialize their Hugging Face cache paths.
load_dotenv()
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from vibelens.config import configure
from vibelens.youtube import YouTubeError, video_id

try:
    cloud_mode = configure(st.secrets)
except (FileNotFoundError, StreamlitSecretNotFoundError):
    cloud_mode = configure()
except ValueError as exc:
    st.error(str(exc))
    st.stop()

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from vibelens.aggregation import overview, timeline, comparison
from vibelens.domain import LABELS, EXCLUDED, TERMINAL, moment, stamp
from vibelens.evaluation import evaluate
from vibelens.runtime import Manager
from vibelens.store import Store
from vibelens.access import require_access

st.set_page_config(page_title="VibeLens · Live chat sentiment", page_icon="◉", layout="wide")
# Gate access before opening SQLite or creating any collector/model manager.
require_access(st, cloud_mode, os.getenv("APP_PASSWORD", ""))
st.markdown("""<style>
.stApp {background: #f6f8fb; color: #1d2d42;}
.block-container {padding-top: 2.3rem; max-width: 1400px;}
[data-testid="stSidebar"] {background: #edf2f7; border-right: 1px solid #dce5ee;}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap: .8rem;}
[data-testid="stSidebar"] h2 {font-size: 1.55rem; letter-spacing: -.05em; color: #172b42;}
[data-testid="stSidebar"] h3 {font-size: 1.08rem; color: #263e59;}
[data-testid="stMetric"] {background: #fff; border: 1px solid #e2e9f0; border-radius: 16px;
  padding: 18px 20px; box-shadow: 0 5px 22px rgba(32, 55, 78, .045);}
[data-testid="stMetricLabel"] {color: #64748b; font-size: .84rem;}
[data-testid="stMetricValue"] {color: #192f49; font-size: 1.65rem; font-weight: 650;}
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button {border-radius: 10px; font-weight: 600;}
[data-testid="stBaseButton-primary"] {background: #176b65; border-color: #176b65;}
[data-testid="stBaseButton-primary"]:hover {background: #12554f; border-color: #12554f;}
[data-testid="stTabs"] [role="tablist"] {gap: 1.1rem; border-bottom: 1px solid #dce5ee;}
[data-testid="stTabs"] [role="tab"] {height: 3rem; color: #52677d; font-weight: 600;}
[data-testid="stTabs"] [aria-selected="true"] {color: #176b65;}
h1 {letter-spacing: -.045em; color: #152a42;}
h3 {letter-spacing: -.025em; color: #20364f;}
.eyebrow {font: 700 11px sans-serif; letter-spacing: 2px; color: #167268; margin-bottom: .6rem;}
.mode {border: 1px solid #bde4d9; background: #e7f5ef; color: #176254;
  border-radius: 9px; padding: 9px 14px; font: 700 11px sans-serif; letter-spacing: .08em; margin-bottom: 18px;}
.vl-hero {background: linear-gradient(115deg, #e3f3ef 0%, #eef4fb 70%, #e6eef9 100%);
  border: 1px solid #d4e9e5; border-radius: 20px; padding: 28px 30px; margin-bottom: 1.2rem;}
.vl-hero h1 {margin: 0 0 7px; padding: 0; font-size: clamp(2rem, 4vw, 3rem); line-height: 1.12;}
.vl-hero p {margin: 0; color: #4f6878; font-size: 1rem; line-height: 1.55;}
.vl-brand {font-size: 11px; font-weight: 700; letter-spacing: .14em; color: #59807a; margin-top: -.7rem;}
@media (max-width: 640px) {.block-container {padding-top: 1.25rem;} .vl-hero {padding: 22px 20px;}}
</style>""", unsafe_allow_html=True)


@st.cache_resource
def get_manager(path):
    return Manager(Store(path))


try:
    manager = get_manager(os.getenv("VIBELENS_DB", "storage/vibelens.sqlite3"))
except (RuntimeError, ValueError) as exc:
    st.error(str(exc))
    st.stop()
store = manager.store
if "next_selection" in st.session_state:
    st.session_state.selected = st.session_state.pop("next_selection")

# A valid extension link initializes the existing widgets; it never starts collection.
try:
    initial_video = video_id(st.query_params.get("video", ""))
except ValueError:
    initial_video = ""

with st.sidebar:
    st.markdown("## ◉ VibeLens")
    st.markdown('<div class="vl-brand">LIVE CHAT INTELLIGENCE</div>', unsafe_allow_html=True)
    if os.getenv("APP_PASSWORD") and st.button("Sign out"):
        st.session_state.pop("_operator_access", None)
        st.rerun()
    if cloud_mode:
        st.warning("Cloud demo storage is temporary. Export sessions before leaving; restarts may erase them.")
        st.caption("Authorized operators share one collector and saved data. Signing out does not stop collection.")
    st.divider()
    st.markdown("### Session studio")
    mode = st.selectbox("Data source", ["Synthetic demonstration", "YouTube live"],
                        index=1 if initial_video else 0)
    value = st.text_input("Livestream URL or video ID", value=initial_video, placeholder="https://youtube.com/live/…", disabled=mode != "YouTube live")
    transport = "stream"
    real_model = False
    speed = 10
    if mode == "YouTube live":
        transport_label = st.selectbox("YouTube transport", ["Streaming · recommended", "Polling · explicit fallback"])
        transport = "poll" if transport_label.startswith("Polling") else "stream"
        if transport == "poll":
            st.warning("Polling consumes quota per request and respects the server's polling interval.")
    else:
        speed = st.select_slider("Demo speed", options=[1, 5, 10, 30, 100], value=10)
        real_model = st.checkbox("Use RoBERTa (downloads on first use)", value=False)
        st.caption("Invented messages. Default scores are handwritten fixtures; enabling RoBERTa downloads weights from Hugging Face if needed, then runs inference here.")
    active = bool(manager.run and not manager.run.done.is_set())
    st.session_state.sidebar_active = active
    if st.button("Start monitoring", type="primary", width="stretch", disabled=active):
        try:
            if mode == "YouTube live" or real_model:
                with st.spinner("Preparing RoBERTa from Hugging Face. The first download may take a few minutes…"):
                    manager.analyzer.load()
            with st.spinner("Starting session…"):
                sid = manager.start_live(value, transport) if mode == "YouTube live" else manager.start_synthetic(speed, real_model)
            st.session_state.selected = sid
            st.rerun()
        except (ValueError, RuntimeError, YouTubeError) as exc:
            st.error(str(exc))
        except Exception:
            st.error("Unable to start. Check model download/memory, YouTube credentials, active-chat availability, and network access. On a fresh server, MODEL_LOCAL_ONLY must be false.")
    if st.button("Stop active session", width="stretch", disabled=not active):
        if manager.stop():
            st.success("Collection stopped; queued messages saved.")
        else:
            st.info("Stopping; waiting for inference or the bounded network request to finish.")
        st.rerun()
    st.divider()
    sessions = store.sessions()
    ids = [s["id"] for s in sessions]
    titles = {s["id"]: f"{s['mode'].upper()} · {s['title']} · {s['started_at'][:16]} · {s['id'][:5]}" for s in sessions}
    if ids:
        if st.session_state.get("selected") not in ids:
            st.session_state.selected = ids[0]
        sid = st.selectbox("Saved sessions", ids, format_func=titles.get, key="selected")
        replay_speed = st.select_slider("Replay speed", [1, 5, 10, 30, 100], value=10)
        selected_session = store.session(sid)
        if st.button("Replay saved session", width="stretch", disabled=active or selected_session["state"] not in TERMINAL):
            try:
                st.session_state.next_selection = manager.start_replay(sid, replay_speed)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        confirm_delete = st.checkbox("Confirm deletion of selected session")
        if st.button("Delete local session", disabled=not confirm_delete or selected_session["state"] not in TERMINAL):
            store.delete(sid)
            st.session_state.pop("selected", None)
            st.rerun()
    else:
        sid = None
    st.divider()
    st.caption("Local storage · UTC timestamps\n\nEnglish-focused model · No author profiles collected")

st.markdown("""<div class="vl-hero">
  <div class="eyebrow">YOUTUBE LIVE · SENTIMENT ANALYSIS</div>
  <h1>The pulse of your live chat.</h1>
  <p>Understand the conversation as it unfolds. Track sentiment, explore comments, and revisit key moments.</p>
</div>""", unsafe_allow_html=True)

if sid is None:
    st.info("Start a synthetic demonstration from the sidebar, or connect an active YouTube broadcast.")
    left, right = st.columns([1.25, 1])
    with left:
        st.subheader("A conversation, measured over time")
        st.write("Incoming chat → English language check → local RoBERTa inference → three sentiment classes.")
        st.write("Mark a broadcast moment and compare the comments published before and after it.")
    with right:
        st.subheader("Know what the numbers mean")
        st.write("Percentages count eligible classified messages. Uncertain, unsupported, and failed messages remain visible separately.")
        st.write("No eligible comments means missing data, shown as a dash.")
    st.stop()


@st.fragment(run_every="2s")
def dashboard(session_id):
    session = store.session(session_id)
    if not session:
        st.info("Session was deleted in another browser. Refresh the page.")
        return
    rows = store.comments(session_id)
    now = manager.clock(session_id)
    ended = session["state"] in TERMINAL
    current_active = bool(manager.run and not manager.run.done.is_set())
    if st.session_state.get("sidebar_active") != current_active:
        st.rerun()
    visible_markers = [m for m in store.markers(session_id) if moment(m["at"]) <= now]
    origin = f" · SOURCE: {session['source_mode'].upper()}" if session["mode"] == "replay" else ""
    # Mode is controlled, never derived from user-supplied HTML.
    st.markdown(f'<div class="mode">{session["mode"].upper()} MODE{origin} · ALL TIMES UTC</div>', unsafe_allow_html=True)
    st.subheader(session["title"])
    if session["mode"] == "synthetic":
        st.info("SYNTHETIC DATA · Invented chat. " + ("Actual local transformer inference." if json.loads(session["settings"]).get("analysis") == "transformer" else "Handwritten fixture scores; no model inference or accuracy evidence."))
    if session["mode"] == "replay":
        st.info("REPLAY · Saved predictions through the same queue, storage, aggregation, and charts. Original publication times retained; no new model inference.")
    cols = st.columns(4)
    cols[0].metric("Session", session["state"].capitalize())
    cols[1].metric("Connection", session["connection"].capitalize())
    pending = sum(r["status"] == "pending" for r in rows)
    cols[2].metric("Processing backlog · messages", str(pending))
    delays = [r["queue_delay_ms"] / 1000 for r in rows if r["queue_delay_ms"] is not None and r["status"] not in ("skipped", "failed")]
    cols[3].metric("Median receipt → result", f"{pd.Series(delays).median():.2f}s" if delays else "—")
    if session["detail"]:
        (st.error if session["state"] == "error" else st.caption)(session["detail"])
    st.caption(f"Analysis clock: {stamp(now)[:19]} UTC · Last response: {session['last_response'] or 'none'} · Model: {session['model_id'] or 'waiting for inference'} · Revision: {session['revision'] or 'not loaded'}")
    if pending:
        st.warning("Processing is catching up. Recent sentiment and announcement windows may be incomplete.")
    tabs = st.tabs(["Overview", "Comment inspector", "Broadcast moments", "Reference lab & export"])
    with tabs[0]:
        window = st.radio("Publication-time window", ["Last 60 seconds", "Last five minutes", "Whole session"], horizontal=True)
        duration = {"Last 60 seconds": 60, "Last five minutes": 300}.get(window)
        # Half-open windows; include current instant by advancing end one microsecond.
        summary = overview(rows, now - timedelta(seconds=duration) if duration else None,
                           now + timedelta(microseconds=1))
        metrics = st.columns(3)
        for col, label in zip(metrics, ("positive", "neutral", "negative")):
            percentage = summary["percentages"][label]
            col.metric(label.capitalize(), "—" if percentage is None else f"{percentage:.1f}%",
                       f"{summary['counts'][label]} of {summary['eligible']} eligible messages", delta_color="off")
        st.caption("Denominator: status = classified only. Model scores are not sentiment intensity or guaranteed correctness.")
        excluded = summary["excluded"]
        st.write("Excluded in this window: " + " · ".join(f"{k.replace('_', ' ')}: {v}" for k, v in excluded.items()))
        if summary["eligible"] < 5:
            st.info("Small sample: fewer than five eligible comments. Treat these proportions cautiously.")
        st.markdown("### Sentiment across the broadcast")
        start = min([moment(r["published_at"]) for r in rows] + [now])
        frame = timeline(rows, start, now)
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[.72, .28], vertical_spacing=.08)
        colors = {"positive": "#16745E", "neutral": "#637A9A", "negative": "#BD533C"}
        for label in ("positive", "neutral", "negative"):
            fig.add_trace(go.Scatter(x=frame.minute, y=frame[label], name=label.capitalize(),
                mode="lines+markers", connectgaps=False, line=dict(color=colors[label], width=3),
                hovertemplate="%{x|%H:%M UTC}<br>" + label + ": %{y:.1f}%<extra></extra>"), row=1, col=1)
        fig.add_trace(go.Bar(x=frame.minute, y=frame["count"], name="Eligible count", marker_color="#B0C9C2"), row=2, col=1)
        for marker in visible_markers:
            # Shapes and annotations avoid Plotly datetime add_vline annotation arithmetic.
            fig.add_shape(type="line", x0=moment(marker["at"]), x1=moment(marker["at"]), y0=0, y1=1,
                          yref="paper", line=dict(color="#7160A3", dash="dot"))
            fig.add_annotation(x=moment(marker["at"]), y=1.03, yref="paper", text=marker["label"],
                               showarrow=False, font=dict(color="#7160A3"))
        fig.update_yaxes(range=[0, 100], title_text="Sentiment %", row=1, col=1)
        fig.update_yaxes(title_text="Count", row=2, col=1)
        fig.update_xaxes(title_text="Publication time · UTC", row=2, col=1)
        fig.update_layout(height=420, margin=dict(l=10, r=10, t=35, b=10),
                          legend=dict(orientation="h", y=1.2), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="white")
        st.plotly_chart(fig, width="stretch", key="timeline")
        st.caption("One-minute bins. Breaks in a line indicate no eligible comments, not 0% sentiment. Counts refer to messages, not unique viewers.")
        inferred = [r for r in rows if r["inference_ms"] > 0]
        if inferred and session["mode"] != "replay":
            seconds = sum(r["inference_ms"] for r in inferred) / 1000
            st.caption(f"Inference-only throughput: {len(inferred) / seconds:.2f} messages/s across {len(inferred)} messages (tokenization + forward pass; excludes model load and language gate).")
        if session["mode"] == "live":
            end_to_end = [r["publication_delay_ms"] / 1000 for r in rows if r["publication_delay_ms"] is not None and r["status"] in ("classified", "uncertain")]
            if end_to_end:
                st.caption(f"Median publication → result delay: {pd.Series(end_to_end).median():.2f}s (includes platform delivery and any initial history).")
    with tabs[1]:
        a, b = st.columns(2)
        labels = a.multiselect("Predicted sentiment", list(LABELS), default=list(LABELS))
        statuses = b.multiselect("Processing status", ["classified", *EXCLUDED], default=["classified", *EXCLUDED])
        filtered = [r for r in rows if r["status"] in statuses and (r["label"] is None or r["label"] in labels)]
        inspection = [{"Published · UTC": r["published_at"], "Comment": r["text"], "Status": r["status"],
                       "Sentiment": r["label"], **{f"{k} score": r["scores"].get(k) for k in LABELS},
                       "Language": r["language"], "Reason": r["reason"]} for r in reversed(filtered[-200:])]
        st.dataframe(pd.DataFrame(inspection), hide_index=True, width="stretch")
        st.caption("Showing up to 200 recent matching messages. Full data available in the JSON export. Scores are uncalibrated model outputs.")
    with tabs[2]:
        with st.form("marker-form", clear_on_submit=True):
            marker_label = st.text_input("Announcement or event label", max_chars=100, placeholder="New feature announced")
            if st.form_submit_button("Mark this moment", disabled=ended):
                try:
                    store.marker(session_id, marker_label, stamp(now))
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        seconds = st.select_slider("Seconds before and after", options=[15, 30, 60, 120, 300], value=60)
        st.caption("Windows: [marker − window, marker) and [marker, marker + window). At least five eligible comments per side. Observed association does not establish causation.")
        if not visible_markers:
            st.info("No broadcast markers yet.")
        for marker in visible_markers:
            result = comparison(rows, marker["at"], seconds, now, ended=ended)
            st.markdown(f"#### {marker['label']}")
            st.caption(f"{marker['at']} · {result['state'].upper()}")
            table = []
            for side in ("before", "after"):
                stats = result[side]
                table.append({"Window": side.capitalize(), "Eligible comments": stats["eligible"],
                    **{label.capitalize(): "—" if stats["percentages"][label] is None else f"{stats['percentages'][label]:.1f}%" for label in LABELS},
                    "Excluded": sum(stats["excluded"].values())})
            st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
            if result["state"] == "ready":
                delta = result["after"]["percentages"]["positive"] - result["before"]["percentages"]["positive"]
                st.write(f"Positive share changed by {delta:+.1f} percentage points in these observed comments.")
    with tabs[3]:
        st.markdown("### Human reference labels")
        st.write("Label expressed comment sentiment independently. Use development data to choose thresholds; reserve the test split before tuning. This interface stores labels; it cannot enforce an independent annotation process.")
        candidates = [r for r in rows if r["text"].strip()]
        if candidates:
            by_id = {r["message_id"]: r for r in candidates}
            mid = st.selectbox("Comment to annotate", list(by_id), format_func=lambda k: f"{k[:18]} · {by_id[k]['text'][:85]}")
            st.write(by_id[mid]["text"])
            reference = st.selectbox("Human reference label", ["positive", "neutral", "negative"])
            split = st.selectbox("Dataset split", ["test", "dev"])
            if st.button("Save reference label"):
                store.label(session_id, mid, reference, split)
                st.rerun()
        evaluation = evaluate(rows)
        if evaluation["report"]:
            st.dataframe(pd.DataFrame(evaluation["report"]).T, width="stretch")
            st.write("Confusion matrix · rows: human reference; columns: prediction")
            st.dataframe(pd.DataFrame(evaluation["confusion_matrix"], index=LABELS, columns=LABELS), width="stretch")
        else:
            st.info("No eligible held-out reference-labelled comments to evaluate. No accuracy claim is available.")
        st.caption(f"Test labels: {evaluation['labelled']} · Evaluated: {evaluation['evaluated']} · Exclusions: {evaluation['excluded']}. Uncertain and unsupported comments are excluded from class metrics; coverage is reported separately.")
        if evaluation["coverage"] is not None:
            st.write(f"Evaluation coverage: {evaluation['coverage']:.1%}")
        if session["mode"] != "live":
            st.warning("Synthetic/replay metrics are a workflow demonstration; they do not establish accuracy on live YouTube chat.")
        st.download_button("Export complete session · JSON", json.dumps(store.export(session_id), indent=2, ensure_ascii=False),
                           file_name=f"vibelens-{session_id[:8]}.json", mime="application/json")
        st.download_button("Export test evaluation · JSON", json.dumps(evaluation, indent=2),
                           file_name=f"evaluation-{session_id[:8]}.json", mime="application/json")
    st.divider()
    st.caption("Sentiment expressed in comments ≠ sentiment toward a particular person or announcement. This model cannot establish truth or infer all viewers’ feelings. Short-text language detection and mixed-language screening can be wrong.")


dashboard(sid)
