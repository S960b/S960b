import assert from 'node:assert/strict';
import {generateKeyPairSync, sign} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';
import {verifyFirstTurnScope} from '../source/installed_stages/hermes-pg-stage37b2c-claim-intent/first_receive.mjs';

const src = readFileSync(new URL('../source/runtime_plugins/plugin_1.mjs',import.meta.url),'utf8');
const tid = 'task_' + 'a'.repeat(32);
const {privateKey, publicKey} = generateKeyPairSync('ed25519');
function signed(seq, returned=false, mid='t'+seq) {
  const body = 'payload '+seq;
  const bytes = Buffer.from('hermes-pg/task-wire/v1\0'+[tid,mid,seq,seq-1,body].join('\n'));
  const sig = sign(null,bytes,privateKey).toString('base64url');
  return {task_id:tid, seq, message_id:mid, returned, from:'chatgpt', to:'mt', kind:'task',
          body:'HPG1 '+seq+' '+(seq-1)+' '+sig+'\n'+body};
}
const blank = () => ({seen:{}, sessions:{}, inflight:{}});
test('both signed ChatGPT tasks, a verified replacement or an MT opener can start at seq 2',()=>{
  const read = prior => verifyFirstTurnScope(publicKey,tid,signed(2),blank(),prior);
  assert.equal(read(signed(1,true)).body,'payload 2');
  assert.equal(read({task_id:tid,seq:1,from:'mt',to:'chatgpt',returned:false}).seq,2);
  assert.equal(read(signed(1)).seq,2);
  assert.throws(()=>read({...signed(1),returned:null}));
  assert.throws(()=>read({...signed(1),task_id:'task_'+'b'.repeat(32)}));
  assert.throws(()=>read({...signed(1),body:signed(1).body+'x'}));
  assert.throws(()=>read({...signed(1),kind:'report'}));
  assert.throws(()=>read({...signed(1),seq:2}));
  assert.throws(()=>read(signed(1,false,'t2')),/ambiguous_prior/);
  assert.throws(()=>verifyFirstTurnScope(publicKey,tid,{...signed(2),body:'bad'},blank(),signed(1)));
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

test('two signed tasks on first tick dispatch only seq 2 once, with valid admission', async () => {
  for (const mode of ['two','withdrawn','bad prior','bad latest','denied','duplicate']) {
    const prompts = [], claims = [], state = blank(), current = signed(2);
    const prior = signed(1, mode === 'withdrawn', mode === 'duplicate' ? 't2' : 't1');
    if (mode === 'bad prior') prior.body += '!';
    if (mode === 'bad latest') current.body += '!';
    const sandbox = {
      setTimeout, clearTimeout, verifyFirstTurnScope,
      stage37b2cIntentPresent:()=>false, stage37b2cWriteIntent:()=>{}, saveState:()=>{},
      acquireLock:()=>true, releaseLock:()=>{}, loadState:()=>state, checkScope:()=>{},
      loadPublic:()=>publicKey, firstTurnAllowedLive:()=>true,
      listAll:async()=>[{task_id:tid,lifecycle:'active'}],
      MAX_DISPATCH_PER_TICK:10, PROMPT_TIMEOUT_MS:500
    };
    vm.createContext(sandbox);
    const part = (start,end) => {
      const a = src.indexOf(start), b = src.indexOf(end,a);
      assert.ok(a >= 0 && b > a);
      return src.slice(a,b);
    };
    vm.runInContext(part('function managedReportId','function firstTurnAllowedLive') +
      part('async function dispatch','export function diagnosticContext')
        .replace('export async function runTick','async function runTick'), sandbox);
    const reply = {seq:3, from:'mt', to:'chatgpt', kind:'report', returned:false,
                   message_id:sandbox.managedReportId(tid,2)};
    const ctx = {
      paths:{dir:'mock'}, taskIds:[], bridgeDirectory:'/fixture', log:()=>{},
      client:{session:{create:async()=>({id:'s'}),
        prompt:async req=>prompts.push(req.body.parts[0].text)}},
      cliCall:async q=>{
        if (q.op==='view') return {task_id:tid,waiting_for:'mt',seq:prompts.length?3:2,
          history:prompts.length?[reply,current]:[current,prior]};
        if (q.op==='read') return current;
        if (q.op==='authorize') return {authorized:mode!=='denied'};
        if (q.op==='claim') {
          claims.push(q.seq);
          return {claimed:true,report_format:3,delivery_id:4,lease_token:'a'.repeat(36)};
        }
        if (q.op==='ack') return {acked:true};
        throw Error(q.op);
      }
    };
    const accepted = mode === 'two' || mode === 'withdrawn';
    const result = await sandbox.runTick(ctx);
    const again = await sandbox.runTick(ctx);
    assert.equal(result.dispatched, accepted ? 1 : 0, mode);
    assert.equal(again.dispatched, 0, mode);
    assert.deepEqual(claims, accepted ? [2] : [], mode);
    assert.equal(prompts.length, accepted ? 1 : 0, mode);
    if (accepted) {
      assert.ok(prompts[0].includes('payload 2'));
      assert.ok(!prompts[0].includes('payload 1'));
      assert.equal(state.seen[tid], 2);
    }
  }
});

test('legacy seq 37 needs exact pair and delivered receipt, never another prompt',async()=>{
  for (const mode of ['delivered','pending','leased','cancelled','wrong delivery',
                       'bad pair','modern','unavailable','invalid']) {
    const f=fixture();
    const item={seq:37,message_id:'t37',phase:'prompt_attempted'};
    if(mode==='modern') item.report_id=f.mid;
    if(mode==='wrong delivery') item.delivery_id=42;
    if(mode==='invalid') item.delivery_id=-1;
    f.state.inflight[tid]=item;
    if(mode!=='modern') f.page.history[0].message_id='legacy-11b-report';
    if(mode==='bad pair') f.page.history[1].message_id='other';
    const calls=[];
    f.ctx.cliCall=async q=>{
      calls.push(q.op);
      if(q.op==='view') return f.page;
      if(q.op==='delivery' && mode!=='unavailable' && q.task_id===tid && q.seq===37)
        return {delivery_id:4,status:['pending','leased','cancelled'].includes(mode)?mode:'delivered'};
      throw Error('unavailable');
    };
    assert.equal(await f.reconcile(),mode==='delivered',mode);
    assert.equal(!!f.state.inflight[tid],mode!=='delivered',mode);
    assert.equal(f.state.seen[tid],mode==='delivered'?37:undefined);
    assert.deepEqual(calls,['modern','bad pair','invalid'].includes(mode)?['view']:['view','delivery']);
  }
});

test('only an exact terminal cancellation before SDK clears a reservation without ACK',async()=>{
  for (const mode of ['cancelled','wrong-id','leased','pending','missing','unknown',
                       'prompt_attempted','create_attempted','bad-intent','save-error','no-intent']) {
    const f=fixture(), ops=[];
    const row={seq:37,message_id:'t37',phase:mode.endsWith('_attempted')?mode:'reserved',delivery_id:4};
    f.state.inflight[tid]=row;
    f.state.seen[tid]=35;
    f.ctx.cliCall=async q=>{
      ops.push(q.op);
      if(q.op!=='delivery'||mode==='unknown') throw Error('unavailable');
      if(mode==='missing') return null;
      return {delivery_id:mode==='wrong-id'?5:4,status:['leased','pending'].includes(mode)?mode:'cancelled'};
    };
    f.sandbox.stage37b2cIntentPresent=()=>mode!=='no-intent';
    f.sandbox.stage37b2cClearAfterAck=(t,n,id)=>{
      assert.deepEqual([t,n,id],[tid,37,'t37']);
      if(mode==='bad-intent') throw Error('intent_mismatch');
    };
    if(mode==='save-error') f.sandbox.saveState=()=>{if(!f.state.inflight[tid]) throw Error('write_failed')};
    const clear=['cancelled','no-intent'].includes(mode);
    if(mode==='bad-intent'||mode==='save-error') await assert.rejects(f.reconcile(),/intent_mismatch|write_failed/);
    else assert.equal(await f.reconcile(),clear,mode);
    assert.equal(f.state.seen[tid],35);
    assert.equal(f.state.inflight[tid],clear?undefined:row);
    assert.ok(ops.every(op=>['view','delivery'].includes(op)));
    if(clear) assert.deepEqual(ops,['delivery']);
  }
});
