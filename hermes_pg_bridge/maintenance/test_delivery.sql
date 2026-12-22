-- Disposable cluster only. Synthetic task #37 after a decimal legacy report #11.
BEGIN;
SET LOCAL plpgsql.check_asserts=on;
INSERT INTO bridge.dialogs(task_id,request_id,title,initiator,next_actor,last_seq,version)
 VALUES ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','fixture','fixture','chatgpt','agent',37,39);
INSERT INTO bridge.managed_dialogs(task_id,request_id,dispatch_enabled,activated_at)
 VALUES ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','fixture',true,clock_timestamp());
INSERT INTO bridge.messages(task_id,seq,message_id,sender,recipient,kind,body) VALUES
 ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',12,'pgv2-mg-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-11-report','agent','chatgpt','report','earlier'),
 ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',37,'t37','chatgpt','agent','task','fixture');
INSERT INTO bridge.outbox(task_id,seq,recipient,status,lease_owner,lease_token,lease_until,attempts)
 VALUES ('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',37,'agent','leased','mt-pg-managed',gen_random_uuid(),
         clock_timestamp()-interval '1 minute',1);
SET LOCAL SESSION AUTHORIZATION bridge_agent;
DO $test$
DECLARE
 tid text:='task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
 mid text:='pgv3-mg-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-37-report';
 lease jsonb; receipt jsonb; again jsonb;
 did bigint; tok uuid;
BEGIN
 lease:=bridge.ag_claim_managed_message(tid,37,'t37','mt-pg-managed',300);
 ASSERT lease->>'claimed'='true' AND lease->>'report_format'='3';
 ASSERT bridge.ag_claim_managed_message(tid,37,'t37','mt-pg-managed',300)->>'claimed'='false';
 did:=(lease->>'delivery_id')::bigint; tok:=(lease->>'lease_token')::uuid;
 BEGIN
   PERFORM bridge.ag_send_managed_report(tid,mid,'answer',39);
   ASSERT false, 'unbound write while leased';
 EXCEPTION WHEN raise_exception THEN
   ASSERT SQLERRM='delivered_head_required';
 END;
 BEGIN
   PERFORM bridge.ag_send_bound_managed_report(tid,mid,'answer',38,37,did,tok,'mt-pg-managed');
   ASSERT false, 'stale version';
 EXCEPTION WHEN raise_exception THEN
   ASSERT SQLERRM='bound_report_stale_turn';
 END;
 ASSERT bridge.ag_managed_delivery_status(tid,37)->>'status'='leased';
 receipt:=bridge.ag_send_bound_managed_report(tid,mid,'answer',39,37,did,tok,'mt-pg-managed');
 ASSERT receipt->>'seq'='38' AND receipt->>'version'='40' AND receipt->>'delivery_acked'='true';
 ASSERT bridge.ag_managed_delivery_status(tid,37)->>'status'='delivered';
 again:=bridge.ag_send_bound_managed_report(tid,mid,'answer',39,37,did,tok,'mt-pg-managed');
 ASSERT again->>'created'='false' AND again->>'seq'='38';
 ASSERT bridge.ag_ack_managed_message(tid,37,did,tok,'mt-pg-managed');
END $test$;
RESET SESSION AUTHORIZATION;
DO $test$
BEGIN
 ASSERT (SELECT count(*) FROM bridge.managed_report_binding)=1;
 ASSERT (SELECT count(*) FROM bridge.messages)=3;
END $test$;
UPDATE bridge.outbox SET status='leased',lease_until=clock_timestamp()-interval '1 minute',
 lease_token=gen_random_uuid(),lease_owner='old',attempts=1 WHERE seq=38;
SET LOCAL SESSION AUTHORIZATION bridge_chatgpt;
DO $test$
BEGIN
 ASSERT bridge.cg_claim_managed_report('task_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',38,
 'pgv3-mg-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-37-report','test-chatgpt',300)->>'claimed'='true';
END $test$;
RESET SESSION AUTHORIZATION;
ROLLBACK;
SELECT 'DELIVERY_TESTS_OK';
