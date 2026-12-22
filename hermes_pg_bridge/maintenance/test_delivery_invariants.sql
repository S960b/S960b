-- Isolated invariants: bound replay/free reply/lease fencing/hand_back/at-most-once.
-- Runs after test_delivery.sql in the same disposable cluster (port 55439).
BEGIN;
SET LOCAL plpgsql.check_asserts=on;
INSERT INTO bridge.dialogs(task_id,request_id,title,initiator,next_actor,last_seq,version)
 VALUES ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','fixture','fixture','chatgpt','agent',37,39);
INSERT INTO bridge.managed_dialogs(task_id,request_id,dispatch_enabled,activated_at)
 VALUES ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','fixture',true,clock_timestamp());
INSERT INTO bridge.messages(task_id,seq,message_id,sender,recipient,kind,body) VALUES
 ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',37,'t37','chatgpt','agent','task','fixture');
INSERT INTO bridge.outbox(task_id,seq,recipient,status,lease_owner,lease_token,lease_until,attempts)
 VALUES ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',37,'agent','pending',NULL,NULL,NULL,0);

SET LOCAL SESSION AUTHORIZATION bridge_agent;
DO $t$ DECLARE tid text:='task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'; lease jsonb;
BEGIN
 lease:=bridge.ag_claim_managed_message(tid,37,'t37','mt-pg-managed',30);
 ASSERT lease->>'claimed'='true';
 PERFORM set_config('inv.did', lease->>'delivery_id', true);
 PERFORM set_config('inv.tok', lease->>'lease_token', true);
 ASSERT bridge.ag_claim_managed_message(tid,37,'t37','other',30)->>'claimed'='false';
END $t$;
RESET SESSION AUTHORIZATION;

UPDATE bridge.outbox SET lease_until=clock_timestamp()-interval '1 minute'
 WHERE task_id='task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' AND seq=37;

SET LOCAL SESSION AUTHORIZATION bridge_agent;
DO $t$ DECLARE tid text:='task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
 mid text:='pgv3-mg-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-37-report';
 lease2 jsonb; receipt jsonb; again jsonb; did bigint; tok uuid; did2 bigint; tok2 uuid;
BEGIN
 did:=current_setting('inv.did')::bigint; tok:=current_setting('inv.tok')::uuid;
 lease2:=bridge.ag_claim_managed_message(tid,37,'t37','other',300);
 ASSERT lease2->>'claimed'='true';
 BEGIN
  PERFORM bridge.ag_send_bound_managed_report(tid,mid,'answer',39,37,did,tok,'mt-pg-managed');
  ASSERT false,'stale token accepted';
 EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='bound_report_claim_required'; END;
 BEGIN
  PERFORM bridge.ag_send_managed_report(tid,mid,'answer',39);
  ASSERT false,'free while leased';
 EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='delivered_head_required'; END;
 did2:=(lease2->>'delivery_id')::bigint; tok2:=(lease2->>'lease_token')::uuid;
 receipt:=bridge.ag_send_bound_managed_report(tid,mid,'answer',39,37,did2,tok2,'other');
 ASSERT receipt->>'created'='true' AND receipt->>'seq'='38' AND receipt->>'delivery_acked'='true';
 again:=bridge.ag_send_bound_managed_report(tid,mid,'answer',39,37,did2,tok2,'other');
 ASSERT again->>'created'='false' AND again->>'seq'='38';
 BEGIN
  PERFORM bridge.ag_send_bound_managed_report(tid,mid,'tampered',39,37,did2,tok2,'other');
  ASSERT false,'tampered replay';
 EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='bound_report_replay_mismatch'; END;
 BEGIN
  PERFORM bridge.ag_send_managed_report(tid,'x38','free',40);
  ASSERT false,'free on chatgpt turn';
 EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='delivered_head_required'; END;
END $t$;
RESET SESSION AUTHORIZATION;

SET LOCAL SESSION AUTHORIZATION bridge_chatgpt;
DO $t$ DECLARE l jsonb; b boolean;
BEGIN
 l:=bridge.cg_claim_managed_report('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',38,
   'pgv3-mg-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-37-report','test-chatgpt',300);
 ASSERT l->>'claimed'='true', l::text;
 b:=bridge.cg_ack_managed_report('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',38,
   (l->>'delivery_id')::bigint,(l->>'lease_token')::uuid,'test-chatgpt');
 ASSERT b IS TRUE;
END $t$;
RESET SESSION AUTHORIZATION;

SET LOCAL SESSION AUTHORIZATION bridge_app;
DO $t$ DECLARE r jsonb;
BEGIN
 r:=bridge.hand_back_turn('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',40);
 ASSERT r->>'changed'='true' AND r->>'next_actor'='agent' AND r->>'version'='41', r::text;
END $t$;
RESET SESSION AUTHORIZATION;

SET LOCAL SESSION AUTHORIZATION bridge_agent;
DO $t$ DECLARE r1 jsonb; r2 jsonb;
BEGIN
 r1:=bridge.ag_send_managed_report('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','x39','free',41);
 ASSERT r1->>'created'='true' AND r1->>'seq'='39', r1::text;
 BEGIN
 r2:=bridge.ag_send_managed_report('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','x39','free',41);
 ASSERT false,'second free reply accepted';
EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='delivered_head_required'; END;
END $t$;
RESET SESSION AUTHORIZATION;

DO $v$
BEGIN
 ASSERT (SELECT count(*) FROM bridge.messages WHERE task_id='task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' AND seq=38)=1;
 ASSERT (SELECT count(*) FROM bridge.messages WHERE task_id='task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' AND seq=39)=1;
 ASSERT (SELECT count(*) FROM bridge.managed_report_binding WHERE task_id='task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa')=1;
END $v$;
SELECT 'DELIVERY_INVARIANTS_OK';
ROLLBACK;
