"""Explicit actor-bound SQL client; not installed in running services in Stage 33C.

No actor, sender or recipient argument is accepted. Real DB role and SQL function
ACL must agree. Both actors use separate Stage 33B credentials. No dynamic SQL.
"""
from __future__ import annotations
import os, re, stat
from pathlib import Path
from typing import Any

CFG = Path('/home/kali/.config/bridge-pg-v2/actor-credentials')
ROLES = ('bridge_chatgpt', 'bridge_agent')
HOST = '127.0.0.1'
PORT = 15433


def _bridge_diag58(exc, component):
    """Emit only fixed categories; never stringify an exception or log its payload."""
    try:
        import os
        import stat
        import time
        import fcntl
        from pathlib import Path
        state = getattr(exc, "sqlstate", None)
        if type(state) is not str:
            state = ""
        # AdapterError deliberately strips SQLSTATE. Its own known safe code is
        # compared literally, never written verbatim or taken from server data.
        if state == "28P01" or state.startswith("28"):
            category = "db_authentication"
        elif state == "42501":
            category = "db_permission_denied"
        elif state == "57014":
            category = "db_query_cancelled_or_timeout"
        elif state == "55P03":
            category = "db_lock_unavailable"
        elif state == "40P01":
            category = "db_deadlock"
        elif state == "40001":
            category = "db_serialization_conflict"
        elif state == "53300":
            category = "db_connection_capacity"
        elif state == "57P01":
            category = "db_shutdown"
        elif state.startswith("08"):
            category = "db_connection_failure"
        elif state.startswith("23"):
            category = "db_constraint_failure"
        elif state == "P0001":
            category = "db_application_rejection"
        elif state:
            category = "db_other_sqlstate"
        elif isinstance(exc, TimeoutError):
            category = "local_timeout"
        elif isinstance(exc, ConnectionError):
            category = "local_connection_failure"
        elif isinstance(exc, OSError):
            category = "local_os_error"
        elif type(exc).__module__.startswith("psycopg") and type(exc).__name__ in ("OperationalError", "ConnectionTimeout"):
            category = "db_transport_or_connect_failure"
        elif type(exc).__name__ == "AdapterError" and getattr(exc,"args",()) == ("actor_database_unavailable",):
            category = "actor_database_failure_see_adapter"
        elif type(exc).__name__ == "AdapterError" and getattr(exc,"args",()) == ("actor_identity_mismatch",):
            category = "actor_identity_mismatch"
        elif type(exc).__name__ == "AdapterError":
            category = "actor_adapter_rejection"
        else:
            category = "internal_failure"
        if component not in ("store","actor_adapter","managed_agent_cli"):
            return
        # Local same-user private append log. No symlink following, no new dirs
        # at runtime. Bounded to 1 MiB; rotate only under exclusive file lock by
        # truncating oldest accumulated log in place. Never affects primary path.
        root = Path.home()/".local/state/bridge-pg-v2"
        st = root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077:
            return
        fd = os.open(root/"diagnostics58.log", os.O_WRONLY|os.O_APPEND|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK, 0o600)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1 or stat.S_IMODE(st.st_mode)!=0o600:
                return
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                return
            if os.fstat(fd).st_size>=1048576:
                os.ftruncate(fd,0)
            stamp=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
            os.write(fd,(stamp+" "+component+" "+category+"\n").encode("ascii"))
        finally:
            os.close(fd)
    except Exception:
        pass  # Diagnostics must never change delivery/error behavior.


class AdapterError(Exception):
    pass

def _password_for(role: str) -> str:
    if role not in ROLES:
        raise AdapterError('invalid_actor')
    if CFG.is_symlink() or not CFG.is_dir() or CFG.stat().st_uid != os.geteuid() or stat.S_IMODE(CFG.stat().st_mode) != 0o700:
        raise AdapterError('unsafe_actor_credential_directory')
    path = CFG / (role + '.pgpass')
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or stat.S_IMODE(st.st_mode) != 0o600 or st.st_nlink != 1 or st.st_size > 256:
                raise AdapterError('unsafe_actor_password_file')
            raw = os.read(fd, 257).decode('ascii')
        finally:
            os.close(fd)
    except (OSError, UnicodeError) as e:
        raise AdapterError('actor_password_file_unavailable') from None
    fields = raw.rstrip('\n').split(':')
    if len(fields) != 5 or fields[:4] != ['127.0.0.1','15432','bridge',role] or not re.fullmatch(r'[A-Za-z0-9_-]{64}', fields[-1]):
        raise AdapterError('actor_password_file_invalid')
    return fields[-1]

class _Base:
    __slots__ = ('_role',)
    def __init__(self, role: str):
        if role not in ROLES:
            raise AdapterError('invalid_actor')
        self._role = role
    def _connect(self):
        if any(os.environ.get(k) for k in ('PGPASSWORD','PGSERVICE','PGOPTIONS')):
            raise AdapterError('inherited_libpq_environment_denied')
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(host=HOST,port=PORT,dbname='bridge',user=self._role,
            password=_password_for(self._role),connect_timeout=6,
            application_name='bridge_pg_v2_actor',row_factory=dict_row)
    def _one(self, sql: str, args: tuple[Any, ...] = ()):  # ONLY static SQL from methods
        try:
            with self._connect() as cn, cn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout='10000ms'")
                cur.execute('SELECT session_user AS session, current_user AS current')
                identity = cur.fetchone()
                if identity != {'session': self._role, 'current': self._role}:
                    raise AdapterError('actor_identity_mismatch')
                cur.execute(sql, args)
                d=cur.fetchone()
                return d['result'] if d else None
        except AdapterError:
            raise
        except Exception as e:
            _bridge_diag58(e, 'actor_adapter')
            raise AdapterError('actor_database_unavailable') from None
    def health(self) -> dict:
        return self._one('SELECT bridge.health() AS result')
    def list_dialogs(self, offset: int = 0, limit: int = 20):
        return self._one('SELECT bridge.list_dialogs(%s,%s) AS result',(offset,limit))
    def view_dialog(self, task_id: str, offset: int=0, limit: int=20):
        return self._one('SELECT bridge.view_dialog(%s,%s,%s) AS result',(task_id,offset,limit))
    def dialog_metadata(self, task_id: str):
        return self._one('SELECT bridge.dialog_metadata(%s) AS result',(task_id,))
    def delivery_status(self, task_id: str, seq: int):
        return self._one('SELECT bridge.delivery_status(%s,%s) AS result',(task_id,seq))
    def send_status(self, task_id: str, message_id: str):
        return self._one('SELECT bridge.send_status(%s,%s) AS result',(task_id,message_id))

class ChatGPTActorDB(_Base):
    def __init__(self): super().__init__('bridge_chatgpt')
    def create_dialog(self, request_id: str, title: str):
        return self._one('SELECT bridge.cg_create_dialog(%s,%s) AS result',(request_id,title))
    def send_message(self, task_id: str, message_id: str, kind: str, body: str, expected_version: int | None = None):
        return self._one('SELECT bridge.cg_send_message(%s,%s,%s,%s,%s) AS result',(task_id,message_id,kind,body,expected_version))
    def return_turn(self, task_id: str, message_id: str, expected_version: int | None = None):
        return self._one('SELECT bridge.cg_return_turn(%s,%s,%s) AS result',(task_id,message_id,expected_version))
    def tombstone(self, task_id: str, expected_version: int):
        return self._one('SELECT bridge.cg_tombstone_dialog(%s,%s) AS result',(task_id,expected_version))
    def creation_status(self, request_id: str):
        return self._one('SELECT bridge.creation_status(%s) AS result',(request_id,))

class AgentActorDB(_Base):
    def __init__(self): super().__init__('bridge_agent')
    def send_report(self, task_id: str, message_id: str, kind: str, body: str, expected_version: int | None = None):
        return self._one('SELECT bridge.ag_send_message(%s,%s,%s,%s,%s) AS result',(task_id,message_id,kind,body,expected_version))
    def claim_message(self, task_id: str, seq: int, message_id: str, consumer: str, lease_seconds: int = 3600):
        return self._one('SELECT bridge.ag_claim_message(%s,%s,%s,%s,%s) AS result',(task_id,seq,message_id,consumer,lease_seconds))
    def claim_outbox(self, consumer: str, limit: int=10, lease_seconds: int=60):
        # Agent claims carry body and lease-token; no analogous public ChatGPT method.
        import psycopg
        try:
            with self._connect() as cn, cn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout='10000ms'")
                cur.execute('SELECT session_user AS session, current_user AS current')
                if cur.fetchone() != {'session':self._role,'current':self._role}:
                    raise AdapterError('actor_identity_mismatch')
                cur.execute('SELECT * FROM bridge.ag_claim_outbox(%s,%s,%s)',(consumer,limit,lease_seconds))
                return list(cur.fetchall())
        except AdapterError:
            raise
        except Exception as _diagnostic_exc58:
            _bridge_diag58(_diagnostic_exc58, 'actor_adapter')
            raise AdapterError('actor_database_unavailable') from None
    def ack_outbox(self, delivery_id: int, lease_token: str, consumer: str):
        return self._one('SELECT bridge.ag_ack_outbox(%s,%s::uuid,%s) AS result',(delivery_id,lease_token,consumer))
    def release_outbox(self, delivery_id: int, lease_token: str, consumer: str, retry_seconds: int=10, error: str|None =None):
        return self._one('SELECT bridge.ag_release_outbox(%s,%s::uuid,%s,%s,%s) AS result',(delivery_id,lease_token,consumer,retry_seconds,error))
