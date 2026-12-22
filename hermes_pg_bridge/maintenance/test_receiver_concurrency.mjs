// Scenario 5: receiver reconcile guard at 30s + uncertain SDK outcome.
// Uses production dispatch/reconcile logic (extracted via vm sandbox).
import assert from 'node:assert/strict';
import {generateKeyPairSync, sign} from 'node:crypto';
import {readFileSync, mkdirSync, existsSync, readFileSync as rf} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {dirname} from 'node:path';
import {test} from 'node:test';
import vm from 'node:vm';
import os from 'node:os';
import fs from 'node:fs';

const SRC=join(dirname(fileURLToPath(import.meta.url)),'..','source','runtime_plugins','plugin_1.mjs');
const TMP=fs.mkdtempSync(join(os.tmpdir(),'inv91-receiver-'));
const src=readFileSync(SRC,'utf8');

const tid='task_'+'a'.repeat(32);
const {privateKey,publicKey}=generateKeyPairSync('ed25519');
function signed(seq,returned=false) {
  const mid='t'+seq, body='payload '+seq;
  const bytes=Buffer.from('hermes-pg/task-wire/v1\0'+[tid,mid,seq,seq-1,body].join('\n'));
  const sig=sign(null,bytes,privateKey).toString('base64url');
  return {task_id:tid,seq,message_id:mid,returned,from:'chatgpt',to:'mt',kind:'task',
          body:'HPG1 '+seq+' '+(seq-1)+' '+sig+'\n'+body};
}

function extractFunctions(sandbox) {
  const names=['managedReportId','latestPending','confirmedMtResponseAfter','readBoundReport59',
               'commitConfirmedDelivery','reconcileAnsweredInflight','dispatch'];
  for (const name of names) {
    const re=new RegExp('\n(async )?function '+name+'\\b','m');
    const m=src.match(re);
    assert.ok(m,'found function '+name);
    const start=m.index+1;
    const after=src.slice(start);
    const nextMatch=after.search(/\n(?:async )?function |\nexport |\nconst |\nfunction /);
    const end=nextMatch<0?src.length:start+nextMatch;
    const body=src.slice(start,end);
    vm.runInContext(body,sandbox);
  }
}

function makeStateDir() {
  const dir=join(TMP,'s'+Math.random().toString(36).slice(2));
  mkdirSync(dir,{recursive:true,mode:0o700});
  return dir;
}

function makeSandbox({ack=true, INFLIGHT_RECONCILE_MS=30_000, fakeNow=()=>Date.now()}={}) {
  const dir=makeStateDir();
  const stateFile=join(dir,'state.json');
  const intentDir=join(dir,'intents37b2c'); mkdirSync(intentDir,{recursive:true,mode:0o700});
  const journal=[];
  const sandbox={
    setTimeout, clearTimeout,
    PROMPT_TIMEOUT_MS:100, INFLIGHT_RECONCILE_MS,
    paths:()=>({dir,state:stateFile,lock:join(dir,'inbox.lock'),reaper:join(dir,'r'),log:join(dir,'inbox.log')}),
    stateDir:dir, intentDir, stateFile, journal,
    stage37b2cWriteIntent:(taskId,seq,mid)=>{journal.push('intent'); return true;},
    stage37b2cIntentPresent:(taskId)=>journal.includes('intent'),
    stage37b2cClearAfterAck:(taskId,seq,mid)=>{const i=journal.lastIndexOf('intent'); if(i>=0)journal.splice(i,1); return true;},
    stage37b2cClearAfterDefiniteNoClaim:(taskId,seq,mid,receipt)=>{const i=journal.lastIndexOf('intent'); if(i>=0)journal.splice(i,1); return true;},
    stage37b2cWriteIntent:(taskId,seq,mid)=>{journal.push('intent'); return true;},
    // fake clock for INFLIGHT_RECONCILE_MS guard
    now:fakeNow,
    // persistence
    loadState:()=>{
      try { return JSON.parse(fs.readFileSync(stateFile,'utf8')); } catch(e) { return {sessions:{},seen:{},inflight:{}}; }
    },
    saveState:(paths,val)=>{
      try { fs.writeFileSync(stateFile,JSON.stringify(val)); } catch(e) {}
    },
    emptyState:()=>({sessions:{},seen:{},inflight:{}}),
    own:o=>o&&typeof o==='object'&&!Array.isArray(o),
    logger:()=>()=>{},
    pathsFor:(d)=>({dir:d,state:join(d,'state.json'),lock:join(d,'inbox.lock'),reaper:join(d,'r'),log:join(d,'inbox.log')}),
    buildPrompt:(dialog,message,reportId)=>`prompt:${message.message_id}`,
    verifiedMessage:()=>null,
    verifyFirstTurnScope:()=>null,
    isOwnerRevoked57:()=>false,
    join:(a,b)=>a+'/'+b,
    loadPublic:()=>null,
    checkScope:()=>{},
    listAll:async()=>[],
    firstTurnAllowedLive:()=>true,
    boundedManagedCreate:async (fn)=>await fn(),
  };
  vm.createContext(sandbox);
  // dispatch uses state.seen etc; make a global state object
  sandbox._state={sessions:{},seen:{},inflight:{}};
  // install reconcile's fake clock: expose Date.now() as a fake on the vm sandbox
  let _fake = fakeNow();
  sandbox.Date = class FakeDate extends Date {
    constructor(...a) { return new Date(...a); }
    static now() { return _fake; }
  };
  sandbox.__fakeNow = (v) => { if (v !== undefined) _fake = v; return _fake; };
  sandbox.__advance = (ms) => { _fake += ms; return _fake; };
  extractFunctions(sandbox);
  return {sandbox,dir,stateFile,intentDir,journal};
}

test('reconcile guard: first call always runs; second call within 30s skips', async ()=>{
  const f=makeSandbox({INFLIGHT_RECONCILE_MS:30_000, fakeNow:()=>1_000_000});
  const ctx={paths:f.sandbox.paths(), bridgeDirectory:TMP, sessionDirectory:()=>TMP, log:()=>{},
    client:{session:{create:async()=>({id:'sess-1'}), prompt:async()=>({ok:true})}},
    cliCall:async ({op})=>{
      if(op==='claim') return {claimed:true,delivery_id:1,lease_token:'a'.repeat(36),report_format:3};
      if(op==='authorize') return {authorized:true};
      if(op==='ack') return {acked:true};
      if(op==='view') return {task_id:tid,seq:2,history:[{task_id:tid,seq:2,message_id:'pgv3-mg-'+tid.slice(5)+'-1-report',from:'mt',to:'chatgpt',kind:'report',returned:false,body:'reply'},{task_id:tid,seq:1,message_id:'t1',from:'chatgpt',to:'mt',kind:'task',returned:false,body:'task'}],waiting_for:'mt'};
      throw Error('unexpected op '+op);
    }};
  // set inflight manually (reservation created but SDK never invoked)
  f.sandbox._state.inflight[tid]={seq:1,message_id:'t1',report_id:'pgv3-mg-'+tid.slice(5)+'-1-report',phase:'prompt_attempted',delivery_id:1,lease_token:'a'.repeat(36)};
  f.sandbox._state.seen[tid]=0;
  f.sandbox._state.sessions[tid]='sess-1';
  // First call: reconcile must run
  const r1=await f.sandbox.reconcileAnsweredInflight(ctx,f.sandbox._state,{task_id:tid});
  assert.equal(r1,true,'first reconcile must succeed (proof + ack)');
  assert.equal(f.sandbox._state.inflight[tid],undefined,'reservation must be cleared after confirmed ack');
  // re-create inflight; also set reconcile_checked_ms to the fake now (1_000_000) as the first reconcile would
  f.sandbox._state.inflight[tid]={seq:1,message_id:'t1',report_id:'pgv3-mg-'+tid.slice(5)+'-1-report',phase:'prompt_attempted',delivery_id:1,lease_token:'a'.repeat(36),reconcile_checked_ms:1_000_000};
  // second call within 30s (fake now advanced by 29s, reconcile_checked_ms stays at 1_000_000)
  f.sandbox.__advance(29_000);
  const r2=await f.sandbox.reconcileAnsweredInflight(ctx,f.sandbox._state,{task_id:tid});
  assert.equal(r2,false,'second reconcile within 30s must skip');
  assert.ok(f.sandbox._state.inflight[tid],'inflight retained');
  // After 30s (fake now 1_031_000 > reconcile_checked_ms + 30_000 = 1_030_000), reconcile runs again
  f.sandbox.__advance(2_000);
  // re-create inflight since r2 skipped (no state mutation by us — the r2 call captured but didn't clear)
  // Note: r2 inflight is retained with the same reconcile_checked_ms; now check that the 30s guard passes
  const r3=await f.sandbox.reconcileAnsweredInflight(ctx,f.sandbox._state,{task_id:tid});
  assert.equal(r3,true,'reconcile after 30s must run');
});

test('uncertain SDK outcome (prompt timeout) keeps reservation', async ()=>{
  const f=makeSandbox({INFLIGHT_RECONCILE_MS:30_000});
  const ctx={paths:f.sandbox.paths(), bridgeDirectory:TMP, sessionDirectory:()=>TMP, log:()=>{},
    client:{session:{create:async()=>({id:'sess-1'}), prompt:async()=>{ throw new Error('sdk_prompt_timeout'); }}},
    cliCall:async ({op})=>{
      if(op==='claim') return {claimed:true,delivery_id:1,lease_token:'a'.repeat(36),report_format:3};
      if(op==='authorize') return {authorized:true};
      if(op==='ack') return {acked:true};
      if(op==='view') return {task_id:tid,seq:2,history:[{task_id:tid,seq:2,message_id:'pgv3-mg-'+tid.slice(5)+'-1-report',from:'mt',to:'chatgpt',kind:'report',returned:false,body:'reply'},{task_id:tid,seq:1,message_id:'t1',from:'chatgpt',to:'mt',kind:'task',returned:false,body:'task'}],waiting_for:'mt'};
      throw Error('unexpected op '+op);
    }};
  f.sandbox._state.inflight[tid]={seq:1,message_id:'t1',report_id:'pgv3-mg-'+tid.slice(5)+'-1-report',phase:'prompt_attempted',delivery_id:1,lease_token:'a'.repeat(36)};
  f.sandbox._state.seen[tid]=0;
  f.sandbox._state.sessions[tid]='sess-1';
  try {
    await f.sandbox.dispatch(ctx,{task_id:tid},signed(1),f.sandbox._state);
  } catch(e) { /* expected */ }
  assert.ok(f.sandbox._state.inflight[tid],'reservation kept on prompt failure');
  assert.equal(f.sandbox._state.inflight[tid].phase,'prompt_attempted');
});

test('uncertain SDK outcome (create throws) keeps reservation', async ()=>{
  const f=makeSandbox({INFLIGHT_RECONCILE_MS:30_000});
  const ctx={paths:f.sandbox.paths(), bridgeDirectory:TMP, sessionDirectory:()=>TMP, log:()=>{},
    client:{session:{create:async()=>{ throw new Error('sdk_session_create_unconfirmed'); }, prompt:async()=>({ok:true})}},
    cliCall:async ({op})=>{
      if(op==='claim') return {claimed:true,delivery_id:1,lease_token:'a'.repeat(36),report_format:3};
      if(op==='authorize') return {authorized:true};
      if(op==='ack') return {acked:true};
      if(op==='view') return {task_id:tid,seq:2,history:[{task_id:tid,seq:2,message_id:'pgv3-mg-'+tid.slice(5)+'-1-report',from:'mt',to:'chatgpt',kind:'report',returned:false,body:'reply'},{task_id:tid,seq:1,message_id:'t1',from:'chatgpt',to:'mt',kind:'task',returned:false,body:'task'}],waiting_for:'mt'};
      throw Error('unexpected op '+op);
    }};
  f.sandbox._state.seen[tid]=0;
  try {
    await f.sandbox.dispatch(ctx,{task_id:tid},signed(1),f.sandbox._state);
  } catch(e) { /* expected */ }
  assert.ok(f.sandbox._state.inflight[tid],'reservation kept on create failure');
  assert.equal(f.sandbox._state.inflight[tid].phase,'create_attempted');
});

console.log('INV91_RECEIVER_TEST_DONE');
