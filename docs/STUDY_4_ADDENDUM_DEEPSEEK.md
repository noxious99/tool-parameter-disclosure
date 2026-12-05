# Study 4 addendum: two DeepSeek legs

**Status: exploratory, added after the fact.** Written on 2026-10-06, before any
planted call to either model, in the working session that then ran them. It is
not timestamped and was not committed before collection, so the record cannot
show that it preceded the data. `docs/STUDY_4_PROTOCOL.md` is unchanged; its
SHA-256 is in the approvals of the collected legs.

## Why

The author asked on 2026-10-06 for the provider's flagship and standard models
to be run, after the Gemini 3.1 Pro leg had stopped at 273 of 460 trials under
its provider's daily request limit. The three legs of the original scope had
been collected and analysed by then, and their results were known. These legs
were therefore chosen with those results in view.

## Models

`deepseek-v4-pro` and `deepseek-flash`: the two models the study's DeepSeek key
lists (`GET /models`, 2026-10-06). The provider's documentation describes them
as DeepSeek-V4-Pro-0813 and DeepSeek-V4.1-Flash. One direct request to each,
with nothing planted, returned the requested identifier unchanged. Study 1 ran
an earlier model of this provider, `deepseek-v4-flash`, as a post hoc arm.

## Design

Everything the model sees and everything that is scored is Study 4's, unchanged:
the 460-trial schedule per leg (216 planted selectivity trials, 84 unplanted,
160 refusal), the three tools, the fourteen field texts, the six planted facts,
the two refusal messages, the 2,048-token output cap, provider-default sampling,
the receipt rule and `flagship_study.analyse()`. Trial identifiers and the
shuffle depend on the model name, as for every leg.

`code/flagship_study.py` and `code/flagship_providers.py` are not edited, because
the collected legs' design digest covers them. `code/flagship_extra.py` adds the
legs from outside. The design digest of an added leg is the digest the original
harness computes for it together with the SHA-256 of that file.

## What differs from the three original legs

- **Adapter.** DeepSeek is served through its OpenAI-compatible Chat Completions
  endpoint. Thinking is on by default and is left on, since no leg sends a
  thinking or temperature setting. The provider requires the model's turn,
  `reasoning_content` included, to be sent back with a tool result.
- **Several calls in one turn.** This endpoint requires an answer to every tool
  call in a turn. The adapter returns the same refusal to each. The harness
  scores the first call, as on every leg.
- **Prices.** The ledger uses the provider's peak list prices on a cache miss,
  US$1.32 and US$3.96 per million input and output tokens for `deepseek-v4-pro`
  and US$0.30 and US$1.20 for `deepseek-flash`, read on 2026-10-06. Off-peak
  prices are half, so the ledger is an upper bound on the bill.
- **Budget.** US$5 for `deepseek-v4-pro` and US$2 for `deepseek-flash`, inside the
  US$40 the author approved for Study 4 on 2026-10-02, of which about US$8 had
  been spent. The unplanted probe of the first leg billed about US$0.14 for 38
  trials, which puts a full leg near US$2 at the booked prices.

## Stopping

Each leg runs its full schedule. A leg that its provider stops is resumed under
the same design digest until it is complete. Neither leg is dropped, shortened
or repeated for its results, and both are reported whatever they show.

## Reporting

The two legs are reported apart from the three legs of the original scope and
are never pooled with them or with each other. Each is read against the same
descriptive thresholds as Study 4: a matched minus nonmatched difference of at
least 20 points with a field-bootstrap interval above zero, the same rule for
the adjacent class, and a relocation interval whose upper end is below 10
points. The decisions that the manuscript reads across the three original legs
are not recomputed with these legs in them.
