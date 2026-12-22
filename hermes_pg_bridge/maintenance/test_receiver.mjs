import assert from 'node:assert/strict';
import {generateKeyPairSync, sign} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';
import {verifyFirstTurnScope} from '../source/installed_stages/hermes-pg-stage37b2c-claim-intent/first_receive.mjs';

const src = readFileSync(new URL('../source/runtime_plugins/plugin_1.mjs',import.meta.url),'utf8');
const tid = 'task_' + 'a'.repeat(32);
const {privateKey, publicKey} = generateKeyPairSync('ed25519');
function signed(seq, returned=false) {
  const mid = 't'+seq, body = 'payload '+seq;
  const bytes = Buffer.from('hermes-pg/task-wire/v1\0'+[tid,mid,seq,seq-1,body].join('\n'));
  const sig = sign(null,bytes,privateKey).toString('base64url');
  return {task_id:tid, seq, message_id:mid, returned, from:'chatgpt', to:'mt', kind:'task',
          body:'HPG1 '+seq+' '+(seq-1)+' '+sig+'\n'+body};
}
const blank = () => ({seen:{}, sessions:{}, inflight:{}});
test('only a verified replacement or an MT opener may start at seq 2',()=>{
  const read = prior => verifyFirstTurnScope(publicKey,tid,signed(2),blank(),prior);
  assert.equal(read(signed(1,true)).body,'payload 2');
  assert.equal(read({task_id:tid,seq:1,from:'mt',to:'chatgpt',returned:false}).seq,2);
  assert.throws(()=>read(signed(1)));
  assert.throws(()=>read({...signed(1,true),body:'incomplete'}));
  assert.throws(()=>read(null));
});

function fixture() {
  const srcPart = (start,end) => {
    const a=src.indexOf(start), b=src.indexOf(end,a);
    assert.ok(a>=0 && b>a);
    return src.slice(a,b);
  };
  const ops=[], state=blank(), journal=[];
  const sandbox = {stage37b2cWriteIntent:()=>journal.push('intent'),
    stage37b2cClearAfterAck:()=>journal.push('cleared'),stage37b2cIntentPresent:()=>true,
    saveState:()=>{}, setTimeout, clearTimeout, PROMPT_TIMEOUT_MS:1000, INFLIGHT_RECONCILE_MS:0};
  vm.createContext(sandbox);
  vm.runInContext(srcPart('function managedReportId','function latestPending')+
    srcPart('async function dispatch','export async function runTick'),sandbox);
  const mid=sandbox.managedReportId(tid,37);
  const reply={seq:38,from:'mt',to:'chatgpt',kind:'report',returned:false,message_id:mid};
  const page={task_id:tid,seq:38,history:[reply,signed(37)]};
  const ctx={log:()=>{},bridgeDirectory:'/fixture',client:{session:{
    create:async()=>({id:'stub'}),prompt:async req=>{
      ops.push('prompt');
      assert.ok(req.body.parts[0].text.includes(mid));
    }}},cliCall:async req=>{
      ops.push(req.op);
      if(req.op==='claim') return {claimed:true,report_format:3,delivery_id:4,lease_token:'a'.repeat(36)};
      if(req.op==='authorize') return {authorized:true};
      if(req.op==='view') return page;
      if(req.op==='ack') return {acked:ctx.ack};
      throw Error('unexpected CLI');
    }};
  const run=()=>sandbox.dispatch(ctx,{task_id:tid},signed(37),state);
  const reconcile=()=>sandbox.reconcileAnsweredInflight(ctx,state,{task_id:tid});
  return {ctx,ops,state,journal,run,reconcile,page,sandbox,mid};
}
test('one prompt, one proof read, one ACK', async()=>{
  const f=fixture();f.ctx.ack=true;
  assert.equal(f.mid,'pgv3-mg-'+tid.slice(5)+'-37-report');
  assert.equal(f.sandbox.managedReportId(tid,Number.MAX_SAFE_INTEGER-1).length,64);
  assert.equal(await f.run(),true);
  assert.deepEqual(f.ops,['claim','authorize','authorize','prompt','view','ack']);
  assert.deepEqual(f.journal,['intent','cleared']);
  assert.equal(f.state.seen[tid],37);
});
test('lost ACK keeps intent until confirmed without re-prompting',async()=>{
  const f=fixture(); await assert.rejects(f.run(),/pg_ack_unconfirmed/);
  assert.equal(await f.reconcile(),false);
  assert.ok(f.state.inflight[tid]);
  assert.deepEqual(f.journal,['intent']);
  f.ctx.ack=true;
  assert.equal(await f.reconcile(),true);
  assert.equal(f.ops.filter(x=>x==='prompt').length,1);
  assert.equal(f.state.seen[tid],37);
});
test('different id and shifting page do not confirm a new reservation',async()=>{
  const f=fixture();
  f.page.history[0].message_id='legacy';
  await assert.rejects(f.run(),/managed_report_not_confirmed/);
  assert.ok(!f.ops.includes('ack'));
  f.page.history[0].message_id=f.mid;
  f.ctx.cliCall=async ({offset})=>({...f.page,seq:offset ? 41:40});
  assert.equal(await f.reconcile(),false);
  assert.ok(f.state.inflight[tid]);
  f.ctx.cliCall=async ()=>({...f.page,seq:40});
  assert.equal(await f.sandbox.readBoundReport59(f.ctx,tid,f.state.inflight[tid]),true);
});
test('ambiguous SDK timeout cannot clear the reservation',async()=>{
  const f=fixture();
  f.ctx.client.session.prompt=async()=>{throw Error('timeout')};
  await assert.rejects(f.run(),/timeout/);
  assert.equal(f.state.inflight[tid].phase,'prompt_attempted');
  assert.deepEqual(f.journal,['intent']);
  assert.ok(!f.ops.includes('ack'));
});
test('pre-migration server keeps the old identifier for this lease',async()=>{
  const f=fixture(), call=f.ctx.cliCall;
  f.ctx.cliCall=async req=>{
    const value=await call(req);
    if(req.op==='claim') delete value.report_format;
    return value;
  };
  const expected='pgv2-mg-'+tid.slice(5)+'-11-report';
  f.page.history[0].message_id=expected;
  f.ctx.client.session.prompt=async req=>assert.ok(req.body.parts[0].text.includes(expected));
  f.ctx.ack=true;
  assert.equal(await f.run(),true);
});
