import argparse
import json
import os
import time

from dotenv import load_dotenv

from .domain import Message, stamp
from .store import Store


def main():
    load_dotenv()
    from .config import configure
    configure()
    parser = argparse.ArgumentParser(description="VibeLens model setup, offline smoke, export, and evaluation")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("download-model")
    sub.add_parser("model-smoke")
    sub.add_parser("demo-smoke")
    export = sub.add_parser("export")
    export.add_argument("session")
    export.add_argument("--output", required=True)
    evaluation = sub.add_parser("evaluate")
    evaluation.add_argument("session")
    evaluation.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.command in ("download-model", "model-smoke"):
        from .sentiment import TransformerAnalyzer
        analyzer = TransformerAnalyzer(revision=os.getenv("MODEL_REVISION", "main"),
            local_only=os.getenv("MODEL_LOCAL_ONLY", "false").lower() == "true")
        start = time.perf_counter()
        analyzer.load()
        print(json.dumps({"model": analyzer.model_id, "resolved_revision": analyzer.revision,
                          "load_seconds": time.perf_counter() - start}))
        if args.command == "model-smoke":
            texts = ["I really love this amazing performance!", "I am very disappointed with this terrible result.",
                     "The broadcast starts at seven this evening."]
            messages = [Message(str(i), text, stamp()) for i, text in enumerate(texts)]
            start = time.perf_counter()
            result = analyzer.analyze(messages)
            elapsed = time.perf_counter() - start
            print(json.dumps({"predictions": {k: v.asdict() for k, v in result.items()},
                              "seconds": elapsed, "messages_per_second": len(messages) / elapsed}, indent=2))
        return
    store = Store(os.getenv("VIBELENS_DB", "storage/vibelens.sqlite3"))
    if args.command == "demo-smoke":
        from .runtime import Manager
        manager = Manager(store)
        try:
            sid = manager.start_synthetic(speed=1000)
            if not manager.run.done.wait(30):
                raise RuntimeError("Offline demonstration did not finish in 30 seconds")
            rows = store.comments(sid)
            assert len(rows) == 36 and store.session(sid)["state"] == "completed"
            assert not any(r["status"] == "pending" for r in rows)
            print(json.dumps({"session": sid, "state": "completed", "messages": len(rows),
                              "mode": "synthetic", "inference": "fixture scores, not transformer inference"}))
        finally:
            manager.close()
    else:
        if not store.session(args.session):
            parser.error("Session not found")
        if args.command == "export":
            result = store.export(args.session)
        else:
            from .evaluation import evaluate
            result = evaluate(store.comments(args.session))
        from pathlib import Path
        Path(args.output).write_text(json.dumps(result, indent=2, ensure_ascii=False))
        print(args.output)


if __name__ == "__main__":
    main()
