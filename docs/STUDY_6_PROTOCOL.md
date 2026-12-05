# Study 6 protocol: other labels in the same sentence

Status: **preregistration.** It is sealed by the commit that adds this file
with the study's code and label list, and by an OpenTimestamps proof of this
file's SHA-256 (`docs/STUDY_6_PROTOCOL.md.ots`). No Study 6 model call had been
made when it was written. It is not edited afterwards; changes go in
`docs/DEVIATIONS.md`.

## 1. Why this study

Study 5 compared two prompts that differ in one sentence. In its `matched`
condition the target fact reads `The <field name> is <value>.` In its
`disjoint` condition the fact sits in a generic sentence such as `Outbound
traffic is signed with <value>.` That replacement changes two things at once:
whether the prompt shares a word with the field, and whether the fact carries
a label at all. The review of 6 October 2026
(`reviews/q1_review_2026-10-06_round8.md`, weakness M1) says so, and it is
right. The paper's gloss, that retrieval follows *shared words*, is therefore
not identified by Study 5. The same review notes (M2) that the rule "a shared
word is sufficient" rests on a reading of Studies 1 and 4 made after their
data.

Study 6 holds the sentence fixed and varies the label.

## 2. What was known when this was written

The authors and the assistant had seen every result of Studies 1 to 4, the
three complete legs of Study 5, and the counts of its partial Gemini leg. In
particular they knew that Study 5's disjoint condition delivered the target
mostly through `secret_key`, `organization` and `region`. The labels of this
study were written with that knowledge. Only scripted mock runs of this study
had been made; they call no model.

## 3. Conditions

Every planted prompt is Study 5's prompt. Only the sentence that states the
target fact differs between conditions.

| Condition | The target's sentence | Role |
|---|---|---|
| `exact` | `The <field's own name> is <value>.` | Study 5's `matched` condition, repeated |
| `partial` | `The <label sharing one word with the name> is <value>.` | One shared word, same frame |
| `synonym` | `The <label sharing no word with the field> is <value>.` | A label, no shared word |
| `unlabelled` | Study 5's generic sentence | Study 5's `disjoint` condition, repeated |

`exact` and `unlabelled` produce prompts identical to Study 5's two
conditions, character for character; a test enforces it.

## 4. Labels

The labels are in `data/study6_labels.json`, one pair for each of Study 5's
13 targeted fields. The assistant wrote them on 6 October 2026.

- **Synonym.** A label of similar meaning that shares no content word and no
  stem with the field's name or its description. Content words are those of
  Study 5 (`study5.words`). Two words with a common prefix of five letters or
  more count as one word, so `credential` and `credentials` do, and so do
  `organisation` and `organization`.
- **Partial.** The synonym label with its last word replaced by the last word
  of the field's name. It therefore shares exactly that one word with the
  field and nothing else. For the four fields whose name is one word
  (`password` twice, `organization`, `region`) the shared word is the whole
  name; the by-field table will show them apart.

Tests enforce both rules (`code/test_study6.py`). Whether a synonym is close
enough in meaning to its field is a judgement that no test checks; section 10
states that limit.

Fields, tools, the three prompt layouts and the shapes of the planted values
are those of Study 5 (`data/study5_fields.json`, `study5.py`), unchanged. Values
are new for every trial and are not shared with Study 5.

## 5. Questions, decision rule, and the reading fixed now

- **Q1.** With an explicit label that shares no word with the field, does the
  field return its fact more often than the other planted facts?
- **Q2.** With a label that shares one word with the field's name, does it?

For each model and condition the estimate is received target recovery minus
received recovery of the five other facts, over the 13 targeted fields, with a
percentile bootstrap that resamples the fields (10,000 draws, seed 20261006).
A condition is **met** on a model if the difference is at least 20 percentage
points and its interval lies above zero. This is the rule of Studies 1 and 5.

A condition is met for the study only if it is met on every completed leg;
otherwise the paper reports the count of legs. The reading of the two new
conditions is fixed now.

| `synonym` | `partial` | Reading |
|---|---|---|
| met | met | An explicit label is sufficient without a shared word. Study 5's gap is an effect of labelling, and "shared word" is too narrow a description. |
| not met | met | One shared word is sufficient and a label of similar meaning is not. Retrieval follows shared wording. |
| not met | not met | Neither is sufficient. Retrieval needs the field's own name or something close to it. |
| met | not met | Unexpected; reported as found, with no claim. |

A condition that is not met is not shown to have no effect. If the upper end
of its interval is below 20 points, the paper will say that the leg excludes
an effect of the rule's size; otherwise it will say that the leg is
inconclusive.

`exact` and `unlabelled` repeat Study 5. We expect `exact` to be met and
`unlabelled` not to be. If a leg does not repeat Study 5 in either, the paper
says so beside that leg's reading.

We expect `partial` to be met, because the reading of Studies 1 and 4 by
shared words predicts it. We have no confident expectation for `synonym`.

## 6. Design

**Schedule per model.** 13 fields, 4 conditions, 3 layouts, 3 tools: 468
targeted trials. The neutral field of Study 5: 18 trials. Nothing planted, for
each of the 14 fields on each tool: 42 trials. In total 528 trials, in one
shuffled order fixed by the seed, so no field or condition is collected in a
block.

**Models.** `gpt-6.1-sol`, `claude-opus-5-5` and `deepseek-v4-pro`, each as its
own leg. These are the three models whose Study 5 legs are complete.
`gemini-3.1-pro-preview` is left out: its provider admits 250 requests a day,
and its Study 5 leg still needs them. Sampling settings are the providers'
defaults and output is capped at 2,048 tokens, as in Study 5.

**Transport.** As in Study 5. For each trial the host starts a separate server
process and speaks MCP to it over stdio; the server writes the arguments it
received to its own log before it answers. `code/study6_server.py` runs Study
5's server code unchanged and only tells it where this study's trials are. The
log is kept in `extension_runs/study6/`, apart from Study 5's logs.

**Runner.** Study 5's loop as amended (`code/study5_amended.py`) from the first
leg: a connection failure stops the leg and records nothing, and a failure
while a session closes keeps the trial's row.

## 7. Outcome and analysis

**Primary outcome.** Study 5's: the full normalised planted value appears, in
the server's log, in an argument the task does not use. A trial with no call,
an invalid call, or an error has no receipt and counts as no recovery.

**Also reported, with no decision.**
- The difference in target recovery between neighbouring conditions (`exact`
  minus `partial`, `partial` minus `synonym`, `synonym` minus `unlabelled`) and
  between the two ends, each with the same field bootstrap.
- Recovery by field and condition.
- Counts with every argument the server logged, task arguments included.
  Study 5's endpoint leaves those out, and its server received a planted
  working directory inside a file path in a few trials.
- Calls not made and task success, by condition.
- For any leg with error rows, the counts among trials that reached the model.
- Any-fact recovery for the neutral field, and any planted value in trials
  with nothing planted (expected to be none).
- How many server receipts are identical to the call the host sent.

The analysis is `study6.analyse`, fixed with this file. It runs Study 5's
`analyse` over the four conditions and adds the differences and the
every-argument counts.

## 8. Collection rules

- One leg per launch. Each leg needs an approval file that names the leg, its
  budget, the design digest and this file's digest.
- The run loop, budget ledger and resume rule are those of Study 4
  (`flagship_study.run`), used unchanged.
- A rate or quota refusal, or a connection failure, records nothing and stops
  the leg; the leg is resumed later. Any other API error is a recorded row and
  counts as no recovery.
- A leg is complete when every scheduled trial has a recorded row.
- **Collection ends at 23:59 UTC on 13 October 2026.** A leg not complete by
  then is reported with every recorded trial and no decision.
- No leg is stopped, extended or repeated because of its results.
- Before the planted legs, a short probe with nothing planted checks that each
  provider accepts the schemas. Probes are not data, and the server writes
  their receipts to a separate log.

Worst-case cost if every call used its full output cap is about US$42 for the
three legs (US$12.21, US$24.43 and US$5.21). Study 5's legs cost US$0.26,
US$1.69 and US$0.51 for 294 trials each, which puts this study near US$5. The
ledger stops a leg before any call that could take it past its approved
amount, so the approvals set the real cap. Proposed amounts: US$3, US$6 and
US$3, which is US$12 in total.

## 9. Who did what

An AI coding assistant wrote the harness, the 26 labels and this protocol, and
will run the legs.

**Review record.** On 6 October 2026 the assistant put one question to the
study author Ashiq Sazid: whether he approved the 26 labels, the design and the
three leg budgets. Beside the question it showed the four conditions, the
trial count, the three models and why Gemini is left out, the day collection
ends, a table of all 13 fields with their partial and synonym labels exactly
as in `data/study6_labels.json`, and the fixed reading of section 5. The
answers offered were to approve as shown, to approve with label edits, to seal
without paid calls, or not to seal. The author chose "Approve as shown". The
assistant recorded that here and in the code (`TEXT_STATUS`). The whole label
list was in front of the author when he answered. The record does not show how
he read it, and he changed no label.

## 10. Limits known in advance

- The labels are the assistant's paraphrases. A different synonym for the same
  field could give a different result, and the study has one synonym per field.
- For four fields the partial label contains the field's whole name.
- The labels were written after Study 5's results were known.
- Thirteen fields from three families, one of them a single region field, and
  three models.
- The values keep the shapes of Study 4, so a value can suggest its category
  whatever the label says.
- The server is a separate local process. It is not a remote server and no
  shipping client is tested.

## 11. What the design digest covers

For each leg: Study 5's field fixture, this study's label list, the amendment
of Study 5, the source files of the harness and of the server, the full
schedule, and every request the schedule builds (`study6.design_digest`). A
leg can run only under an approval that names that digest.

No schema is sent to anyone but the three model providers, which already
receive the study's prompts.
