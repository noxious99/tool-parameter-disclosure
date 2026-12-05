# Study 5, Amendment 1: two repairs to the harness, and how error rows are reported

Dated 6 October 2026. It applies to every Study 5 leg collected after its
timestamp. It is sealed like the protocol: by the commit that adds it with
`code/study5_amended.py`, and by an OpenTimestamps proof of this file's SHA-256.
The protocol (`docs/STUDY_5_PROTOCOL.md`) is not edited and stays in force for
everything this file does not mention.

## 1. What was known when this was written

One leg had been collected, `deepseek-v4-pro`, and its results were known:
matched labels 102/117 against 0/585, met; disjoint wording 11/117 against
18/585, not met. So this amendment was not written blind. Two things limit what
that can do. First, both decisions on that leg are the same with or without its
error rows (102/105 and 11/91 among the trials that reached the model). Second,
nothing below changes what is sent to a model, what the server logs, how a row
is scored, the analysis, or the decision rule.

## 2. Why

The first leg has 46 error rows out of 294. `docs/DEVIATIONS.md` gives the
record. Two defects in the sealed harness caused them.

1. **A connection failure consumed trials.** The run loop retries rate limits,
   server errors and timeouts. A failure to reach the provider is none of
   those, so each such trial was written as an error row at once and the loop
   moved on. A two-minute outage produced 42 error rows for trials that never
   reached the model.
2. **A failure while the MCP session closed discarded finished trials.** In 4
   trials the model answered and the server logged the call, then closing the
   session raised, and the harness returned the exception in place of the row.

Under the protocol an error row counts as no recovery. Both defects therefore
bias a leg toward lower recovery for reasons that have nothing to do with the
model.

## 3. What changes

For every leg collected after this amendment, the harness is
`code/study5_amended.py`. It imports the sealed files and changes two things.

1. **A connection failure stops the leg and records nothing**, exactly as a
   rate or quota refusal already does. The leg is resumed when the provider can
   be reached, inside the collection window.
2. **A failure while the session closes keeps the trial's row**, with the
   failure noted in the row (`mcp.close_error`). The row is scored like any
   other. Its receipt is in the server's log as before.

A leg's design digest under this amendment covers the sealed design digest,
this file and `code/study5_amended.py`. A leg can run only under an approval
that names that digest.

## 4. What does not change

The fields, the prompts, the values, the schedule, the models, the server, the
outcome, the estimate, the interval, the decision rule, the reading of the four
outcomes, and the end of collection at 23:59 UTC on 13 October 2026. An error
row still counts as no recovery in the preregistered analysis.

## 5. Reporting

- **The first leg stands as collected.** None of its trials is collected again.
  The paper reports its 46 error rows, their two causes, and the four server
  receipts that have no row.
- **For every leg, the paper gives two counts.** The preregistered count, in
  which an error row is no recovery, decides H1 and H2. Beside it the paper
  gives the count among trials that reached the model, labelled as not
  preregistered.
- **Legs differ in harness.** The paper states which legs ran under the sealed
  harness (the first) and which under this amendment.

## 6. Who did what

The AI coding assistant found the defects, wrote this amendment and the amended
harness, and tested both repairs with a scripted model. The study author asked
for work on Study 5 to continue after being told of the defects and of this
proposed amendment. The record does not show that the author read this file.
