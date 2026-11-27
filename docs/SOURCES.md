# Official sources consulted before implementing integrations

Reviewed on 2026-11-27. The project deliberately pins compatible library versions instead of assuming the newest major release matches earlier examples.

- [Google Streaming Live Chat Python guide](https://developers.google.com/youtube/data/live/streaming-live-chat): gRPC endpoint, service, proto, API-key/OAuth metadata and continuation client setup.
- [Google streamList reference](https://developers.google.com/youtube/data/live/reference/rest/v3/liveChatMessages/streamList): streaming, reconnect token, initial history, error semantics, and quota information.
- [Google liveChatMessages.list reference](https://developers.google.com/youtube/data/live/reference/rest/v3/liveChatMessages/list): explicit polling fallback and required minimum interval.
- [Google videos.list reference](https://developers.google.com/youtube/data/reference/rest/v3/videos/list): livestream metadata discovery.
- [Google authorization guide](https://developers.google.com/youtube/data/guides/authentication): public API keys and user-authorized OAuth access.
- [Cardiff NLP model card](https://huggingface.co/cardiffnlp/twitter-roberta-base-sentiment-latest): English applicability, three-label mapping, mention/URL preprocessing, training context, and attribution.
- [Transformers 4.57.1 Auto classes](https://huggingface.co/docs/transformers/v4.57.1/en/model_doc/auto) and [model loading](https://huggingface.co/docs/transformers/v4.57.1/en/main_classes/model): local model/tokenizer loading and model revision controls.
- [PyTorch 2.9 inference mode](https://docs.pytorch.org/docs/2.9/generated/torch.autograd.grad_mode.inference_mode.html): local inference context.
- [Streamlit 1.51 fragments](https://docs.streamlit.io/1.51.0/develop/api-reference/execution-flow/st.fragment): periodic independent dashboard refresh; lifecycle kept outside presentation reruns.
- [pandas aggregation documentation](https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.resample.html): time series aggregation reference. Implementation uses explicit UTC groupby and complete minute reindexing.
- [Plotly line charts](https://plotly.com/python/line-charts/): sorted time axes and line presentation. Missing minutes are retained as NaN with `connectgaps=False`.

## Protocol provenance and reproduction

`vibelens/proto/stream_list.proto` is Google's code sample from the Python streaming guide, retrieved 2026-11-27. The sample references `google.protobuf.Duration` without importing its definition. This project adds `import "google/protobuf/duration.proto";` so protoc can compile it. The generated Python gRPC module also uses a package-relative import. No wire field numbers, enum values, or service paths are changed.

To regenerate with the development dependencies installed:

```bash
python scripts/generate_proto.py
```

Google's code samples are licensed under Apache License 2.0. Attribution and license are included in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md). The model's CC BY 4.0 terms are separate from application and protocol code.

## Streamlit Cloud and laptop launcher update (2026-11-27)

Deployment-specific official references, CPU dependency resolution, secrets setup, model caching, and hosted storage limitations are recorded in [STREAMLIT_CLOUD.md](STREAMLIT_CLOUD.md). The local launcher uses Python standard-library venv/subprocess; it does not install model weights into the source distribution.
