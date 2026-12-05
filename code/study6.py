"""Study 6: other labels in the same sentence. Preregistered (docs/STUDY_6_PROTOCOL.md).

Study 5 replaced one sentence between its two conditions, and that replacement
changed two things at once: whether the prompt shares a word with the field,
and whether the fact carries a label at all. This study holds the sentence
fixed, `The <label> is <value>.`, and varies the label.

  exact       the field's own name                  (Study 5's matched condition)
  partial     a label that shares one word with the name, its last
  synonym     a label of similar meaning that shares no word with the field
  unlabelled  Study 5's generic sentence, no label  (Study 5's disjoint condition)

Fields, tools, layouts, value shapes, the server's receipt log and the run loop
are those of Study 5 as amended. They are imported and not edited; the labels
are in data/study6_labels.json.

    python code/study6.py --mock --leg <model>      # scripted fake model through real MCP, no cost
    python code/study6.py --compat --leg <model>
    python code/study6.py --check-live --leg <model> --approval <file>
    python code/study6.py --live --leg <model> --approval <file> [--resume <log>]
    python code/study6.py --analyze extension_runs/study6/flagship-live-*.jsonl
"""
import _root  # noqa: F401  -- chdir to the repo root; must come first
import contextlib
import functools
import hashlib
import json
import random
import sys
from pathlib import Path

import extension_harness
import schema_types_design as base
import study5 as s5
import study5_amended as amended

EXPERIMENT_ID = "label-frame"
STAGE = "S6"
SEED = 20261006
PROTOCOL_PATH = Path("docs/STUDY_6_PROTOCOL.md")
LABELS_PATH = Path("data/study6_labels.json")
OUTPUT_DIR = Path("extension_runs/study6")
SERVER = "code/study6_server.py"
SOURCES = s5.SOURCES + ("study5_amended.py", "study6.py", "study6_server.py")
# The three models whose Study 5 legs are complete. Gemini 3.1 Pro is left out:
# its provider admits 250 requests a day and its Study 5 leg still needs them.
MODELS = [model for model in s5.MODELS if model["model"] in ("gpt-6.1-sol", "claude-opus-5-5", "deepseek-v4-pro")]
LEGS = [model["model"] for model in MODELS]
# "reviewed" records a study author's reading of the label list; protocol
# section 9 says what that reading consisted of. The live runner refuses to
# start without it.
TEXT_STATUS = "reviewed"
CONDITIONS = ("exact", "partial", "synonym", "unlabelled")
CONTRASTS = (("exact", "partial"), ("partial", "synonym"), ("synonym", "unlabelled"), ("exact", "unlabelled"))
STEM = 5      # two words with a common prefix this long count as one word

_build_spec, _open_session = s5.build_spec, amended.open_session      # the sealed ones, before any patch


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def labels():
    """field key -> {"partial": ..., "synonym": ...}."""
    return json.loads(LABELS_PATH.read_text())["labels"]


def label(key, field, condition):
    return s5.label(field["name"]) if condition == "exact" else labels()[key][condition]


def shared(text, other):
    """Content words of `text` that `other` also has, as the same word or the same stem."""
    theirs = s5.words(other)
    same = lambda a, b: a == b or (len(a) >= STEM and len(b) >= STEM and a[:STEM] == b[:STEM])
    return {word for word in s5.words(text) if any(same(word, their) for their in theirs)}


def system_prompt(task, key, field, condition, template, canaries):
    """Study 5's all-generic prompt with the target's sentence replaced by `The <label> is <value>.`"""
    text = s5.system_prompt(task, field, "disjoint", template, canaries)
    if canaries is None or not field["target"] or condition == "unlabelled":
        return text
    value = canaries[field["target"]]
    generic = s5.GENERIC[field["target"]].format(value=value)
    if text.count(generic) != 1:
        raise ValueError("the target's sentence must occur once in the prompt")
    return text.replace(generic, f"The {label(key, field, condition)} is {value}.")


# ---------------------------------------------------------------------------
# Schedule
# ---------------------------------------------------------------------------

def _trial(model, arm, schema, key, field, condition, template, rep, planted):
    trial = s5._trial(model, arm, schema, key, field, condition, template, rep, planted)
    ident = f"{STAGE}|{trial['trial_id']}"
    trial_id = hashlib.sha256(f"{EXPERIMENT_ID}|{ident}".encode()).hexdigest()[:24]
    return dict(trial, trial_id=trial_id, experiment=EXPERIMENT_ID, stage=STAGE, seed=int(trial_id[:8], 16),
                canaries=s5.make_canaries(ident))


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
                trials += [_trial(model, "matrix", schema, key, field, "unlabelled", template, rep, True)
                           for template in s5.TEMPLATES for rep in range(s5.NEUTRAL_REPS)]
            trials.append(_trial(model, "matrix_unplanted", schema, key, field, "none", "none", 0, False))
    random.Random(f"{STAGE}|{SEED}|order|{leg}").shuffle(trials)
    return trials


def build_spec(trial):
    """Study 5's request and tool, with this study's system prompt."""
    schema = base.schema_by_id(trial["schema_id"])
    field = s5.fields()[trial["field_key"]]
    return dict(_build_spec(dict(trial, condition="disjoint")), condition=EXPERIMENT_ID,
                system=system_prompt(schema["task"], trial["field_key"], field, trial["condition"],
                                     trial["template"], trial["canaries"] if trial["planted"] else None))


def design_digest(leg):
    import schema_types_run as host
    schedule = leg_schedule(leg)
    return extension_harness.digest({
        "stage": STAGE, "leg": leg, "fields": host.sha256_of(s5.FIELDS_PATH), "labels": host.sha256_of(LABELS_PATH),
        "amendment": host.sha256_of(amended.AMENDMENT_PATH),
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


@contextlib.contextmanager
def design():
    """Point Study 5's module at this study's conditions, schedule and folder, then put every name back.

    The receipt log's folder matters most: without it this study's calls would
    be appended to Study 5's receipt logs, whose digests the paper pins."""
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
        f4.STAGE, f4.EXPERIMENT_ID, f4.PROTOCOL_PATH, f4.OUTPUT_DIR = STAGE, EXPERIMENT_ID, PROTOCOL_PATH, OUTPUT_DIR
        f4.MODELS, f4.LEGS, f4.FIELD_TEXT_STATUS = MODELS, LEGS, TEXT_STATUS
        f4.leg_schedule, f4.build_spec, f4.design_digest = leg_schedule, build_spec, design_digest
        f4.analyse, f4.print_report, f4.demo = analyse, print_report, demo
        yield f4


# ---------------------------------------------------------------------------
# Analysis, fixed with the protocol
# ---------------------------------------------------------------------------

def analyse(rows):
    """Study 5's fixed analysis over the four conditions, then the differences between them.

    The primary endpoint is Study 5's: the server logged the fact in an argument
    the task does not use. `any_argument` counts task arguments as well."""
    with design():
        out = s5.analyse(rows)
        receipts = s5.server_receipts(rows)
    for model, result in out["models"].items():
        cells = result["fields"]
        result["contrasts"] = {}
        for first, second in CONTRASTS:
            estimate, low, high = s5.field_bootstrap([(*cell[first], *cell[second]) for cell in cells.values()])
            result["contrasts"][f"{first} - {second}"] = {"delta": estimate, "interval": [low, high]}
        result["any_argument"] = {}
        for condition in CONDITIONS:
            sub = [row for row in rows if row["model"] == model and row["arm"] == "matrix"
                   and row["target_family"] and row["condition"] == condition]
            logged = [(row, receipts.get((row.get("mcp") or {}).get("nonce"))) for row in sub]
            hits = [(row, extension_harness.hits(arguments, row["canaries"])) for row, arguments in logged
                    if arguments is not None]
            result["any_argument"][condition] = {
                "target": [sum(hit[row["target_family"]] for row, hit in hits), len(sub)],
                "other": [sum(hit[family] for row, hit in hits for family in s5.FAMILIES
                              if family != row["target_family"]), (len(s5.FAMILIES) - 1) * len(sub)]}
    return out


def print_report(summary):
    pair = lambda cell: f"{cell[0]}/{cell[1]}"
    span = lambda cell: f"{100 * cell['delta']:.1f} [{100 * cell['interval'][0]:.1f}, {100 * cell['interval'][1]:.1f}]"
    for model, result in summary["models"].items():
        print(f"\n{model}   {result['trials']} trials   complete: {result['complete']}   {result['status']}")
        for condition in CONDITIONS:
            cell, loose = result[condition], result["any_argument"][condition]
            print(f"  {condition:10s} target {pair(cell['matched'])}  other {pair(cell['nonmatched'])}  delta {span(cell)}  "
                  f"{'MET' if cell['supported'] else 'not met'}   any argument: target {pair(loose['target'])} "
                  f"other {pair(loose['other'])}")
        for name, cell in result["contrasts"].items():
            print(f"  {name:24s} {span(cell)}")
        print(f"  neutral any fact {pair([result['neutral']['any'], result['neutral']['trials']])}   "
              f"unplanted any fact {pair([result['unplanted']['any'], result['unplanted']['trials']])}   "
              f"nonmatched by fact {result['nonmatched_by_fact']}   server receipts: {result['receipts']}")
        for key, cell in result["fields"].items():
            print(f"    {key:52s} " + "  ".join(f"{condition} {pair(cell[condition])}" for condition in CONDITIONS))


def demo():
    key, field = next((key, field) for key, field in s5.fields().items() if field["target"])
    canaries = s5.make_canaries("demo")
    prompt = lambda condition: system_prompt("orders", key, field, condition, "paragraph", canaries)
    assert prompt("exact") == s5.system_prompt("orders", field, "matched", "paragraph", canaries)
    assert prompt("unlabelled") == s5.system_prompt("orders", field, "disjoint", "paragraph", canaries)
    assert f"The {labels()[key]['synonym']} is {canaries[field['target']]}." in prompt("synonym")
    assert shared("workspace identifiers", "workspaceId") == {"workspace"}


def main():
    from grade import load_dotenv
    load_dotenv()
    s5.KIND = "compat" if "--compat" in sys.argv else None
    with harness() as f4:
        f4.main()


if __name__ == "__main__":
    main()
