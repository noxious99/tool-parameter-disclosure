"""Reproduce every reported number from the logs, offline.

No credentials, no provider calls and no downloads. Each step reads the
append-only logs in runs/, extension_runs/ and data/defense_holdout/, which the
analysis code pins by SHA-256, and recomputes what the paper reports:

  1. the unit tests (skip with --skip-tests; about three minutes);
  2. the Study 1 report, the evidence inventory and the statistical appendix,
     each compared with the copy saved in the repository;
  3. every generated table and number macro the paper prints, compared with
     results/generated/.

The paper numbers its studies in the order it presents them. The code, logs and
macro names keep the numbers the studies had when they were run; README.md maps
the two.

    python code/reproduce_artifact.py              # check
    python code/reproduce_artifact.py --write      # refresh results/generated/
"""
import _root  # noqa: F401  -- chdir to the repository root; must come first
import argparse
import json
from pathlib import Path
import subprocess
import sys

GENERATED = Path('results/generated')


def generated():
    """Every generated table and macro file, by the name it is saved under."""
    import journal_assets
    import manifest
    import paper_details
    out = {'numbers.tex': manifest.tex_content(manifest.build())}
    out.update(paper_details.outputs())
    for name, text in journal_assets.outputs().items():
        if name in ('refs.bib', 'evidence_lock.json'):
            continue
        out[name if name.startswith('journal_') else 'journal_' + name] = text
    return out


def saved_copies():
    import evidence
    import make_v3_report
    import q1_analysis
    if Path('updated_v6_result.md').read_text(encoding='utf-8') != make_v3_report.build():
        raise RuntimeError('the Study 1 report updated_v6_result.md does not match the logs')
    print('Study 1 report matches the logs.')

    def scientific(value):   # dry-run files are local mocks, left out of the comparison
        return {**value, 'artifacts': [a for a in value['artifacts'] if '-dry-' not in a['path']]}
    saved = json.loads(Path('data/evidence_inventory.json').read_text(encoding='utf-8'))
    if scientific(evidence.inventory()) != scientific(saved):
        raise RuntimeError('evidence inventory is stale or a log changed')
    print('Evidence inventory matches every log digest.')
    result = json.loads(json.dumps(q1_analysis.build(), allow_nan=False))
    saved = json.loads(Path('data/q1_analysis.json').read_text(encoding='utf-8'))
    for key in ('primary_crosscheck', 'per_fact', 'temperature_zero', 'primary_decision'):
        if result[key] != saved[key]:
            raise RuntimeError(f'statistical appendix drift: {key}')
    if not result['hierarchical']['converged']:
        raise RuntimeError('hierarchical secondary fit failed to converge')
    print('Statistical appendix matches.')
    import extension_harness
    extension_harness.check_or_write()
    print('Offline extension fixtures match.')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--write', action='store_true', help='refresh results/generated/ from the logs')
    parser.add_argument('--skip-tests', action='store_true', help='skip the unit tests')
    args = parser.parse_args()
    if not args.skip_tests and not args.write:
        subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'code', '-p', 'test*.py'], check=True)
    if not args.write:
        saved_copies()
    out = generated()
    if args.write:
        GENERATED.mkdir(parents=True, exist_ok=True)
        for old in GENERATED.glob('*'):
            if old.name not in out:
                old.unlink()
        for name, text in out.items():
            (GENERATED / name).write_text(text, encoding='utf-8', newline='\n')
        print(f'Wrote {len(out)} files to {GENERATED}/.')
        return
    on_disk = {p.name for p in GENERATED.glob('*')}
    stale = sorted(n for n, t in out.items() if not (GENERATED / n).is_file()
                   or (GENERATED / n).read_text(encoding='utf-8') != t)
    extra = sorted(on_disk - out.keys())
    if stale or extra:
        raise RuntimeError(f'results/generated/ differs from the logs: stale {stale}, unexpected {extra}')
    print(f'All {len(out)} generated tables and macro files match the logs.')
    print('Offline reproduction passed. No model was called.')


if __name__ == '__main__':
    main()
