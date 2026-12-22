"""Offline regression tests. No system profiles, network, installed state or SQL."""
from pathlib import Path
import hashlib
from cryptography.exceptions import InvalidSignature
import io
import json
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import ModuleType, SimpleNamespace

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1] / 'source'
STAGES = ROOT / 'installed_stages'
sys.path[:0] = [str(STAGES / ('hermes-pg-' + part)) for part in (
    'stage34d-write-adapter', 'stage35c-static-guard', 'registration/firstturn-admission')]
import managed_agent_cli34d as cli
import runtime35c as runtime
from wire56 import sign_wire
from reserve56 import Reservation
import auto_admit as admit
sys.path.insert(0, str(ROOT / 'live'))
# No AGENT database driver needed by the WSGI unit tests.
with patch.dict(sys.modules, {'psycopg': ModuleType('psycopg'),
                             'psycopg.rows': SimpleNamespace(dict_row=None)}):
    from bridge_pg import taskboard_v2 as board

TID = 'task_' + 'a' * 32
TOKEN = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'


class Delivery(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.root = Path(self.home.name)
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key()
        self.head = dict(task_id=TID, registered=True, dispatch_enabled=True, last_seq=36,
                         version=38, next_actor='chatgpt', state='active')

    def task(self, seq, returned=False):
        mid = 't' + str(seq)
        return {'task_id': TID, 'seq': seq, 'from':'chatgpt', 'to':'mt', 'kind':'task',
                'returned':returned, 'message_id':mid,
                'body':sign_wire(self.key, TID, mid, seq, seq-1, 'Данные ' + mid)}

    def first(self, *rows):
        return admit.first_task(dict(task_id=TID, seq=len(rows), waiting_for='mt',
                                     messages=list(rows)), TID, self.public)

    def test_returned_then_replacement(self):
        self.assertEqual(self.first(self.task(2), self.task(1, True))[1], 'Данные t2')
        self.assertEqual(self.first(self.task(1))[1], 'Данные t1')
        self.assertEqual(self.first(self.task(2), {'task_id':TID, 'seq':1, 'from':'mt',
                         'to':'chatgpt','returned':False})[1], 'Данные t2')

    def test_two_consecutive_chatgpt_tasks_admit_latest(self):
        # Incident #15: two ChatGPT->agent tasks (seq 1, seq 2) are both valid and
        # the newer (seq 2) is admitted; admission is bound to the latest message.
        row, body = self.first(self.task(2), self.task(1))
        self.assertEqual(row['seq'], 2)
        self.assertEqual(row['message_id'], 't2')
        self.assertEqual(body, 'Данные t2')

    def test_returned_only_without_replacement_does_not_admit(self):
        with self.assertRaises(RuntimeError):
            self.first(self.task(1, True))

    def test_invalid_signature_does_not_admit(self):
        row = self.task(2)
        row['body'] = row['body'][:-1] + ('A' if row['body'][-1] != 'A' else 'B')
        with self.assertRaises(InvalidSignature):
            self.first(row, self.task(1))

    def test_malformed_sequence_does_not_admit(self):
        with self.assertRaises(RuntimeError):
            self.first(self.task(2), dict(self.task(1), seq=3))
        prior = dict(self.task(1), message_id='t2',
                     body=sign_wire(self.key, TID, 't2', 1, 0, 'prior'))
        with self.assertRaisesRegex(RuntimeError, 'duplicate_message'):
            self.first(self.task(2), prior)

    def test_wire_sequence_must_match(self):
        with self.assertRaisesRegex(RuntimeError, 'wire_sequence'):
            self.first(dict(self.task(1), seq=2, message_id='t2'), self.task(1, True))

    def test_recheck_revocation_under_lock(self):
        with patch.object(admit,'AUTH',self.root), patch.object(admit,'revocation',
                return_value={'global':True,'tasks':set()}):
            with self.assertRaisesRegex(RuntimeError,'revoked'):
                admit.admit('sid','epoch',self.key,TID,self.task(1),'text')
        self.assertFalse(any(self.root.iterdir()))

    def send(self, db, reservation, version):
        with patch.object(runtime,'cg_db',return_value=db), patch.object(
                runtime,'permitted',return_value=True), patch.object(
                runtime,'load_reservation',return_value=reservation):
            return runtime.send(TID,'mid','body',version)

    def test_stale_version_no_reservation(self):
        db = Mock()
        db._one.return_value = self.head
        res = Reservation(self.root/'journal',self.key,TID)
        res.initialize()
        with self.assertRaisesRegex(runtime.Invalid,'version_conflict'):
            self.send(db,res,37)
        self.assertEqual(db._one.call_count,1)
        with res.tx() as sql:
            self.assertEqual(sql.execute('SELECT count(*) FROM reservations').fetchone(),(0,))

    def test_uncertain_send_exact_retry(self):
        db = Mock()
        res = Reservation(self.root/'journal',self.key,TID)
        res.initialize()
        db._one.side_effect = [self.head, TimeoutError(),
            dict(self.head,version=39,last_seq=37,next_actor='agent'),
            dict(task_id=TID,message_id='mid',seq=37,sender='chatgpt',recipient='agent',
                 returned=False,created=False)]
        with self.assertRaisesRegex(runtime.Invalid,'send_outcome_uncertain'):
            self.send(db,res,38)
        self.assertFalse(self.send(db,res,38)['created'])
        self.assertEqual(db._one.call_count,4)
        self.assertEqual(db._one.call_args_list[1],db._one.call_args_list[3])

    def test_legacy_and_v2(self):
        self.assertTrue(cli.report_ids(TID,37)[1].endswith('-11-report'))
        self.assertTrue(cli.report_ids(TID,37)[0].endswith('-37-report'))
        self.assertLessEqual(len(cli.report_ids(TID,2**53-2)[0]),64)
        path = self.root/'state.json'
        mid = cli.report_ids(TID,37)[0]
        record = dict(seq=37, phase='prompt_attempted', delivery_id=3, lease_token=TOKEN,
                      message_id='t37', report_id=mid)
        path.write_text(json.dumps({'inflight':{TID:record}}))
        path.chmod(0o600)
        self.assertEqual(cli._f07_reservation(TID,mid,37,path,source_id='t37'), (37,3,TOKEN))
        with self.assertRaisesRegex(ValueError,'bound_reservation_mismatch'):
            cli._f07_reservation(TID,mid,37,path,source_id='other')
        with self.assertRaisesRegex(ValueError,'bound_report_id_mismatch'):
            cli._f07_reservation(TID,cli.report_ids(TID,37)[1],37,path,source_id='t37')

    def test_error_classification(self):
        try:
            try:
                raise ConnectionRefusedError()
            except ConnectionRefusedError:
                raise RuntimeError('actor_database_unavailable') from None
        except RuntimeError as err:
            self.assertTrue(cli.database_failure(err))
        self.assertFalse(cli.database_failure(RuntimeError('actor_database_unavailable')))

    def test_append_race_and_disconnect(self):
        mid = cli.report_ids(TID,37)[0]
        args = SimpleNamespace(command='append',task_id=TID,kind='report',consumer=cli.CONSUMER,
            message_id=mid,head=cli.read.version_token(TID,38),body_file='fake')
        page = dict(self.head,last_seq=37,next_actor='agent',messages=[dict(seq=37,message_id='t37',
                    sender='chatgpt',recipient='agent',kind='task',returned=False)])
        for reason,expected in [('bound_report_stale_turn','version_conflict'),
                                ('message_id_conflict','message_id_conflict'),
                                ('unknown','report_commit_unconfirmed'),
                                (None,'report_commit_unconfirmed_database_unavailable')]:
            err = RuntimeError()
            err.sqlstate = 'P0001'
            err.diag = SimpleNamespace(message_primary=reason)
            try:
                try:
                    raise err if reason else ConnectionRefusedError()
                except Exception:
                    raise RuntimeError('actor_database_unavailable') from None
            except RuntimeError as wrapped:
                db=Mock()
                db._one.side_effect=[page,wrapped,{'found':False}]
            with patch.object(cli,'_bridge_diag58'), patch.object(cli,'guarded_body',return_value='payload'), \
                 patch.object(cli,'_f07_reservation',return_value=(37,4,TOKEN)):
                with self.assertRaisesRegex(cli.Denied,'^'+expected+'$'):
                    cli.dispatch(args,db,write_allowed=True)
                self.assertEqual(db._one.call_count,3)
                self.assertIn('report_status',db._one.call_args.args[0])

    def test_report_recovery(self):
        mid = cli.report_ids(TID,37)[0]
        args = SimpleNamespace(command='append',task_id=TID,kind='report',consumer=cli.CONSUMER,
            message_id=mid,head=cli.read.version_token(TID,38),body_file='fake')
        page = dict(self.head,last_seq=37,next_actor='agent',messages=[dict(seq=37,message_id='t37',
                    sender='chatgpt',recipient='agent',kind='task',returned=False)])
        receipt = dict(task_id=TID,message_id=mid,seq=38,version=39,sender='agent',
                       recipient='chatgpt',returned=False,created=True,delivery_acked=True)
        for error,status,count,ok in [(ValueError('bound_state_invalid'),'delivered',1,False),
                (cli.MissingReservation(),'leased',2,False),
                (cli.MissingReservation(),'delivered',3,True),(None,None,2,True)]:
            db = Mock()
            db._one.side_effect = [page,dict(status=status,delivery_id=4),receipt] if error else [page,receipt]
            with patch.object(cli,'_f07_reservation',side_effect=error,return_value=(37,4,TOKEN)), \
                 patch.object(cli,'guarded_body',return_value='report'):
                if ok:
                    self.assertTrue(cli.dispatch(args,db,write_allowed=True)['created'])
                else:
                    with self.assertRaises(cli.Denied):
                        cli.dispatch(args,db,write_allowed=True)
            self.assertEqual(db._one.call_count,count)


class Board(unittest.TestCase):
    def test_login(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'credentials'
            board._write_auth(p,board.make_credentials('test-only-password'))
            app = board.App(catalog=object(),auth_file=p)
            data = b'username=owner&password=test-only-password'
            env = dict(HTTP_HOST='127.0.0.1:8789',REMOTE_ADDR='127.0.0.1',
                HTTP_ORIGIN='http://127.0.0.1:8789',CONTENT_LENGTH=str(len(data)),
                CONTENT_TYPE='application/x-www-form-urlencoded;charset=UTF-8')
            def request(method,path,**options):
                capture = Mock()
                body = app({**env,'REQUEST_METHOD':method,'PATH_INFO':path,
                            'wsgi.input':io.BytesIO(data),**options},capture)[0]
                status,headers = capture.call_args.args
                return int(status[:3]),dict(headers),body
            self.assertIn(b'/login.js',request('GET','/login')[2])
            self.assertEqual(request('GET','/login.js')[0],200)
            self.assertEqual(request('GET','/api/dialogs')[0],401)
            self.assertEqual(request('POST','/login',CONTENT_LENGTH='5000')[0],409)
            code,headers,_ = request('POST','/login')
            self.assertEqual(code,200)
            cookie = headers['Set-Cookie'].split(';')[0]
            self.assertIn(b'taskboard.js',request('GET','/',HTTP_COOKIE=cookie)[2])
            with patch.object(board.time,'time',return_value=9999999999):
                self.assertEqual(request('GET','/api/dialogs',HTTP_COOKIE=cookie)[0],401)

if __name__ == '__main__':
    unittest.main()
