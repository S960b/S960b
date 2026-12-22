-- Apply before deploying the pgv3 receiver. No data migration.
BEGIN;
SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='15s';
SET LOCAL search_path=pg_catalog;
DO $guard$
BEGIN
 IF (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.ag_send_bound_managed_report(text,text,text,bigint,bigint,bigint,uuid,text)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM 'e9dd69ba35abc4731fb42540ca9ab23237c2795b5ff93921431f8c71d3a0edae' AND
    (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.ag_send_bound_managed_report(text,text,text,bigint,bigint,bigint,uuid,text)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM 'f9c7e079b4a48bf9a3f74edffc9a0a25fb5ec2c7c54eb4ec1f7b0daed55e0121' THEN
   RAISE EXCEPTION 'source drift in ag_send_bound_managed_report';
 END IF;
 IF (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.ag_send_managed_report(text,text,text,bigint)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM '33d72dc20310c6848f534f922ce453d0a6f65d1e4f63930a9bf9b98d1f529250' AND
    (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.ag_send_managed_report(text,text,text,bigint)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM '55035059279d2fc55d3be0470e31bff0eeeff78a2a1708716acd396c731744d7' THEN
   RAISE EXCEPTION 'source drift in ag_send_managed_report';
 END IF;
 IF (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.claim_message(text,bigint,text,text,integer)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM '1e79b3b398ecedb32aefa71d2237406da1e591c177c249ed9d4c16389fde784a' AND
    (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.claim_message(text,bigint,text,text,integer)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM '13ff80442fb2e726a7bdd245add74f1949f812a3231061c88c0f0e275b9f85a4' THEN
   RAISE EXCEPTION 'source drift in claim_message';
 END IF;
 IF (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.cg_claim_managed_report(text,bigint,text,text,integer)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM 'c4e6702198823a40b4a7b872d314fbe78ae26fb150345ba8fa0ec7be2cdcaed2' AND
    (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex') FROM pg_proc
     WHERE oid='bridge.cg_claim_managed_report(text,bigint,text,text,integer)'::regprocedure
       AND proowner='bridge_owner'::regrole AND prosecdef)
     IS DISTINCT FROM '22fe67bc30a758e23a4b1a8a95bd0a9293af2c462e08d911a64d867068e1e8a6' THEN
   RAISE EXCEPTION 'source drift in cg_claim_managed_report';
 END IF;
END $guard$;

CREATE OR REPLACE FUNCTION bridge.ag_send_bound_managed_report(p_task_id text, p_message_id text, p_body text, p_expected_version bigint, p_task_seq bigint, p_delivery_id bigint, p_lease_token uuid, p_consumer text) RETURNS jsonb
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog', 'bridge', 'pg_temp'
    AS $_$
DECLARE d bridge.dialogs%ROWTYPE;
 t bridge.messages%ROWTYPE;
 m bridge.messages%ROWTYPE;
 o bridge.outbox%ROWTYPE;
 b bridge.managed_report_binding%ROWTYPE;
 n bigint; suffix text:=''; want_id text; digest bytea; result jsonb;
BEGIN
 IF session_user::text<>'bridge_agent' THEN
   RAISE EXCEPTION 'actor_denied' USING ERRCODE='42501'; END IF;
 IF p_task_id IS NULL OR p_task_id !~ '^task_[0-9a-f]{32}$'
 OR p_task_seq IS NULL OR p_task_seq NOT BETWEEN 1 AND 9007199254740990
 OR p_delivery_id IS NULL OR p_delivery_id<1 OR p_lease_token IS NULL
 OR p_expected_version IS NULL OR p_expected_version<0
 OR p_consumer IS NULL OR length(p_consumer) NOT BETWEEN 1 AND 128
 OR p_body IS NULL OR octet_length(p_body)>65536 THEN
   RAISE EXCEPTION 'invalid_bound_report' USING ERRCODE='P0001'; END IF;
 n:=p_task_seq;
 WHILE n>0 LOOP
   suffix:=substr('0123456789abcdefghijklmnopqrstuvwxyz',(n%36)::integer+1,1)||suffix;
   n:=n/36;
 END LOOP;
 want_id:='pgv2-mg-'||substr(p_task_id,6)||'-'||suffix||'-report';
 -- Keep v1 for in-flight work. The v3 prefix is disjoint
 -- from both untagged decimal and base36 encodings.
 IF p_message_id IS DISTINCT FROM want_id AND
    p_message_id IS DISTINCT FROM ('pgv3-mg-'||substr(p_task_id,6)||'-'||p_task_seq::text||'-report') THEN
   RAISE EXCEPTION 'bound_report_id_mismatch' USING ERRCODE='P0001'; END IF;
 digest:=sha256(convert_to(p_lease_token::text,'UTF8'));
 SELECT * INTO d FROM bridge.dialogs WHERE task_id=p_task_id FOR UPDATE;
 IF NOT FOUND OR NOT EXISTS(SELECT 1 FROM bridge.managed_dialogs WHERE task_id=p_task_id) THEN
   RAISE EXCEPTION 'unregistered_dialog' USING ERRCODE='42501'; END IF;
 SELECT * INTO t FROM bridge.messages WHERE task_id=p_task_id AND seq=p_task_seq;
 IF NOT FOUND OR t.sender<>'chatgpt' OR t.recipient<>'agent' OR t.kind<>'task' OR t.returned IS DISTINCT FROM false THEN
   RAISE EXCEPTION 'bound_task_mismatch' USING ERRCODE='P0001'; END IF;
 SELECT * INTO o FROM bridge.outbox WHERE task_id=p_task_id AND seq=p_task_seq
   AND recipient='agent' AND delivery_id=p_delivery_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'bound_delivery_mismatch' USING ERRCODE='P0001'; END IF;
 SELECT * INTO m FROM bridge.messages WHERE task_id=p_task_id AND message_id=p_message_id;
 IF FOUND THEN
   SELECT * INTO b FROM bridge.managed_report_binding WHERE task_id=p_task_id AND task_seq=p_task_seq;
   IF NOT FOUND OR b.report_seq<>m.seq OR b.delivery_id<>o.delivery_id OR b.attempt<>o.attempts
      OR b.lease_digest IS DISTINCT FROM digest OR b.consumer IS DISTINCT FROM p_consumer
      OR b.expected_version<>p_expected_version OR m.sender<>'agent' OR m.recipient<>'chatgpt'
      OR m.kind<>'report' OR m.returned IS DISTINCT FROM false OR m.body IS DISTINCT FROM p_body
      OR o.status NOT IN ('leased','delivered') THEN
     RAISE EXCEPTION 'bound_report_replay_mismatch' USING ERRCODE='P0001'; END IF;
   RETURN bridge.ag_send_message(p_task_id,p_message_id,'report',p_body,p_expected_version);
 END IF;
 IF d.state<>'active' OR d.next_actor<>'agent' OR d.last_seq<>p_task_seq
 OR d.version<>p_expected_version THEN
   RAISE EXCEPTION 'bound_report_stale_turn' USING ERRCODE='P0001'; END IF;
 IF o.status<>'leased' OR o.attempts<1 OR o.lease_token IS DISTINCT FROM p_lease_token
 OR o.lease_owner IS DISTINCT FROM p_consumer OR o.lease_until IS NULL
 OR o.lease_until<=clock_timestamp() THEN
   RAISE EXCEPTION 'bound_report_claim_required' USING ERRCODE='P0001'; END IF;
 result:=bridge.ag_send_message(p_task_id,p_message_id,'report',p_body,p_expected_version);
 IF result->>'created' IS DISTINCT FROM 'true' OR (result->>'seq')::bigint IS DISTINCT FROM p_task_seq+1 THEN
   RAISE EXCEPTION 'bound_report_insert_mismatch' USING ERRCODE='P0001'; END IF;
 INSERT INTO bridge.managed_report_binding(task_id,task_seq,report_seq,delivery_id,attempt,lease_digest,consumer,expected_version)
 VALUES(p_task_id,p_task_seq,p_task_seq+1,p_delivery_id,o.attempts,digest,p_consumer,p_expected_version);
 IF bridge.ag_ack_managed_message(p_task_id,p_task_seq,p_delivery_id,p_lease_token,p_consumer) IS NOT TRUE THEN
   RAISE EXCEPTION 'bound_ack_failed' USING ERRCODE='P0001'; END IF;
 RETURN result || jsonb_build_object('delivery_acked',true);
END $_$;

CREATE OR REPLACE FUNCTION bridge.ag_send_managed_report(p_task_id text, p_message_id text, p_body text, p_expected_version bigint DEFAULT NULL::bigint) RETURNS jsonb
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog', 'bridge', 'pg_temp'
    AS $$
BEGIN
 IF session_user::text<>'bridge_agent' THEN RAISE EXCEPTION 'actor_denied' USING ERRCODE='42501'; END IF;
 IF NOT EXISTS(SELECT 1 FROM bridge.managed_dialogs r WHERE r.task_id=p_task_id) THEN
  RAISE EXCEPTION 'unregistered_dialog' USING ERRCODE='42501'; END IF;
 -- A free reply is only valid for a delivered task (legacy early ACK)
 -- or after an owner has handed back a delivered report.
 PERFORM 1 FROM bridge.dialogs d JOIN bridge.messages m
   ON (m.task_id=d.task_id AND m.seq=d.last_seq)
   JOIN bridge.outbox o ON (o.task_id=m.task_id AND o.seq=m.seq)
 WHERE d.task_id=p_task_id AND d.state='active' AND d.next_actor='agent'
   AND d.version=p_expected_version AND NOT m.returned AND o.status='delivered'
   AND ((m.sender='agent' AND m.kind='report')
        OR (m.sender='chatgpt' AND m.kind='task'))
 FOR UPDATE OF d,o;
 IF NOT FOUND THEN RAISE EXCEPTION 'delivered_head_required' USING ERRCODE='P0001'; END IF;
 RETURN bridge.ag_send_message(p_task_id,p_message_id,'report',p_body,p_expected_version);
END $$;

CREATE OR REPLACE FUNCTION bridge.claim_message(p_task_id text, p_seq bigint, p_message_id text, p_consumer text, p_lease_seconds integer DEFAULT 3600) RETURNS jsonb
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog', 'bridge', 'pg_temp'
    AS $$
DECLARE o bridge.outbox%ROWTYPE;
BEGIN
 IF p_task_id IS NULL OR p_message_id IS NULL OR p_consumer IS NULL
    OR p_seq IS NULL OR p_lease_seconds IS NULL
    OR length(p_consumer) NOT BETWEEN 1 AND 128 OR p_seq < 1
    OR p_lease_seconds NOT BETWEEN 30 AND 7200 THEN
   RAISE EXCEPTION 'invalid_request' USING ERRCODE='P0001'; END IF;
 SELECT x.* INTO o FROM bridge.outbox x JOIN bridge.messages m
   ON (m.task_id=x.task_id AND m.seq=x.seq) JOIN bridge.dialogs d ON d.task_id=x.task_id
 WHERE x.task_id=p_task_id AND x.seq=p_seq AND x.recipient='agent'
   AND m.message_id=p_message_id AND m.returned=false AND d.state='active'
   AND d.last_seq=p_seq AND d.next_actor='agent'
   AND (x.status='pending' OR (x.status='leased' AND x.lease_until < clock_timestamp()))
   AND x.available_at <= clock_timestamp()
 FOR UPDATE OF x;
 IF NOT FOUND THEN RETURN jsonb_build_object('claimed',false); END IF;
 UPDATE bridge.outbox SET status='leased', attempts=attempts+1,
   lease_token=pg_catalog.gen_random_uuid(), lease_owner=p_consumer,
   lease_until=clock_timestamp() + make_interval(secs=>p_lease_seconds)
 WHERE delivery_id=o.delivery_id RETURNING * INTO o;
 RETURN jsonb_build_object('claimed',true,'report_format',3,'delivery_id',o.delivery_id,
  'lease_token',o.lease_token,'lease_owner',o.lease_owner);
END
$$;

CREATE OR REPLACE FUNCTION bridge.cg_claim_managed_report(p_task_id text, p_seq bigint, p_message_id text, p_consumer text, p_lease_seconds integer DEFAULT 3600) RETURNS jsonb
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog', 'bridge', 'pg_temp'
    AS $$
DECLARE o bridge.outbox%ROWTYPE;
BEGIN
 IF session_user::text<>'bridge_chatgpt' THEN RAISE EXCEPTION 'actor_denied' USING ERRCODE='42501'; END IF;
 IF p_seq IS NULL OR p_seq<1 OR p_consumer IS NULL OR length(p_consumer) NOT BETWEEN 1 AND 128
 OR p_lease_seconds IS NULL OR p_lease_seconds NOT BETWEEN 30 AND 7200 THEN
  RAISE EXCEPTION 'invalid_claim' USING ERRCODE='P0001'; END IF;
 SELECT x.* INTO o FROM bridge.outbox x
 JOIN bridge.messages m ON m.task_id=x.task_id AND m.seq=x.seq
 JOIN bridge.managed_dialogs r ON r.task_id=m.task_id
 JOIN bridge.dialogs d ON d.task_id=r.task_id
 WHERE x.task_id=p_task_id AND x.seq=p_seq AND m.message_id=p_message_id
 AND x.recipient='chatgpt' AND m.sender='agent' AND m.kind='report' AND NOT m.returned
 AND d.state='active' AND (x.status='pending' OR
      (x.status='leased' AND x.lease_until<=clock_timestamp()))
 AND x.available_at<=clock_timestamp()
 FOR UPDATE OF x;
 IF NOT FOUND THEN RETURN jsonb_build_object('claimed',false); END IF;
 UPDATE bridge.outbox SET status='leased',attempts=attempts+1,
 lease_token=pg_catalog.gen_random_uuid(),lease_owner=p_consumer,
 lease_until=clock_timestamp()+make_interval(secs=>p_lease_seconds)
 WHERE delivery_id=o.delivery_id RETURNING * INTO o;
 RETURN jsonb_build_object('claimed',true,'delivery_id',o.delivery_id,
 'lease_token',o.lease_token,'lease_owner',o.lease_owner);
END $$;
COMMIT;
