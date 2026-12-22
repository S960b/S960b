"""Install reviewed Kali files only. No SQL, service or session commands."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import time
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
HOME = Path('/home/kali')
STAGES = ROOT / 'source/installed_stages'
K = 'hermes-pg-stage39-operator-session'
REG = 'hermes-pg-registration'
V = 'hermes-pg-stage35v'
GATEWAY = REG + '/releases/stage65r-d48612c6b415/gateway65r-r2.pyz'
GPIN = REG + '/gateway-maintenance-65r/gateway.sha256'
BASE_ZIP = 'f89d26952523f66d1f19a2fce65c59f95faadb57973c8e8da4175785f14b15a0'
BASE_SUM = '95eb1296b6cce9b4360636b632843861e475b36b0985fa2157ceb2fe141161e6'
LOCAL = [
    'hermes-pg-stage34d-write-adapter/managed_agent_cli34d.py',
    REG + '/firstturn-admission/auto_admit.py',
    'bridge-pg-v2/bridge_pg/static/login.js',
    'bridge-pg-v2/bridge_pg/static/taskboard.js',
    'bridge-pg-v2/bridge_pg/taskboard_v2.py',
    'hermes-pg-stage37b2c-claim-intent/first_receive.mjs',
    'hermes-pg-stage37b2c-claim-intent/mt-pg-inbox-managed-stage37b2c-unregistered.mjs',
    K+'/391_autostart_session.sh', K+'/inbox_watchdog.sh',
    K+'/test_stage39.py', K+'/stage39.py', K+'/SHA256SUMS',
]
MCP = [
    'hermes-pg-stage35c-static-guard/runtime35c.py',
    'hermes-pg-stage35c-static-guard/signed_send56.py',
    'hermes-pg-stage35g-managed-runtime/service35g.py',
    V+'/stage35v.zip', GATEWAY, GPIN,
]


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    meta = path.lstat()
    need(path.resolve() == path and stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1
         and meta.st_uid == os.getuid() and not meta.st_mode & 0o022
         and meta.st_size <= 16_777_216, 'untrusted '+path.name)
    return path.read_bytes()


def sync_dir(parent):
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, data, expected):
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
            os.fchmod(out.fileno(), mode)
            out.flush()
            os.fsync(out.fileno())
        need(read(path) == expected, 'concurrent update '+path.name)
        os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def repack(raw, name, old, new):
    # Preserve the executable prefix and all non-target members.
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as src:
        names = src.namelist()
        need(len(set(names)) == len(names) and name in names, 'zip inventory')
        before = src.read(name)
        need(before.count(old) == 1, 'archive pin mismatch '+name)
        after = before.replace(old,new)
        compile(after, name, 'exec')
        out.write(raw[:min(i.header_offset for i in src.infolist())])
        with zipfile.ZipFile(out,'w') as dst:
            dst.comment = src.comment
            for item in src.infolist():
                dst.writestr(item, after if item.filename == name else src.read(item))
    with zipfile.ZipFile(out) as check:
        need(check.testzip() is None and check.read(name) == after, 'archive verification')
    return out.getvalue()


def plan(group):
    records = {f['source']:f for f in json.loads(read(ROOT/'AUDIT_MANIFEST.json'))['files']
               if 'runtime_plugins' not in f['path']}
    before, after = {}, {}
    for rel in (LOCAL if group == 'local' else MCP):
        before[rel] = read(HOME/rel)
        if rel == K+'/SHA256SUMS':
            baseline = BASE_SUM
            data = read(STAGES/rel)
        elif rel == V+'/stage35v.zip':
            baseline = BASE_ZIP
            need(sha(before[rel]) == baseline,'35v baseline')
            old = records[V+'/stage35v.zip:runtime35v.py']
            with zipfile.ZipFile(io.BytesIO(before[rel])) as z:
                need(sha(z.read('runtime35v.py')) == old['baseline_source_sha256'],'runtime35v drift')
            data = repack(before[rel], 'runtime35v.py', sha(before[MCP[2]]).encode(),sha(after[MCP[2]]).encode())
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                need(z.read('runtime35v.py') == read(ROOT/old['path']), 'runtime35v mismatch')
        elif rel == GATEWAY:
            baseline = read(STAGES/GPIN).split()[0].decode()
            need(sha(before[rel]) == baseline, 'gateway baseline')
            data = repack(before[rel], '__main__.py', BASE_ZIP.encode(),sha(after[MCP[3]]).encode())
        elif rel == GPIN:
            baseline = records[rel]['source_sha256']
            data = (sha(after[GATEWAY])+'  '+str(HOME/GATEWAY)+'\n').encode()
        else:
            rec = records[rel]
            baseline = rec['baseline_source_sha256']
            data = read(ROOT/rec['path'])
            need(sha(data) == rec['published_sha256'],'candidate drift '+rel)
        need(sha(before[rel]) == baseline, 'baseline drift '+rel)
        if rel.endswith('.py'):
            compile(data, rel, 'exec')
        after[rel] = data
    return before, after


def switch(before, after, validate):
    written = []
    try:
        for rel,data in after.items():
            replace(HOME/rel, data, before[rel])
            written.append(rel)
        for rel,data in after.items():
            need(read(HOME/rel) == data,'write mismatch '+rel)
        validate()
    except BaseException:
        for rel in reversed(written):
            replace(HOME/rel,before[rel],after[rel])
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('group', choices=('local','gateway'))
    parser.add_argument('action', choices=('check','install'))
    args = parser.parse_args()
    os.umask(0o077)
    need(Path.home() == HOME and os.getuid() == os.geteuid() != 0, 'Kali user only')
    for line in read(ROOT/'maintenance/SHA256SUMS').decode().splitlines():
        digest, rel = line.split('  ')
        need(sha(read(ROOT/rel)) == digest,'release drift '+rel)
    before, after = plan(args.group)
    spec = importlib.util.spec_from_file_location('keeper', STAGES/K/'stage39.py')
    keeper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(keeper)
    keeper.owner()
    def validate():
        if args.group == 'local':
            keeper.check_config()
            for line in read(HOME/K/'SHA256SUMS').decode().splitlines():
                digest, name = line.split('  ')
                need(sha(read(HOME/K/name)) == digest, 'keeper manifest '+name)
    if args.group == 'local':
        original = keeper.read_private
        def overlay(path, *a, **kw):
            rel = str(path.relative_to(HOME))
            return after[rel] if rel in after else original(path,*a,**kw)
        with patch.object(keeper, 'read_private', overlay):
            keeper.check_config()
        for line in after[K+'/SHA256SUMS'].decode().splitlines():
            digest, name = line.split('  ')
            rel = K+'/'+name
            data = after[rel] if rel in after else read(HOME/rel)
            need(sha(data) == digest, 'keeper manifest '+name)
    print('PREFLIGHT_OK',args.group,len(after))
    if args.action == 'check':
        return
    backup = ROOT/('backup-'+args.group)
    backup.mkdir(mode=0o700)
    for rel, data in before.items():
        p = backup/rel
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        sync_dir(p.parent)
        need(read(p)==data,'backup '+rel)
    with keeper.guard_lock():
        if args.group == 'local':
            doc = keeper.session_read()
            if doc and doc['status'] == 'active':
                now = int(time.time())
                keeper.validate_gate(now)
                keeper.validate_permit(now,doc['deadline_unix'])
                keeper.watchdog_running()
        else:
            # Gateway archive replacement is only for a stopped user service.
            import subprocess
            state = subprocess.check_output(['systemctl','--user','show',
                'hermes-pg-stage35c-static-shadow.service','-p','ActiveState','--value'],text=True)
            need(state.strip() == 'inactive', 'gateway still running')
        switch(before,after,validate)
    print('INSTALLED_FILES',args.group,len(after),'backup',backup)
    print('RESTART_REQUIRED_FOR_RESIDENT_PROCESSES')


if __name__ == '__main__':
    main()
