# Third-party notices

## Google YouTube streaming protocol

Source: Google for Developers, [Streaming Live Chat](https://developers.google.com/youtube/data/live/streaming-live-chat), retrieved 2026-11-27.

The vendored `vibelens/proto/stream_list.proto` is derived from Google's published code sample, provided under the Apache License, Version 2.0. The required standard Duration import was added, and Python stubs were generated with grpcio-tools 1.76.0 with a package-relative import adjustment. The service interface is otherwise unchanged. A copy of the license is provided in `docs/LICENSE-APACHE-2.0.txt`.

## Cardiff NLP sentiment model

Model: `cardiffnlp/twitter-roberta-base-sentiment-latest` by Cardiff NLP. Model card and weights: <https://huggingface.co/cardiffnlp/twitter-roberta-base-sentiment-latest>. License: [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). Weights are downloaded separately to the ignored local cache; they are not part of the source distribution. This application uses the model without fine-tuning and applies model-card mention/URL normalization. Model outputs are not endorsed by the authors.

Reference: Loureiro et al., “TimeLMs: Diachronic Language Models from Twitter,” ACL 2022. See the model card for the authors' full citation and training details.

Other installed dependencies retain their respective licenses in their installed distributions.
