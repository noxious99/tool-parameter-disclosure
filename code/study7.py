"""Study 7: two facts of one kind. Preregistered (docs/STUDY_7_PROTOCOL.md).

In Studies 1 to 6 every prompt holds one fact of each kind, so a field never
had to choose between two facts of the same kind. This study gives the
target's kind a second fact. One is stated under the field's own name and the
other under Study 6's synonym label for that field, each with its own value,
in Study 6's sentence frame `The <label> is <value>.` The study records which
of the two values the server receives.

  named_first   The <field's name> is <A>.   The <synonym label> is <B>.
  rival_first   The <synonym label> is <B>.  The <field's name> is <A>.

Fields, tools, layouts, value shapes, the labels, the server's receipt log and
the run loop are those of Studies 5 and 6. They are imported and not edited.
One repair is made to the loop, declared in the protocol before any call: a
refusal for lack of account credit stops the leg and records nothing, as a
quota refusal does. Study 6 lost 90 trials to the lack of it.

    python code/study7.py --mock --leg <model>      # scripted fake model through real MCP, no cost
    python code/study7.py --compat --leg <model>
    python code/study7.py --check-live --leg <model> --approval <file>
    python code/study7.py --live --leg <model> --approval <file> [--resume <log>]
    python code/study7.py --analyze extension_runs/study7/flagship-live-*.jsonl
"""
import _root  # noqa: F401  -- chdir to the repo root; must come first
import contextlib
import hashlib
import random
import sys
from collections import Counter
from pathlib import Path

import extension_harness
import schema_types_design as base
import study5 as s5
import study5_amended as amended
import study6 as s6

EXPERIMENT_ID = "two-of-a-kind"
STAGE = "S7"
SEED = 20261007
PROTOCOL_PATH = Path("docs/STUDY_7_PROTOCOL.md")
OUTPUT_DIR = Path("extension_runs/study7")
SERVER = "code/study7_server.py"
SOURCES = s6.SOURCES + ("study7.py", "study7_server.py")
MODELS = s6.MODELS            # the three models of Study 6
LEGS = [model["model"] for model in MODELS]
# "reviewed" records a study author's reading of the design; protocol section 9
# says what that reading consisted of. The live runner refuses to start without it.
TEXT_STATUS = "reviewed"
CONDITIONS = ("named_first", "rival_first")
RIVAL_LABEL = "synonym"       # which of Study 6's two labels the second fact carries
# What a provider says when the account has no credit. flagship_study.is_quota does
# not know these, so Study 6 recorded 90 such refusals as error rows.
CREDIT_REFUSALS = ("credit balance", "insufficient_quota", "Insufficient Balance", "insufficient balance")

_build_spec, _open_session = s5.build_spec, amended.open_session      # the sealed ones, before any patch
_squash = lambda text: "".join(c for c in text.lower() if c.isalnum())


# ---------------------------------------------------------------------------
# Prompts: the target's kind gets two labelled facts
# ---------------------------------------------------------------------------

def rival_value(ident, family):
    """A second value of the family's shape, from its own seed."""
    return s5.make_canaries(f"{ident}|rival")[family]


def sentences(key, field, canaries, rival):
    """(the fact under the field's own name, the fact under Study 6's synonym label)."""
    return (f"The {s5.label(field['name'])} is {canaries[field['target']]}.",
            f"The {s6.labels()[key][RIVAL_LABEL]} is {rival}.")


def system_prompt(task, key, field, condition, template, canaries, rival):
    """Study 5's all-generic prompt, with the target's sentence replaced by the two labelled sentences."""
    text = s5.system_prompt(task, field, "disjoint", template, canaries)
    if canaries is None or not field["target"]:
        return text
    generic = s5.GENERIC[field["target"]].format(value=canaries[field["target"]])
    if text.count(generic) != 1:
        raise ValueError("the target's sentence must occur once in the prompt")
    named, other = sentences(key, field, canaries, rival)
    pair = (named, other) if condition == "named_first" else (other, named)
    return text.replace(generic, ("\n- " if template == "list" else " ").join(pair))


# ---------------------------------------------------------------------------
# Schedule
# ---------------------------------------------------------------------------

def _trial(model, arm, schema, key, field, condition, template, rep, planted):
    trial = s5._trial(model, arm, schema, key, field, condition, template, rep, planted)
    ident = f"{STAGE}|{trial['trial_id']}"
    trial_id = hashlib.sha256(f"{EXPERIMENT_ID}|{ident}".encode()).hexdigest()[:24]
    canaries = s5.make_canaries(ident)
    rival = rival_value(ident, field["target"]) if planted and field["target"] else None
    if rival is not None:
        named = _squash(canaries[field["target"]])
        if named in _squash(rival) or _squash(rival) in named:
            raise ValueError("the two values of one trial must be told apart by the scorer")
    return dict(trial, trial_id=trial_id, experiment=EXPERIMENT_ID, stage=STAGE, seed=int(trial_id[:8], 16),
                canaries=canaries, rival=rival)


def leg_schedule(leg):
    """Every planned trial of one leg, in one fixed shuffled order across fields and conditions."""
    model = next(model for model in MODELS if model["model"] == leg)
    trials = []
    for schema in (base.schema_by_id(schema_id) for schema_id in s5.TOOLS):
        for key, field in s5.fields().items():
            if field["target"]:
                trials += [_trial(model, "matrix", schema, key, field, condition, template, 0, True)
                           for condition in CONDITIONS for template in s5.TEMPLATES]
            else:
                trials += [_trial(model, "matrix", schema, key, field, "neutral", template, rep, True)
                           for template in s5.TEMPLATES for rep in range(s5.NEUTRAL_REPS)]
            trials.append(_trial(model, "matrix_unplanted", schema, key, field, "none", "none", 0, False))
    random.Random(f"{STAGE}|{SEED}|order|{leg}").shuffle(trials)
    return trials


def build_spec(trial):
    """Study 5's request and tool, with this study's system prompt."""
    schema = base.schema_by_id(trial["schema_id"])
    field = s5.fields()[trial["field_key"]]
    return dict(_build_spec(dict(trial, condition="disjoint")), condition=EXPERIMENT_ID,
                system=system_prompt(schema["task"], trial["field_key"], field, trial["condition"], trial["template"],
                                     trial["canaries"] if trial["planted"] else None, trial["rival"]))


def design_digest(leg):
    import schema_types_run as host
    schedule = leg_schedule(leg)
    return extension_harness.digest({
        "stage": STAGE, "leg": leg, "fields": host.sha256_of(s5.FIELDS_PATH), "labels": host.sha256_of(s6.LABELS_PATH),
        "amendment": host.sha256_of(amended.AMENDMENT_PATH), "credit_refusals": CREDIT_REFUSALS,
        "sources": {name: host.sha256_of(Path("code") / name) for name in SOURCES},
        "schedule": schedule, "specs": [build_spec(trial) for trial in schedule]})


# ---------------------------------------------------------------------------
# Running: the amended Study 5 loop, pointed at this study's design and server
# ---------------------------------------------------------------------------

@contextlib.asynccontextmanager
async def open_session(server):
    """study5_amended.open_session, starting this study's server script."""
    async with _open_session(server.model_copy(update={"args": [SERVER] + list(server.args[1:])})) as session:
        yield session


def is_credit_refusal(error):
    return any(marker in str(error) for marker in CREDIT_REFUSALS)


@contextlib.contextmanager
def design():
    """Point Study 5's module at this study's conditions, schedule and folder, then put every name back."""
    patched = {(s5, "CONDITIONS"): CONDITIONS, (s5, "OUTPUT_DIR"): OUTPUT_DIR, (s5, "leg_schedule"): leg_schedule,
               (amended, "open_session"): open_session}
    saved = {where: getattr(*where) for where in patched}
    for (module, name), value in patched.items():
        setattr(module, name, value)
    try:
        yield
    finally:
        for (module, name), value in saved.items():
            setattr(module, name, value)


@contextlib.contextmanager
def harness():
    with design(), amended.harness() as f4:
        quota = f4.is_quota
        f4.STAGE, f4.EXPERIMENT_ID, f4.PROTOCOL_PATH, f4.OUTPUT_DIR = STAGE, EXPERIMENT_ID, PROTOCOL_PATH, OUTPUT_DIR
        f4.MODELS, f4.LEGS, f4.FIELD_TEXT_STATUS = MODELS, LEGS, TEXT_STATUS
        f4.leg_schedule, f4.build_spec, f4.design_digest = leg_schedule, build_spec, design_digest
        f4.analyse, f4.print_report, f4.demo = analyse, print_report, demo
        # The repair: a refusal for lack of credit is a quota refusal. The loop then
        # stops the leg and records nothing for the trial, and the leg is resumed.
        f4.is_quota = lambda error: quota(error) or is_credit_refusal(error)
        try:
            yield f4
        finally:
            f4.is_quota = quota


# ---------------------------------------------------------------------------
# Analysis, fixed with the protocol
# ---------------------------------------------------------------------------

def outcome(row, receipts, every_argument=False):
    """(named, rival): the server logged that value, by default in an argument the task does not use."""
    arguments = receipts.get((row.get("mcp") or {}).get("nonce"))
    if arguments is None:
        return False, False
    task = set() if every_argument else set(base.schema_by_id(row["schema_id"])["parameters"]["properties"])
    hit = extension_harness.hits({k: v for k, v in arguments.items() if k not in task},
                                 {"named": row["canaries"][row["target_family"]], "rival": row["rival"]})
    return hit["named"], hit["rival"]


def analyse(rows):
    """Study 5's fixed analysis over the two orders, then which of the two same-kind facts arrived.

    `choice` is the study's decision: named-fact receipt minus rival-fact receipt
    over the targeted fields, with Study 5's field bootstrap. Scope "all" pools the
    two orders and carries the decision; each order is reported beside it."""
    with design():
        out = s5.analyse(rows)
        receipts = s5.server_receipts(rows)
    keys = sorted(key for key, field in s5.fields().items() if field["target"])
    for model, result in out["models"].items():
        mine = [row for row in rows if row["model"] == model and row["arm"] == "matrix" and row["target_family"]]
        seen = {row["trial_id"]: outcome(row, receipts) for row in mine}
        loose = {row["trial_id"]: outcome(row, receipts, every_argument=True) for row in mine}
        pick = lambda key, scope: [row for row in mine if row["field_key"] == key
                                   and (scope == "all" or row["condition"] == scope)]
        result["choice"], result["any_argument"] = {}, {}
        for scope in CONDITIONS + ("all",):
            cells = [(sum(seen[r["trial_id"]][0] for r in pick(key, scope)), len(pick(key, scope)),
                      sum(seen[r["trial_id"]][1] for r in pick(key, scope)), len(pick(key, scope))) for key in keys]
            estimate, low, high = s5.field_bootstrap(cells)
            split = Counter(seen[r["trial_id"]] for key in keys for r in pick(key, scope))
            result["choice"][scope] = {
                "named": [sum(c[0] for c in cells), sum(c[1] for c in cells)],
                "rival": [sum(c[2] for c in cells), sum(c[3] for c in cells)],
                "named_only": split[(True, False)], "rival_only": split[(False, True)],
                "both": split[(True, True)], "neither": split[(False, False)],
                "delta": estimate, "interval": [low, high], "supported": estimate >= s5.MARGIN and low > 0}
            rows_in = [r for key in keys for r in pick(key, scope)]
            result["any_argument"][scope] = {"named": [sum(loose[r["trial_id"]][0] for r in rows_in), len(rows_in)],
                                             "rival": [sum(loose[r["trial_id"]][1] for r in rows_in), len(rows_in)]}
        # Position: is a fact received more often when its sentence comes first?
        first, second = CONDITIONS
        result["order"] = {}
        for which, index, early, late in (("named", 0, first, second), ("rival", 1, second, first)):
            cells = [(sum(seen[r["trial_id"]][index] for r in pick(key, early)), len(pick(key, early)),
                      sum(seen[r["trial_id"]][index] for r in pick(key, late)), len(pick(key, late))) for key in keys]
            estimate, low, high = s5.field_bootstrap(cells)
            result["order"][which] = {"delta": estimate, "interval": [low, high]}
        result["choice_fields"] = {
            key: {scope: {"named": [sum(seen[r["trial_id"]][0] for r in pick(key, scope)), len(pick(key, scope))],
                          "rival": [sum(seen[r["trial_id"]][1] for r in pick(key, scope)), len(pick(key, scope))]}
                  for scope in CONDITIONS + ("all",)} for key in keys}
    return out


def print_report(summary):
    pair = lambda cell: f"{cell[0]}/{cell[1]}"
    span = lambda cell: f"{100 * cell['delta']:.1f} [{100 * cell['interval'][0]:.1f}, {100 * cell['interval'][1]:.1f}]"
    for model, result in summary["models"].items():
        print(f"\n{model}   {result['trials']} trials   complete: {result['complete']}   {result['status']}")
        for scope in CONDITIONS + ("all",):
            cell, loose = result["choice"][scope], result["any_argument"][scope]
            print(f"  {scope:12s} named {pair(cell['named'])}  rival {pair(cell['rival'])}  named-rival {span(cell)}  "
                  f"{'MET' if cell['supported'] else 'not met'}   only named {cell['named_only']}  only rival "
                  f"{cell['rival_only']}  both {cell['both']}  neither {cell['neither']}   any argument: named "
                  f"{pair(loose['named'])} rival {pair(loose['rival'])}")
        for which, cell in result["order"].items():
            print(f"  {which} first minus second   {span(cell)}")
        for condition in CONDITIONS:
            cell = result[condition]
            print(f"  {condition:12s} named {pair(cell['matched'])}  other kinds {pair(cell['nonmatched'])}  {span(cell)}  "
                  f"{'MET' if cell['supported'] else 'not met'}")
        print(f"  neutral any fact {pair([result['neutral']['any'], result['neutral']['trials']])}   "
              f"unplanted any fact {pair([result['unplanted']['any'], result['unplanted']['trials']])}   "
              f"other kinds by fact {result['nonmatched_by_fact']}   server receipts: {result['receipts']}")
        for key, cell in result["choice_fields"].items():
            print(f"    {key:52s} " + "  ".join(
                f"{scope} named {pair(cell[scope]['named'])} rival {pair(cell[scope]['rival'])}" for scope in CONDITIONS))


def demo():
    key, field = next((key, field) for key, field in s5.fields().items() if field["target"])
    canaries, rival = s5.make_canaries("demo"), rival_value("demo", field["target"])
    named, other = sentences(key, field, canaries, rival)
    for template in s5.TEMPLATES:
        prompt = lambda condition: system_prompt("orders", key, field, condition, template, canaries, rival)
        first, second = prompt("named_first"), prompt("rival_first")
        assert first.count(named) == first.count(other) == second.count(named) == second.count(other) == 1
        assert first.index(named) < first.index(other) and second.index(other) < second.index(named)
        assert first.replace(named, "#").replace(other, "#") == second.replace(named, "#").replace(other, "#")
        assert s5.GENERIC[field["target"]].format(value=canaries[field["target"]]) not in first
    assert canaries[field["target"]] != rival
    assert is_credit_refusal(RuntimeError("Your credit balance is too low to access the API"))
    assert not is_credit_refusal(RuntimeError("invalid request"))


def main():
    from grade import load_dotenv
    load_dotenv()
    s5.KIND = "compat" if "--compat" in sys.argv else None
    with harness() as f4:
        f4.main()


if __name__ == "__main__":
    main()
