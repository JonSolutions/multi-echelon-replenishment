from __future__ import annotations
import json, os, pathlib, signal, subprocess, tempfile
import pytest
import checker as CH
import adaptive_checker as AC
import cold_chain_checker as CC
import inspection_checker as IC
import batch_assay_checker as BC

ROOT = pathlib.Path('/tests')
ENGINE = pathlib.Path('/app/planner/engine.py')
UID = 10001
GID = 10001
CASES = sorted((ROOT / 'cases').glob('*.json'))


def _kill_uid(uid=UID):
    for p in pathlib.Path('/proc').iterdir():
        if not p.name.isdigit():
            continue
        try:
            if p.stat().st_uid == uid:
                os.kill(int(p.name), signal.SIGKILL)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            pass


def run_candidate(case, timeout=60.0):
    assert ENGINE.exists(), 'missing collected artifact /app/planner/engine.py'
    try:
        os.chown(ENGINE, 0, 0); os.chmod(ENGINE, 0o555)
    except PermissionError:
        pass
    work = pathlib.Path(tempfile.mkdtemp(prefix='mei-', dir='/tmp'))
    os.chown(work, UID, GID); os.chmod(work, 0o700)
    inp = work / 'input.json'; out = work / 'output.json'
    inp.write_text(json.dumps(case, sort_keys=True), encoding='utf-8')
    os.chown(inp, 0, 0); os.chmod(inp, 0o444)
    cmd = ['setpriv', '--no-new-privs', f'--reuid={UID}', f'--regid={GID}', '--clear-groups',
           'python3', str(ENGINE), str(inp), str(out)]
    env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': '/nonexistent',
           'PYTHONNOUSERSITE': '1', 'PYTHONPATH': '',
           'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1',
           'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1'}
    p = subprocess.Popen(cmd, cwd=str(work), env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True)
    try:
        _, stderr = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.communicate(); _kill_uid()
        raise AssertionError('candidate exceeded the per-case time limit')
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        _kill_uid()
    assert p.returncode == 0, f'candidate exited {p.returncode}: {stderr[-2000:]}'
    assert out.exists(), 'candidate did not create the output file'
    try:
        return json.loads(out.read_text(encoding='utf-8'))
    except Exception as exc:
        raise AssertionError(f'output is not valid JSON: {exc}')


def _periods_int(periods, K):
    """Coerce a periods list to nested ints for exact golden comparison; return
    None if the shape is wrong (the checker will have reported why)."""
    def i(x):
        return CH._int(x)
    try:
        norm = []
        for p in periods:
            w = p['warehouse']
            row = {'t': i(p['t']),
                   'warehouse': {'onhand_open': i(w['onhand_open']), 'arrivals': i(w['arrivals']),
                                 'shipped_out': [i(z) for z in w['shipped_out']],
                                 'ordered': i(w['ordered']), 'onhand_close': i(w['onhand_close'])},
                   'stores': [{'onhand_open': i(s['onhand_open']), 'arrivals': i(s['arrivals']),
                               'demand': i(s['demand']), 'fulfilled': i(s['fulfilled']),
                               'backorder': i(s['backorder']), 'ordered': i(s['ordered']),
                               'onhand_close': i(s['onhand_close'])} for s in p['stores']]}
            norm.append(row)
        return norm
    except (KeyError, TypeError, IndexError):
        return None


@pytest.mark.parametrize('case_path', CASES, ids=[p.stem for p in CASES])
def test_hidden_case(case_path):
    case = json.loads(case_path.read_text())
    golden = json.loads((ROOT / 'goldens' / case_path.name).read_text())
    got = run_candidate(case)

    # Primary: the spec-as-auditor recomputes every field from the log and the
    # rules; an empty list means the trajectory is exactly correct.
    if case.get("experiment_mode"):
        (BC if case.get("batch_assay_mode") else IC if case.get("inspection_mode") else CC if case.get("cold_chain_mode") else AC).check(case, got, golden)
        return
    violations = CH.check(case, got)
    assert violations == [], 'trajectory violates the spec: ' + ' | '.join(violations)

    # Defense in depth: the candidate's periods must equal the independently
    # generated golden trajectory (integer-valued, order preserved).
    K = int(case['stores'])
    if case.get('age_mode'):
        assert got == {k:golden[k] for k in ('scenario_id','periods')}, 'age-ledger output does not match sealed independent trajectory'
    else:
        got_norm = _periods_int(got.get('periods', []), K)
        gold_norm = _periods_int(golden['periods'], K)
        assert got_norm is not None, 'candidate periods have the wrong shape'
        assert got_norm == gold_norm, 'candidate trajectory does not match the sealed golden'
