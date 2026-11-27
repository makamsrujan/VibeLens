"""Opt-in external verification; default test runs never contact external services."""
import os
import threading

import pytest


@pytest.mark.model
@pytest.mark.skipif(os.getenv("RUN_MODEL_TESTS") != "1", reason="Set RUN_MODEL_TESTS=1 after downloading weights")
def test_real_local_transformer():
    from vibelens.sentiment import TransformerAnalyzer
    from vibelens.domain import Message, stamp
    analyzer = TransformerAnalyzer(local_only=True)
    messages = [Message("positive", "I really love this amazing performance!", stamp()),
                Message("negative", "I am very disappointed with this terrible result.", stamp()),
                Message("neutral", "The broadcast starts at seven this evening.", stamp())]
    predictions = analyzer.analyze(messages)
    assert all(predictions[k].label == k for k in ("positive", "negative", "neutral"))
    assert len(analyzer.revision) == 40
    loaded_model = analyzer.model
    analyzer.analyze(messages)
    assert analyzer.model is loaded_model


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="Explicit live credentials and active chat required")
def test_actual_live_discovery_and_stream():
    from dotenv import load_dotenv
    load_dotenv()
    from vibelens.youtube import YouTubeClient
    assert os.getenv("LIVE_VIDEO_ID"), "Set LIVE_VIDEO_ID to a suitable active public broadcast"
    client = YouTubeClient(os.getenv("YOUTUBE_API_KEY", ""), os.getenv("YOUTUBE_OAUTH_TOKEN", ""))
    stop = threading.Event()
    timer = threading.Timer(45, lambda: (stop.set(), client.close()))
    responses = []
    try:
        _, _, chat = client.discover(os.environ["LIVE_VIDEO_ID"])
        timer.start()
        for response in client.responses(chat, None, stop):
            responses.append(response)
            break
        assert responses, "No streaming response within 45 seconds; a quiet stream is inconclusive"
    finally:
        timer.cancel()
        client.close()
        client.dispose()
