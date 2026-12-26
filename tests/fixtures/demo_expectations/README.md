# Demo detection expectations

JSON cases for `tests/test_demo_detection_harness.py`.

Each case names an explicit gather source (in-repo path, synthetic excerpts dir, or a negative-only stage). No case assumes a folder named `ANET Demos`. Optional overrides use env vars only to point gather at a checkout of a folder in https://github.com/adthomps/anet-demo-samples. In-repo `examples/` folders used by these cases are local test fixtures. They are not that sample-demo set.

Expectations are grounded in what `gather_anet_excerpts` / `inventory_anet_integration` return from the code on disk — not README labels alone, and not sample values as merchant answers.

Demo material stays outside the guidance catalog.

A green scored-harness run is a local scorecard only. It is not sample-demo proof and it is not Sandbox proof.

The end-to-end eval in `tests/eval/` extends this schema (product, platform, language, companions, workstreams, open questions, forbidden values) and reuses some of these fixture folders; see `tests/eval/README.md`.
