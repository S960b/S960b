"""Verify the source tree only. --write regenerates pins from reviewed sources."""
import argparse
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / 'source'
STAGES = ROOT / 'installed_stages'
K = STAGES/'hermes-pg-stage39-operator-session'
D = STAGES/'hermes-pg-stage37b2c-claim-intent'
G = STAGES/'hermes-pg-stage35g-managed-runtime'
C = STAGES/'hermes-pg-stage35c-static-guard'
V = STAGES/'hermes-pg-stage35v'
A = STAGES/'hermes-pg-stage34d-write-adapter'
PLUGIN = D/'mt-pg-inbox-managed-stage37b2c-unregistered.mjs'


def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(path.name)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(write=False):
    def update(path, data):
        if path.is_symlink():
            raise ValueError(path.name)
        if path.exists() and path.read_bytes() == data:
            return
        if not write:
            raise ValueError('stale pin or copy ' + path.name)
        path.write_bytes(data)

    def pin(path, entries):
        src = path.read_text()
        for marker, target in entries:
            pattern = '(' + re.escape(marker) + r"[^\n]*?['\"])[a-f0-9]{64}(['\"])"
            src, count = re.subn(pattern, lambda m: m[1]+sha(target)+m[2], src)
            if count != 1:
                raise ValueError('ambiguous pin ' + marker)
        update(path, src.encode())

    update(ROOT/'runtime_plugins/plugin_1.mjs', PLUGIN.read_bytes())
    pin(G/'service35g.py', [("C/'"+name+"'", C/name) for name in
        ('static_guard35c.py','managed_mcp35c.py','runtime35c.py','signed_send56.py','reserve56.py','wire56.py')]
        + [("G/'guard35g.py'",G/'guard35g.py')])
    pin(V/'runtime35v.py', [("'"+name+"':", G/name) for name in
                            ('service35g.py','stage35g.py','stream35g.py')])
    entries = [('CANDIDATE_SHA256 =',PLUGIN), ('WATCHDOG_SHA =',
                 STAGES/'hermes-pg-stage37a-permission-control/stage37a.py')]
    for rel in re.findall(r"read_private\(Path\('/home/kali/([^']+)'\)", (K/'stage39.py').read_text()):
        path = ROOT/'live'/rel.split('/',1)[1] if rel.startswith('bridge-pg-v2/') else STAGES/rel
        entries.append((rel,path))
    entries += [("CANDIDATE.parent / '"+name+"'", D/name) for name in
                ('first_receive.mjs','signed_receive56.mjs','wire56.mjs','intent37b2c.mjs')]
    if len(entries) != 16:
        raise ValueError('keeper pin inventory changed')
    pin(K/'stage39.py', entries)
    names = ('390_install_and_open.sh','391_autostart_session.sh','391_start_session.sh',
             '392_status_readonly.sh','393_close_session.sh','stage39.py','test_stage39.py',
             'stage39-keeper.service','stage39-keeper.timer','README_RU.md','inbox_watchdog.sh')
    update(K/'SHA256SUMS', ''.join(sha(K/n)+'  '+n+'\n' for n in names).encode())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    generate(parser.parse_args().write)
    print('SOURCE_PINS_OK')
