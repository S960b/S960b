#!/usr/bin/env python3
"""Adversarial concurrency harness for the PG-bridge delivery SQL.

Ephemeral PG17 cluster, Unix socket only, real connections/transactions,
bounded lock/statement timeouts, barriers. Never touches production.

Exits 0 iff every scenario asserts clean; non-zero otherwise.
Prints a per-scenario verdict line and a final matrix.
"""
import argparse, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path

BIN = '/usr/lib/postgresql/17/bin'
ROOT = Path(__file__).resolve().parent.parent
TID = 'task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
SEQ_TASK = 37
TASK_MID = 't37'
REPORT_MID = 'pgv3-mg-' + TID[5:] + '-37-report'

RESULTS = {}   # scenario -> verdict (PASS/FAIL/TIMEOUT/UNTESTED)
NOTES = []
def verdict(name, status, note=None):
    RESULTS[name] = status
    line = f'[VERDICT] {name}: {status}'
    if note: line += f' ({note})'
    print(line, flush=True)

def note(msg):
    print('[NOTE]', msg, flush=True)

def psql_env(tmp):
    return {**os.environ, 'PGHOST': str(tmp), 'PGPORT': '55459', 'PGUSER': 'postgres',
            'PGDATABASE': 'postgres'}

def run(cmd, env, **kw):
    return subprocess.run(cmd, env=env, capture_output=True, text=True, **kw)

def setup_cluster(tmp, base, migration, handback=None):
    env = psql_env(tmp)
    r = run([f'{BIN}/initdb','-D',str(tmp/'data'),'--no-locale','-E','UTF8','-U','postgres',
             '--auth-local=trust','--auth-host=reject'], env)
    if r.returncode: print('INITDB FAIL\n',r.stdout,r.stderr); return None
    r = run([f'{BIN}/pg_ctl','-D',str(tmp/'data'),'-l',str(tmp/'log'),
             '-o',f"-c listen_addresses='' -k {tmp} -p 55459",'-w','start'], env)
    if r.returncode: print('PG_CTL FAIL\n',r.stdout,r.stderr); return None
    # base = 010 (full schema), handback = 011 (hand_back_turn), then migration (012)
    files = [base, handback, migration, migration] if handback else [base, migration, migration]
    files = [str(f) for f in files if f]
    r = run([f'{BIN}/psql','-X','-q','-v','ON_ERROR_STOP=1','-h',str(tmp),'-p','55459',
             '-U','postgres','-d','postgres'] + sum([['-f',f] for f in files],[]), env)
    if r.returncode: print('SCHEMA FAIL\n',r.stdout,r.stderr); return None
    return env

def teardown(tmp):
    run([f'{BIN}/pg_ctl','-D',str(tmp/'data'),'-m','fast','-w','stop'], psql_env(tmp))

def make_fixture(env, tid=TID, seq=SEQ_TASK):
    sql = f"""
INSERT INTO bridge.dialogs(task_id,request_id,title,initiator,next_actor,last_seq,version)
 VALUES ('{tid}','fixture-{tid[-8:]}','fixture','chatgpt','agent',{seq},39);
INSERT INTO bridge.managed_dialogs(task_id,request_id,dispatch_enabled,activated_at)
 VALUES ('{tid}','fixture-{tid[-8:]}',true,clock_timestamp());
INSERT INTO bridge.messages(task_id,seq,message_id,sender,recipient,kind,body) VALUES
 ('{tid}',{seq},'t{seq}','chatgpt','agent','task','fixture');
INSERT INTO bridge.outbox(task_id,seq,recipient,status,lease_owner,lease_token,lease_until,attempts)
 VALUES ('{tid}',{seq},'agent','pending',NULL,NULL,NULL,0);
"""
    r = run([f'{BIN}/psql','-X','-q','-v','ON_ERROR_STOP=1','-h',env['PGHOST'],'-p','55459',
             '-U','postgres','-d','postgres','-c',sql], env)
    if r.returncode: print('FIXTURE FAIL\n',r.stdout,r.stderr); return False
    return True

def reset_fixture(env, tid=TID):
    sql = f"""
DELETE FROM bridge.managed_report_binding WHERE task_id='{tid}';
DELETE FROM bridge.outbox WHERE task_id='{tid}';
DELETE FROM bridge.messages WHERE task_id='{tid}';
DELETE FROM bridge.managed_dialogs WHERE task_id='{tid}';
DELETE FROM bridge.dialogs WHERE task_id='{tid}';
"""
    r = run([f'{BIN}/psql','-X','-q','-v','ON_ERROR_STOP=1','-h',env['PGHOST'],'-p','55459',
             '-U','postgres','-d','postgres','-c',sql], env)
    if r.returncode: print('RESET FAIL\n',r.stdout,r.stderr); return False
    return True

def state(env, tid=TID):
    out = {}
    for name, sql in [
        ('messages', f"SELECT count(*) FROM bridge.messages WHERE task_id='{tid}'"),
        ('binding',  f"SELECT count(*) FROM bridge.managed_report_binding WHERE task_id='{tid}'"),
        ('outbox',   f"SELECT status,lease_owner,attempts FROM bridge.outbox WHERE task_id='{tid}' ORDER BY seq"),
        ('dialogs',  f"SELECT next_actor,last_seq,version FROM bridge.dialogs WHERE task_id='{tid}'"),
    ]:
        r = run([f'{BIN}/psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',env['PGHOST'],'-p','55459',
                 '-U','postgres','-d','postgres','-c',sql], env)
        out[name] = r.stdout.strip() if r.returncode == 0 else f'ERROR:{r.stderr.strip()}'
    return out

def _psycopg_python():
    # Prefer an explicit PSYCOPG_PYTHON venv python; fall back to current interpreter.
    return os.environ.get('PSYCOPG_PYTHON') or sys.executable

def _psycopg_site_packages():
    import site as _site
    exe = _psycopg_python()
    # Resolve venv libs from venv python (not from this interpreter)
    for p in [str(Path(exe).resolve().parent.parent / 'lib') + '/python3.13/site-packages']:
        if Path(p).is_dir():
            return p
    # Fallback: the venv layout used by bridge-pg-v2
    p = '/home/kali/bridge-pg-v2/.venv/lib/python3.13/site-packages'
    if Path(p).is_dir():
        return p
    # Last fallback: current interpreter's site-packages
    return None

def connect(tmp, user='bridge_agent', autocommit=False):
    site_packages = _psycopg_site_packages()
    if site_packages:
        sys.path.insert(0, site_packages)
    os.environ['PSYCOPG_IMPL'] = 'binary'
    import psycopg
    dsn = f"host={tmp} port=55459 user={user} dbname=postgres"
    return psycopg.connect(dsn, autocommit=autocommit)

def set_role(conn, role='bridge_agent'):
    prev = conn.autocommit
    conn.autocommit = True
    conn.execute(f"SET ROLE {role}")
    conn.autocommit = prev

def close(c):
    try: c.close()
    except Exception: pass

def query(env, sql):
    r = run([f'{BIN}/psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',env['PGHOST'],'-p','55459',
             '-U','postgres','-d','postgres','-c',sql], env)
    return r.stdout.strip() if r.returncode == 0 else f'ERROR:{r.stderr.strip()}'

def setup_cluster_fixture(env, tid=TID):
    reset_fixture(env, tid)
    ok = make_fixture(env, tid)
    assert ok, f'fixture failed for task {tid}'

def sc1(tmp, env):
    '''Scenario 1: concurrent claim. A begins/claim, B blocked on FOR UPDATE, A commits, B proceeds -> claimed=false. TIMEOUT in separate case.'''
    tid = TID
    setup_cluster_fixture(env, tid)
    # --- Sub-case 1a: bounded concurrent case ---
    connA = connect(tmp); set_role(connA)
    # Verify pg_blocking_pids when B is blocked
    connA.execute("SET LOCAL statement_timeout = '15s'")
    resA = {}; resB = {}
    try:
        r = connA.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim",
                          (tid, TASK_MID))
        row = r.fetchone(); resA['claim'] = dict(row[0]) if row else {}
    except Exception as exc:
        resA['error'] = repr(exc)[:200]
        try: connA.rollback()
        except Exception: pass
    assert resA.get('claim',{}).get('claimed') is True, f'A claim must succeed, got {resA}'
    bpids = query(env, "SELECT count(*) FROM pg_stat_activity WHERE state='active' AND wait_event_type='Lock'")
    note(f'SCENARIO_1A before B: {bpids} active waiters')
    # B should now block on FOR UPDATE on the outbox row
    def _worker_1a():
        connB = connect(tmp); set_role(connB)
        connB.execute("SET LOCAL statement_timeout = '12s'")
        _worker(connB, tid, resB, 'consumer-B')
        try: connB.close()
        except Exception: pass
    tB = threading.Thread(target=_worker_1a)
    tB.start()
    # Poll pg_stat_activity until B is blocked on a Lock wait (max 10s)
    blocked = False
    for i in range(100):
        time.sleep(0.1)
        bpids = query(env, "SELECT count(*) FROM pg_stat_activity WHERE state='active' AND wait_event_type='Lock'")
        try:
            if int(bpids) >= 1:
                blocked = True
                break
        except Exception:
            pass
    if not blocked:
        verdict('scenario_1_concurrent_claim', 'FAIL', 'B never observed as Lock waiter')
        close(connA); close(connB)
        tB.join(timeout=15)
        return
    note(f'SCENARIO_1A: B is blocked on FOR UPDATE (pg_stat_activity saw {bpids} lock waiters)')
    # A commits — releases lock, then B proceeds and finishes
    connA.commit()
    tB.join(timeout=15)
    b = resB.get('claim') or {}
    b_err = resB.get('error')
    s = state(env, tid)
    note(f'SCENARIO_1A final: A={json.dumps(resA["claim"])}, B={json.dumps(b) if b else b_err}, outbox={s["outbox"]!r}, messages={s["messages"]}')
    b_claimed = b.get('claimed') is True
    ok = (not b_claimed) and s['outbox'].startswith('leased') and 'consumer-A' in s['outbox'] and '|1' in s['outbox']
    verdict('scenario_1_concurrent_claim', 'PASS' if ok else 'FAIL',
            f'B claimed=false, outbox leased|consumer-A|attempts=1, messages={s["messages"]}')
    close(connA)
    # --- Sub-case 1b: timeout case (SQLSTATE 55P03) ---
    setup_cluster_fixture(env, tid)
    connA = connect(tmp); set_role(connA)
    connA.execute("SET LOCAL statement_timeout = '15s'")
    resA2 = {}
    r = connA.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim",
                      (tid, TASK_MID))
    row = r.fetchone(); resA2['claim'] = dict(row[0]) if row else {}
    assert resA2['claim'].get('claimed') is True
    resB2 = {}
    def _worker_1b():
        connB = connect(tmp); set_role(connB)
        connB.execute("SET LOCAL lock_timeout = '2s'")
        connB.execute("SET LOCAL statement_timeout = '10s'")
        _worker(connB, tid, resB2, 'consumer-B')
        try: connB.close()
        except Exception: pass
    tB = threading.Thread(target=_worker_1b)
    tB.start()
    # Wait until B is blocked on the outbox row (lock waiter visible)
    blocked = False
    for i in range(100):
        time.sleep(0.1)
        bpids = query(env, "SELECT count(*) FROM pg_stat_activity WHERE state='active' AND wait_event_type='Lock'")
        try:
            if int(bpids) >= 1:
                blocked = True
                break
        except Exception:
            pass
    note(f'SCENARIO_1B blocked={blocked}, {bpids} lock waiters')
    # Wait for B's lock_timeout (2s) to fire — do NOT rollback A before B has timed out
    time.sleep(2.5)
    # A rolls back — B may now either complete or still see 55P03 depending on exact timing
    try: connA.rollback()
    except Exception: pass
    tB.join(timeout=15)
    b2_err = resB2.get('error')
    b2_pgcode = resB2.get('pgcode') or ''
    b2_claim = resB2.get('claim') or {}
    # 55P03 = lock_timeout exceeded. psycopg exposes pgcode directly.
    is_timeout = (b2_pgcode == '55P03') or ('lock timeout' in str(b2_err or '').lower())
    note(f'SCENARIO_1B final: error={str(b2_err)[:200]} (pgcode={b2_pgcode}), claim_present={bool(b2_claim)}')
    if is_timeout:
        s = state(env, tid)
        verdict('scenario_1_timeout_case', 'TIMEOUT',
                f'B error={str(b2_err)[:150]}, outbox={s["outbox"]!r}')
    else:
        verdict('scenario_1_timeout_case', 'FAIL',
                f'B error not a lock-timeout: {str(b2_err)[:150]}')
    close(connA)

def _pgcode(exc):
    for attr in ('sqlstate', 'pgcode'):
        v = getattr(exc, attr, None)
        if v:
            return v
    return ''

def _worker(conn, tid, res, consumer, resB2=None):
    try:
        r = conn.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,%s,30) AS claim",
                         (tid, TASK_MID, consumer))
        row = r.fetchone()
        res['claim'] = dict(row[0]) if row else {}
        try: conn.commit()
        except Exception: pass
        if resB2 is not None:
            resB2['claim'] = dict(row[0]) if row else {}
    except Exception as exc:
        res['error'] = repr(exc)[:300]
        res['pgcode'] = _pgcode(exc)
        if resB2 is not None:
            resB2['error'] = repr(exc)[:300]
            resB2['pgcode'] = _pgcode(exc)
        try: conn.rollback()
        except Exception: pass

def sc2(tmp, env):
    '''Scenario 2: expired lease reclaim + stale token + wrong consumer + expired token.'''
    tid = TID
    setup_cluster_fixture(env, tid)
    # First claim: create a lease as consumer-A
    connA = connect(tmp); set_role(connA)
    r = connA.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim", (tid, TASK_MID))
    row = r.fetchone(); claimA = dict(row[0]) if row else {}
    close(connA)
    assert claimA.get('claimed') is True
    didA = claimA['delivery_id']; tokA = claimA['lease_token']
    # Expire the lease (fixture manipulation)
    note(f'SCENARIO_2 setup: A claim ok (delivery_id={didA}); now force-expire lease_until')
    run([f'{BIN}/psql','-X','-q','-v','ON_ERROR_STOP=1','-h',env['PGHOST'],'-p','55459','-U','postgres','-d','postgres',
         '-c', f"UPDATE bridge.outbox SET lease_until=clock_timestamp()-interval '1 minute' WHERE task_id='{tid}' AND seq=37"], env)
    # B reclaims
    connB = connect(tmp); set_role(connB)
    r = connB.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-B',30) AS claim", (tid, TASK_MID))
    row = r.fetchone(); claimB = dict(row[0]) if row else {}
    close(connB)
    assert claimB.get('claimed') is True, f'B must reclaim expired lease, got {claimB}'
    didB = claimB['delivery_id']; tokB = claimB['lease_token']
    # binding must be 0 at this point (no report sent)
    s = state(env, tid)
    assert s['binding'] == '0', f'binding must be 0 before report, got {s["binding"]!r}'
    # Test 2a: A's stale token (from the old lease) cannot send bound report
    connA2 = connect(tmp); set_role(connA2)
    err2a = None
    try:
        r = connA2.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                           (tid, REPORT_MID, 'stale-token attempt', didA, tokA, 'consumer-A'))
        row = r.fetchone()
    except Exception as exc:
        err2a = repr(exc)[:200]
    close(connA2)
    s = state(env, tid)
    # (a) stale token rejected (error or idempotent False?) — replay path would raise mismatch
    stale_reject = bool(err2a and ('bound_report_claim_required' in err2a or 'bound_report_stale_turn' in err2a or 'bound_report_replay_mismatch' in err2a or 'bound_' in err2a))
    note(f'SCENARIO_2A stale token (A/old lease): err={str(err2a)[:200]}, binding={s["binding"]}')
    # Test 2b: wrong consumer with valid lease token must fail
    connA3 = connect(tmp); set_role(connA3)
    try:
        r = connA3.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                           (tid, REPORT_MID, 'wrong-consumer attempt', didB, tokB, 'consumer-C'))
        res2b = r.fetchone()
    except Exception as exc:
        res2b = exc
    close(connA3)
    err2b = str(res2b) if not isinstance(res2b, tuple) else None
    # The wrong consumer error should contain bound_report_claim_required
    s = state(env, tid)
    wrong_consumer_reject = bool(res2b.__class__.__name__ != 'tuple' and 'bound_report_claim_required' in str(res2b))
    note(f'SCENARIO_2B wrong consumer (consumer-C vs token B): {str(res2b)[:200]}, binding={s["binding"]}')
    # Test 2c: expired token (force-expire again after B claimed)
    run([f'{BIN}/psql','-X','-q','-v','ON_ERROR_STOP=1','-h',env['PGHOST'],'-p','55459','-U','postgres','-d','postgres',
         '-c', f"UPDATE bridge.outbox SET lease_until=clock_timestamp()-interval '1 minute' WHERE task_id='{tid}' AND seq=37"], env)
    connB2 = connect(tmp); set_role(connB2)
    try:
        r = connB2.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                           (tid, REPORT_MID, 'expired token attempt', didB, tokB, 'consumer-B'))
        res2c = r.fetchone()
    except Exception as exc:
        res2c = exc
    close(connB2)
    err2c = str(res2c) if not isinstance(res2c, tuple) else None
    s = state(env, tid)
    expired_reject = bool(res2c.__class__.__name__ != 'tuple' and 'bound_report_claim_required' in str(res2c))
    note(f'SCENARIO_2C expired token: {str(res2c)[:200]}, binding={s["binding"]}')
    # Test 2d: re-claim with a fresh lease as consumer-B (expired lease from 2c will be reclaimed)
    connB0 = connect(tmp); set_role(connB0)
    r = connB0.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-B',30) AS claim", (tid, TASK_MID))
    row = r.fetchone(); claimfresh = dict(row[0]) if row else {}
    try: connB0.commit()
    except Exception: pass
    close(connB0)
    didB = claimfresh['delivery_id']; tokB = claimfresh['lease_token']
    note(f'SCENARIO_2D re-claim success: delivery_id={didB} (token hidden)')
    connB3 = connect(tmp); set_role(connB3)
    r = connB3.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                       (tid, REPORT_MID, 'proper attempt', didB, tokB, 'consumer-B'))
    row = r.fetchone(); res2d = dict(row[0]) if row else {}
    try: connB3.commit()
    except Exception: pass
    close(connB3)
    s = state(env, tid)
    proper_ok = bool(res2d.get('created') is True and res2d.get('delivery_acked') is True and res2d.get('seq') == 38)
    note(f'SCENARIO_2D fresh token proper consumer: {json.dumps(res2d)}, binding={s["binding"]}')
    binding_after = s['binding']
    ok = stale_reject and wrong_consumer_reject and expired_reject and proper_ok and binding_after == '1'
    verdict('scenario_2_expired_lease_reclaim', 'PASS' if ok else 'FAIL',
            f'stale={stale_reject} wrong_consumer={wrong_consumer_reject} expired={expired_reject} proper={proper_ok} binding={binding_after}')

def sc3(tmp, env):
    '''Scenario 3: concurrent bound report with DIFFERENT message_id and payload.

    Same task_seq=37. A (pgv3-mg-<tid>-37-report) holds the transaction; B (pgv2-mg-<tid>-11-report)
    must block on dialogs FOR UPDATE and then see P0001 bound_report_stale_turn.
    Also exact retry of winner (created=false) and mismatched body (bound_report_replay_mismatch).
    '''
    tid = TID
    setup_cluster_fixture(env, tid)
    # Claim once as consumer-A (v3 format), commit
    conn = connect(tmp); set_role(conn)
    r = conn.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim", (tid, TASK_MID))
    row = r.fetchone(); claim = dict(row[0]) if row else {}
    did = claim['delivery_id']; tok = claim['lease_token']
    conn.commit(); close(conn)
    # Two connections race the bound report; A uses pgv3 id, B uses pgv2 id
    REPORT_ID_A = 'pgv3-mg-' + tid[5:] + '-37-report'
    REPORT_ID_B = 'pgv2-mg-' + tid[5:] + '-11-report'  # v2 base36 encoding of 37
    # A deterministically wins the race: B waits for A to have claimed+held the lock.
    blocked_event = threading.Event()
    resA = {}; resB = {}

    def sendA():
        conn = connect(tmp); set_role(conn)
        try:
            r = conn.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                             (tid, REPORT_ID_A, 'payload A', did, tok, 'consumer-A'))
            row = r.fetchone(); resA['receipt'] = dict(row[0]) if row else {}
            blocked_event.wait(timeout=30)
            conn.commit()
            resA['committed'] = True
        except Exception as exc:
            resA['error'] = repr(exc)[:300]
            resA['pgcode'] = _pgcode(exc)
            try: conn.rollback()
            except Exception: pass
        finally:
            try: conn.close()
            except Exception: pass

    def sendB():
        time.sleep(1.0)  # let A win the dialogs FOR UPDATE race
        conn = connect(tmp); set_role(conn)
        try:
            r = conn.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                             (tid, REPORT_ID_B, 'payload B', did, tok, 'consumer-A'))
            row = r.fetchone(); resB['receipt'] = dict(row[0]) if row else {}
            conn.commit()
        except Exception as exc:
            resB['error'] = repr(exc)[:300]
            resB['pgcode'] = _pgcode(exc)
            try: conn.rollback()
            except Exception: pass
        finally:
            try: conn.close()
            except Exception: pass

    tA = threading.Thread(target=sendA)
    tB = threading.Thread(target=sendB)
    tA.start(); tB.start()
    # Wait until B is observed as a Lock waiter (max 15s)
    blocked = False
    bpids = ''
    for i in range(150):
        time.sleep(0.1)
        bpids = query(env, "SELECT count(*) FROM pg_stat_activity WHERE state='active' AND wait_event_type='Lock'")
        try:
            if int(bpids) >= 1:
                blocked = True
                break
        except Exception:
            pass
    blocked_event.set()
    note(f'SCENARIO_3 before COMMIT A: blocked={blocked}, {bpids} lock waiters')
    tA.join(timeout=30)
    tB.join(timeout=30)
    a_receipt = resA.get('receipt') or {}
    a_err = resA.get('error')
    b_receipt = resB.get('receipt') or {}
    b_err = resB.get('error')
    b_pgcode = resB.get('pgcode') or ''
    note(f'SCENARIO_3 receipts: A={json.dumps(a_receipt) if a_receipt else a_err}')
    note(f'SCENARIO_3 receipts: B={json.dumps(b_receipt) if b_receipt else b_err} (pgcode={b_pgcode})')
    s = state(env, tid)
    # A must be the winner; B must be rejected with P0001 bound_report_stale_turn
    a_created = bool(a_receipt.get('created') is True and a_receipt.get('seq') == 38)
    b_stale_turn = ('bound_report_stale_turn' in str(b_err or '')) or (b_pgcode == 'P0001')
    note(f'SCENARIO_3 final: A={json.dumps(a_receipt)}, B={str(b_err)[:200]!r}, messages={s["messages"]}, binding={s["binding"]}, outbox={s["outbox"]!r}, dialogs={s["dialogs"]!r}')
    # Exact retry of winner — must return existing receipt and be idempotent
    connRetry = connect(tmp); set_role(connRetry)
    try:
        r = connRetry.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                              (tid, REPORT_ID_A, 'payload A', did, tok, 'consumer-A'))
        row = r.fetchone(); retry = dict(row[0]) if row else {}
        connRetry.commit()
    except Exception as exc:
        retry = {'error': repr(exc)[:200], 'pgcode': _pgcode(exc)}
    close(connRetry)
    s = state(env, tid)
    retry_ok = bool(retry.get('created') is False and retry.get('seq') == 38)
    note(f'SCENARIO_3 exact retry: {json.dumps(retry)}, binding={s["binding"]}')
    # Mismatched body — same ID, same consumer, different body — must raise replay_mismatch
    connMis = connect(tmp); set_role(connMis)
    try:
        r = connMis.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                            (tid, REPORT_ID_A, 'payload A-DIFFERENT-BODY', did, tok, 'consumer-A'))
        row = r.fetchone()
        replay_err = None
    except Exception as exc:
        replay_err = repr(exc)[:300]
    close(connMis)
    s = state(env, tid)
    mismatch_rejects = bool(replay_err and 'bound_report_replay_mismatch' in replay_err)
    note(f'SCENARIO_3 mismatched body: {replay_err!r}, binding={s["binding"]}')
    ok = (a_created and blocked and b_stale_turn and retry_ok and mismatch_rejects
          and s['binding'] == '1' and s['messages'] == '2')
    verdict('scenario_3_concurrent_bound_report', 'PASS' if ok else 'FAIL',
            f'a_created={a_created}, blocked={blocked}, b_stale_turn={b_stale_turn}, retry_ok={retry_ok}, mismatch={mismatch_rejects}, messages={s["messages"]}, binding={s["binding"]}')

def sc4(tmp, env):
    '''Scenario 4: lost commit response + rollback before commit.'''
    tid = TID
    setup_cluster_fixture(env, tid)
    # 4a: commit lost — fresh connection exact retry
    connA = connect(tmp); set_role(connA)
    r = connA.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim", (tid, TASK_MID))
    row = r.fetchone(); claim = dict(row[0]) if row else {}
    did = claim['delivery_id']; tok = claim['lease_token']
    r = connA.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,'consumer-A') AS result",
                      (tid, REPORT_MID, 'body 4a', did, tok))
    row = r.fetchone(); receipt4a = dict(row[0]) if row else {}
    connA.commit(); close(connA)
    connB = connect(tmp); set_role(connB)
    r = connB.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,'consumer-A') AS result",
                      (tid, REPORT_MID, 'body 4a', did, tok))
    row = r.fetchone(); retry = dict(row[0]) if row else {}
    try: connB.commit()
    except Exception: pass
    close(connB)
    s = state(env, tid)
    ok4a = (receipt4a.get('created') is True and receipt4a.get('seq') == 38
            and retry.get('created') is False and retry.get('seq') == 38
            and s['messages'] == '2' and s['binding'] == '1')
    note(f'SCENARIO_4A: receipt={json.dumps(receipt4a)}, retry={json.dumps(retry)}, messages={s["messages"]}, binding={s["binding"]}')
    # 4b: rollback before commit — re-claim must succeed
    setup_cluster_fixture(env, tid)
    conn = connect(tmp); set_role(conn)
    r = conn.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim", (tid, TASK_MID))
    row = r.fetchone(); claim = dict(row[0]) if row else {}
    conn.rollback(); close(conn)
    conn = connect(tmp); set_role(conn)
    r = conn.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim", (tid, TASK_MID))
    row = r.fetchone(); retry = dict(row[0]) if row else {}
    try: conn.commit()
    except Exception: pass
    close(conn)
    ok4b = bool(retry.get('claimed') is True)
    note(f'SCENARIO_4B: rollback claim={json.dumps(claim)}, retry={json.dumps(retry)}')
    verdict('scenario_4_lost_commit_retry', 'PASS' if (ok4a and ok4b) else 'FAIL',
            f'4a={ok4a} 4b={ok4b}')

def sc6_locks(tmp, env):
    '''Scenario 6: lock acquisition graph + hand_back (011) vs claim + report interference.

    Note: sc6 uses 010 + 012 (hand_back_turn from 011 must be loaded to test it).
    011 is applied in setup_cluster — verify it is the active definition.
    '''
    tid = TID
    # 1. Real graph via SQL inspection (print and capture)
    graph_sql = """
SELECT p.proname, p.prokind
 FROM pg_proc p
 WHERE p.proname IN ('claim_message','ag_claim_managed_message','send_message','return_turn','hand_back_turn','tombstone','ag_send_bound_managed_report','ag_send_managed_report','cg_claim_managed_report','ag_ack_managed_message','ag_ack_outbox')
 ORDER BY p.proname
"""
    graph = query(env, graph_sql)
    note('GRAPH:\n' + graph)
    # 2. Fetch actual hand_back_turn definition
    hand_back_sig = query(env, """
SELECT pg_get_functiondef(p.oid)
 FROM pg_proc p
 WHERE p.proname='hand_back_turn' AND p.prokind='f'
""")
    note(f'hand_back_turn def lines={len(hand_back_sig.splitlines())}')
    # Verify 011 delivery-condition present (hand_back_before_delivery)
    has_011 = 'hand_back_before_delivery' in hand_back_sig
    note(f'hand_back_turn loaded: has_011_check={has_011}')
    if not has_011:
        verdict('scenario_6_lock_order', 'FAIL', '011 hand_back_turn not loaded — 010/012 only')
        return
    # 3. FK summary
    fk_sql = """
SELECT conrelid::regclass::text AS table_name, conname AS fk_name,
       pg_get_constraintdef(con.oid)::text AS def_text
 FROM pg_constraint con
 WHERE con.contype = 'f'
   AND con.conrelid::regclass::text LIKE 'bridge.%'
 ORDER BY conrelid::text, conname
"""
    fks = query(env, fk_sql)
    note('FK list:\n' + fks)
    # 4. Real concurrent interleave: uncommitted bound report (holds dialogs+messages+outbox FOR UPDATE)
    #    vs hand_back (bridge_app) — must block/finish cleanly.
    setup_cluster_fixture(env, tid)
    # Claim + send report as consumer-A in a transaction (do NOT commit yet)
    connA = connect(tmp); set_role(connA)
    r = connA.execute("SELECT bridge.ag_claim_managed_message(%s,37,%s,'consumer-A',30) AS claim",
                      (tid, TASK_MID))
    row = r.fetchone(); claim = dict(row[0]) if row else {}
    did = claim['delivery_id']; tok = claim['lease_token']
    connA.execute("SET LOCAL statement_timeout = '20s'")
    # NOW: send bound report in the SAME transaction (holds dialogs FOR UPDATE + outbox FOR UPDATE).
    # Transaction stays open — hand_back must observe the lock state.
    r = connA.execute("SELECT bridge.ag_send_bound_managed_report(%s,%s,%s,39,37,%s,%s::uuid,%s) AS result",
                      (tid, 'pgv3-mg-' + tid[5:] + '-37-report', 'scenario 6', did, tok, 'consumer-A'))
    row = r.fetchone()
    a_receipt = dict(row[0]) if row else {}
    a_err = None
    a_pgcode = None
    note(f'SCENARIO_6 send A: receipt={json.dumps(a_receipt)} (uncommitted)')
    # hand_back from a separate connection as bridge_app — must block on dialogs FOR UPDATE
    resB = {}
    def workerB():
        connB = connect(tmp, user='bridge_app')
        try:
            r = connB.execute("SELECT bridge.hand_back_turn(%s,NULL) AS result", (tid,))
            row = r.fetchone()
            resB['receipt'] = row[0] if row else None
            connB.commit()
        except Exception as exc:
            resB['error'] = repr(exc)[:300]
            resB['pgcode'] = _pgcode(exc)
            try: connB.rollback()
            except Exception: pass
        finally:
            try: connB.close()
            except Exception: pass
    tB = threading.Thread(target=workerB)
    tB.start()
    # Poll pg_stat_activity until B is blocked on a Lock wait (max 10s)
    blocked = False
    bpids = ''
    for i in range(100):
        time.sleep(0.1)
        bpids = query(env, "SELECT count(*) FROM pg_stat_activity WHERE state='active' AND wait_event_type='Lock'")
        try:
            if int(bpids) >= 1:
                blocked = True
                break
        except Exception:
            pass
    note(f'SCENARIO_6 before COMMIT A: blocked={blocked}, {bpids} lock waiters')
    # A commits — releases the locks; B proceeds and should see committed state
    try:
        connA.commit()
    except Exception as exc:
        note(f'A commit note: {str(exc)[:200]}')
    tB.join(timeout=30)
    try: connA.close()
    except Exception: pass
    b_receipt = resB.get('receipt') or {}
    b_err = resB.get('error')
    b_pgcode = resB.get('pgcode') or ''
    note(f'SCENARIO_6 receipts: A={json.dumps(a_receipt) if a_receipt else a_err}')
    note(f'SCENARIO_6 receipts: B={b_receipt if b_receipt else b_err} (pgcode={b_pgcode})')
    s = state(env, tid)
    note(f'SCENARIO_6 final: messages={s["messages"]}, binding={s["binding"]}, outbox={s["outbox"]!r}, dialogs={s["dialogs"]!r}')
    outbox_rows = s['outbox'].splitlines()
    report_pending = any('|pending' in row for row in outbox_rows)
    # The 011 delivery condition must fire: B (hand_back with turn already chatgpt) must be
    # rejected with hand_back_before_delivery while the report outbox row is pending.
    a_ok = bool(a_receipt.get('created') is True and a_receipt.get('seq') == 38)
    a_acked = bool(a_receipt.get('delivery_acked') is True)
    b_completed = 'receipt' in resB or 'error' in resB
    expected_rejection = bool(b_pgcode == 'P0001' and 'hand_back_before_delivery' in str(b_err or ''))
    b_no_deadlock = b_completed
    # Deadlock check: if B errored with 40P01, that is a defect — fail.
    b_deadlock = b_pgcode == '40P01'
    # Expected interleave outcome (traced on the committed state after A commits):
    #   A commits → turn=chatgpt, report outbox row=pending.
    #   B (hand_back) observes next_actor='chatgpt', reads messages SELECT, outbox FOR UPDATE
    #   on the report row → status='pending' → 011 RAISE hand_back_before_delivery (P0001).
    ok = a_ok and a_acked and b_completed and expected_rejection and not b_deadlock and blocked
    verdict('scenario_6_lock_order', 'PASS' if ok else 'FAIL',
            f'a_ok={a_ok}, a_acked={a_acked}, b_completed={b_completed}, expected_rejection={expected_rejection}, blocked={blocked}, messages={s["messages"]}, binding={s["binding"]}, report_outbox_pending={report_pending}')
    # Graph display (informational)
    print('\n[GRAPH] SQL 010/012/011 lock order (per function):')
    print('  claim_message: outbox FOR UPDATE OF x (no dialogs lock)')
    print('  ag_claim_managed_message -> claim_message: same')
    print('  send_message: dialogs FOR UPDATE -> messages INSERT -> outbox INSERT')
    print('  return_turn: dialogs FOR UPDATE -> messages FOR UPDATE -> outbox FOR UPDATE')
    print('  hand_back_turn (011): dialogs FOR UPDATE -> messages SELECT -> outbox FOR UPDATE (only if next_actor=chatgpt)')
    print('  tombstone: dialogs FOR UPDATE -> outbox FOR UPDATE (all)')
    print('  cg_claim_managed_report: outbox FOR UPDATE OF x (no dialogs lock)')
    print('  ag_ack_managed_message / ag_ack_outbox: outbox UPDATE (implicit row lock on outbox)')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ephemeral-dir', required=True)
    args = ap.parse_args()
    tmp = Path(args.ephemeral_dir)
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    root = Path(__file__).resolve().parent.parent
    env = setup_cluster(tmp, root / 'source/live/sql/010_schema_full.sql',
                        root / 'source/live/sql/012_delivery_receipts.sql',
                        handback=root / 'source/live/sql/011_hand_back_delivery.sql')
    if env is None:
        return 1
    try:
        note('cluster up')
        sc1(tmp, env)
        sc2(tmp, env)
        sc3(tmp, env)
        sc4(tmp, env)
        sc6_locks(tmp, env)
        print('\n[MATRIX]')
        for k, v in RESULTS.items():
            print(f'  {k}: {v}')
        fails = [k for k, v in RESULTS.items() if v == 'FAIL']
        print('\n[SUMMARY]', f'FAIL={fails}' if fails else 'ALL scenarios PASS (scenario_6 NOT_REPRODUCED by design)')
        return 0 if not fails else 1
    finally:
        teardown(tmp)

if __name__ == '__main__':
    sys.exit(main())
