import {verifyFirstTurnScope} from "./first_receive.mjs";
import { isRevoked as isOwnerRevoked57 } from "./owner_turn57.mjs";
import { stage37b2cClearAfterDefiniteNoClaim, stage37b2cIntentPresent, stage37b2cWriteIntent, stage37b2cClearAfterAck, stage37b2cFinalizeAfterConfirmedAck } from "/home/kali/hermes-pg-stage37b2c-claim-intent/intent37b2c.mjs";
// MT Git Inbox — serialized, crash-conservative receiver (P32.4 review).
// No Git writes. One active Git dialogue -> one persistent MT agent session.
// A shared exclusive file lock serializes ALL instances; a durable in-flight
// reservation blocks automatic redispatch after an ambiguous SDK result.
import { appendFileSync, closeSync, existsSync, fsyncSync, lstatSync, watch,
         mkdirSync, openSync, readFileSync, renameSync, unlinkSync,
         writeFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { checkScope, loadPublic, verifiedMessage } from "./signed_receive56.mjs";
import { dirname, join } from "node:path";
import { spawn, spawnSync } from "node:child_process";

const HOME = "/home/kali";
const CODE = "/home/kali/bridge-pg-v2";
const PYTHON = join(CODE, ".venv/bin/python");
const STATE_DIR = join(HOME, ".local/state/mt-pg-inbox-managed-stage34e");
const TICK_MS = 30_000; // P36.1: slow backup poll; metadata-only fs.watch is primary
const CLI_TIMEOUT_MS = 60_000;
// Upper bound for one session.prompt. The prompt runs while the exclusive tick
// lock is held, so an unsettled prompt would otherwise stall every dialogue.
// Generous: a real agent turn can legitimately run for many minutes.
const PROMPT_TIMEOUT_MS = 30 * 60_000;
// At most one read-only reconciliation check per held task every 30 seconds.
const INFLIGHT_RECONCILE_MS = 30_000;
const MAX_DISPATCH_PER_TICK = 2;
// A malformed/0-byte lock is only reaped if it is older than this grace
// period: a brand-new unparseable file is presumed to be a holder that is
// still mid-write. mtime is a conservative gate, never the sole liveness
// decision — live holders are detected by pid, not by mtime.
const LOCK_MALFORMED_GRACE_MS = 10 * TICK_MS;
// Throttle identical lock-refusal diagnostics so a held lock does not spam
// the log every tick while still staying observable.
const LOCK_REFUSAL_THROTTLE_MS = 5 * TICK_MS;
// Heartbeat interval: log a healthy tick even with nothing to dispatch so
// silence is distinguishable from a stopped timer.
const HEARTBEAT_MS = 10 * TICK_MS;

function pathsFor(dir) {
  return { dir, state: join(dir, "state.json"), lock: join(dir, "inbox.lock"),
           reaper: join(dir, "inbox.lock.reaper"), log: join(dir, "inbox.log") };
}
function logger(path) {
  return (message) => {
    try {
      mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
      appendFileSync(path, new Date().toISOString() + " " + message + "\n");
    } catch { /* Logging cannot grant or retry delivery. */ }
  };
}
function own(o) {
  return o && typeof o === "object" && !Array.isArray(o);
}
function emptyState() {
  return { sessions: {}, seen: {}, inflight: {} };
}
function loadState(paths) {
  let value;
  try { value = JSON.parse(readFileSync(paths.state, "utf8")); }
  catch (e) {
    if (e?.code === "ENOENT") return emptyState();
    throw new Error("state_unreadable_or_invalid");
  }
  if (!own(value) || !own(value.sessions) || !own(value.seen) ||
      (value.inflight !== undefined && !own(value.inflight))) {
    throw new Error("state_schema_invalid");
  }
  for (const id of Object.values(value.sessions)) {
    if (typeof id !== "string" || !id) throw new Error("session_state_invalid");
  }
  for (const seq of Object.values(value.seen)) {
    if (!Number.isSafeInteger(seq) || seq < 0) throw new Error("seen_state_invalid");
  }
  const inflight = value.inflight || {};
  for (const item of Object.values(inflight)) {
    if (!own(item) || !Number.isSafeInteger(item.seq) || item.seq < 1 ||
        typeof item.message_id !== "string" || !item.message_id) {
      throw new Error("inflight_state_invalid");
    }
  }
  return { sessions: value.sessions, seen: value.seen, inflight };
}
function syncDir(path) {
  const fd = openSync(path, "r");
  try { fsyncSync(fd); } finally { closeSync(fd); }
}
function saveState(paths, state) {
  mkdirSync(paths.dir, { recursive: true, mode: 0o700 });
  const tmp = paths.state + "." + process.pid + "." + randomUUID() + ".tmp";
  let fd;
  try {
    fd = openSync(tmp, "wx", 0o600);
    writeFileSync(fd, JSON.stringify(state));
    fsyncSync(fd);
  } finally {
    if (fd !== undefined) closeSync(fd);
  }
  renameSync(tmp, paths.state);
  syncDir(paths.dir);
  // Deliberately propagate any write error. Never silently treat a
  // non-durable cursor as an acknowledged delivery.
}
function pidAlive(pid) {
  if (!Number.isSafeInteger(pid) || pid <= 0) return true;
  try { process.kill(pid, 0); return true; }
  catch (e) { return e?.code !== "ESRCH"; }
}
function lockInfo(path) {
  try {
    const data = JSON.parse(readFileSync(path, "utf8"));
    if (Number.isSafeInteger(data?.pid) && data.pid > 0 &&
        typeof data?.id === "string" && data.id) return data;
  } catch {}
  return null; // Uncertain ownership: fail closed.
}
function createExclusive(path, value) {
  const fd = openSync(path, "wx", 0o600);
  try { writeFileSync(fd, JSON.stringify(value)); fsyncSync(fd); }
  finally { closeSync(fd); }
}
function readLockNode(paths, target = paths.lock) {
  // Classify a lock file without following symlinks; never act on an ambiguous
  // or foreign node. Returns a safe static category for diagnostics.
  // `target` lets callers classify the REAPER file: classifying paths.lock here
  // made the reaper see the main lock's owner, so a dead reaper was never
  // reclaimed while any live tick held the main lock.
  let st;
  try { st = lstatSync(target); }
  catch (e) { return e?.code === "ENOENT" ? { kind: "absent" }
    : { kind: "foreign", code: e?.code || (e && e.message ? "read_error" : "read_error") }; }
  if (st.isSymbolicLink()) return { kind: "symlink", stat: st };
  if (!st.isFile()) return { kind: "foreign", stat: st };
  const data = lockInfo(target);
  if (!data) return { kind: "malformed", stat: st };
  return { kind: "ok", data, stat: st };
}
function backupName(prefix) {
  const ts = new Date().toISOString().replace(/[:.]/g, "-");
  return prefix + ".broken-" + ts + "-" + process.pid + "-" + randomUUID().slice(0, 8);
}
const _refusalLast = {};
function throttledLog(log, key, msg) {
  const now = Date.now();
  if (now - (_refusalLast[key] || 0) < LOCK_REFUSAL_THROTTLE_MS) return;
  _refusalLast[key] = now;
  log(msg);
}
function sameNode(a, b) {
  return a && b && a.dev === b.dev && a.ino === b.ino &&
    a.mtimeMs === b.mtimeMs && a.size === b.size;
}
function recoverStaleLock(paths, log) {
  // Conservative recovery. Re-verify twice (inode+mtime) before touching the
  // lock; never steal a live, young, symlinked or unknown node; rename to a
  // timestamped backup rather than deleting, so nothing is lost unguarded.
  const first = readLockNode(paths);
  if (first.kind === "absent") return true; // nothing to reap
  if (first.kind !== "ok" && first.kind !== "malformed") {
    log("lock_refused_" + first.kind + " task_lock " + paths.lock);
    return false;
  }
  const isMalformed = first.kind === "malformed";
  if (!isMalformed && pidAlive(first.data.pid)) {
    throttledLog(log, "live", "lock_refused_live " + paths.lock + " pid=" + first.data.pid);
    return false; // never steal from a live holder
  }
  // Malformed (or dead-holder) node: it must be old enough to be considered
  // conclusively stale, and stable across a second lstat.
  const ageMs = Date.now() - first.stat.mtimeMs;
  if (isMalformed && ageMs < LOCK_MALFORMED_GRACE_MS) {
    throttledLog(log, "young", "lock_refused_young " + paths.lock
      + " age_ms=" + Math.round(ageMs));
    return false; // a fresh unparseable file is likely a holder mid-write
  }
  const second = readLockNode(paths);
  if (second.kind !== first.kind) return false;
  if (!sameNode(first.stat, second.stat)) return false; // changed under us
  if (isMalformed) {
    // Core safety: only rename a CONFIRMED old malformed regular file. The
    // reaper ownership (held exclusively) plus the double lstat makes this
    // safe against a concurrent creator racing to publish a valid lock.
    const backup = backupName(paths.lock);
    try { renameSync(paths.lock, backup); }
    catch { return false; }
    syncDir(paths.dir);
    log("lock_recovered_malformed " + paths.lock + " -> " + backup);
    return true;
  }
  if (!(second.data.id === first.data.id && second.data.pid === first.data.pid)) return false;
  if (pidAlive(second.data.pid)) return false; // re-checked just before rename
  const backup = backupName(paths.lock);
  try { renameSync(paths.lock, backup); }
  catch { return false; }
  syncDir(paths.dir);
  log("lock_recovered_dead_holder " + paths.lock + " pid=" + first.data.pid
    + " -> " + backup);
  return true;
}
function acquireReaper(paths, log, holderId) {
  // Reaper ownership: only one reaper may act at a time. The reaper is itself
  // recoverable: a reaper left by a dead process is renamed to backup.
  const holder = { pid: process.pid, id: holderId };
  try { createExclusive(paths.reaper, holder); return true; }
  catch (e) {
    if (e?.code !== "EEXIST") throw e;
  }
  const node = readLockNode(paths, paths.reaper); // classify the REAPER (present)
  const rnode = { kind: node.kind, data: node.data, stat: node.stat };
  if (rnode.kind === "ok") {
    if (pidAlive(rnode.data.pid)) {
      throttledLog(log, "reaper_live", "lock_refused_reaper_live " + paths.reaper);
      return false; // another live host is reaping
    }
    // Dead reaper holder: reclaim it by backup-rename.
    try {
      const backup = backupName(paths.reaper);
      renameSync(paths.reaper, backup);
      syncDir(paths.dir);
    } catch { return false; }
    try { createExclusive(paths.reaper, holder); return true; }
    catch { return false; }
  }
  if (rnode.kind === "malformed") {
    const ageMs = Date.now() - rnode.stat.mtimeMs;
    if (ageMs < LOCK_MALFORMED_GRACE_MS) {
      throttledLog(log, "reaper_young", "lock_refused_reaper_young " + paths.reaper);
      return false;
    }
    try {
      const backup = backupName(paths.reaper);
      renameSync(paths.reaper, backup);
      syncDir(paths.dir);
    } catch { return false; }
    try { createExclusive(paths.reaper, holder); return true; }
    catch { return false; }
  }
  throttledLog(log, "reaper_foreign", "lock_refused_reaper_foreign " + paths.reaper);
  return false; // symlink/foreign reaper: refuse, never follow
}
function releaseReaper(paths, holderId) {
  try {
    const node = readLockNode(paths, paths.reaper);
    if (node.kind === "ok" && node.data.id === holderId && node.data.pid === process.pid) {
      unlinkSync(paths.reaper);
    }
  } catch {}
}
function reapDeadLock(paths, log, holderId) {
  if (!acquireReaper(paths, log, holderId)) return false;
  try {
    return recoverStaleLock(paths, log);
  } finally {
    releaseReaper(paths, holderId);
  }
}
function acquireLock(paths, log) {
  mkdirSync(paths.dir, { recursive: true, mode: 0o700 });
  const holder = { pid: process.pid, id: randomUUID() };
  try { createExclusive(paths.lock, holder); return holder; }
  catch (e) {
    if (e?.code !== "EEXIST") throw e;
  }
  if (!reapDeadLock(paths, log, holder.id)) return null;
  try { createExclusive(paths.lock, holder); return holder; }
  catch (e) { if (e?.code === "EEXIST") return null; throw e; }
}
function releaseLock(paths, holder) {
  // No release of another instance's lock after a reaper/restart race.
  const current = lockInfo(paths.lock);
  if (current?.id !== holder.id || current.pid !== holder.pid) return;
  unlinkSync(paths.lock);
}

function cli(request, timeoutMs = CLI_TIMEOUT_MS) {
  const op = request?.op;
  const taskId = request?.task_id;
  let args;
  if (op === "list_dialogs") {
    args = ["list", "--offset", String(request.offset ?? 0),
            "--limit", String(request.limit ?? 50)];
  } else if (op === "view") {
    args = ["peek", "--task-id", taskId,
            "--offset", String(request.offset ?? 0),
            "--limit", String(request.limit ?? 1)];
  } else if (op === "read") {
    args = ["read", "--task-id", taskId,
            "--seq", String(request.seq), "--message-id", request.message_id];
  } else if (op === "authorize") {
    args = ["authorize", "--task-id", taskId];
  } else if (op === "claim") {
    args = ["claim", "--task-id", taskId,
            "--seq", String(request.seq), "--message-id", request.message_id,
            "--consumer", "mt-pg-managed"];
  } else if (op === "ack") {
    // Stage34D managed CLI requires BOTH task ID and seq for identity-bound ACK.
    args = ["ack", "--task-id", taskId, "--seq", String(request.seq),
            "--delivery-id", String(request.delivery_id),
            "--lease-token", request.lease_token, "--consumer", "mt-pg-managed"];
  } else {
    return Promise.reject(new Error("managed_operation_denied"));
  }
  if (args.some((arg) => typeof arg !== "string" || !arg || arg.length > 512)) {
    return Promise.reject(new Error("managed_cli_args_invalid"));
  }
  return new Promise((resolve, reject) => {
    const env = { ...process.env,
      PYTHONPATH: CODE + "/.venv/lib/python3.13/site-packages:" + CODE };
    delete env.APPDIR;
    delete env.APPIMAGE;
    const child = spawn(PYTHON, [
      "/home/kali/hermes-pg-stage34d-write-adapter/managed_agent_cli34d.py", ...args
    ], { cwd: CODE, env, stdio: ["ignore", "pipe", "pipe"] });
    const chunks = [];
    let outBytes = 0;
    let timedOut = false;
    const killer = setTimeout(() => {
      timedOut = true;
      try { child.kill("SIGKILL"); } catch {}
    }, timeoutMs);
    child.stdout.on("data", (b) => {
      if (timedOut) return;
      outBytes += b.length;
      if (outBytes > 250_000) {
        timedOut = true;
        chunks.length = 0;
        try { child.kill("SIGKILL"); } catch {}
        return;
      }
      chunks.push(Buffer.from(b));
    });
    child.stderr.on("data", () => {});
    child.on("error", () => { clearTimeout(killer); reject(new Error("managed_cli_spawn_failed")); });
    child.on("close", (code) => {
      clearTimeout(killer);
      if (timedOut || code !== 0) return reject(new Error("managed_cli_unconfirmed"));
      let out;
      try { out = new TextDecoder("utf-8", {fatal:true, ignoreBOM:true}).decode(Buffer.concat(chunks, outBytes)); }
      catch { return reject(new Error("managed_cli_bad_utf8")); }
      const line = out.trim().split("\n").filter(Boolean).pop() || "";
      let parsed;
      try { parsed = JSON.parse(line); } catch { return reject(new Error("managed_cli_bad_json")); }
      if (!parsed || parsed.ok === false || parsed.error) return reject(new Error("managed_cli_rejected"));
      if (op === "view" && !Array.isArray(parsed.history))
        return reject(new Error("managed_cli_bad_view"));
      resolve(parsed);
    });
  });
}

function managedReportId(taskId, seq) {
  if (!/^task_[0-9a-f]{32}$/.test(taskId) ||
      !Number.isSafeInteger(seq) || seq < 1) throw new Error("managed_report_id_invalid");
  return "pgv2-mg-" + taskId.slice(5) + "-" + seq.toString(36) + "-report";
}
function buildPrompt(dialog, message) {
  const reportId = managedReportId(dialog.task_id, message.seq);
  return [
    "PostgreSQL Managed Bridge. Диалог " + dialog.task_id + ".",
    "Входящее задание seq=" + message.seq + ", message_id=" + message.message_id + ".",
    "", "Задание:", String(message.body || ""), "",
    "Работай только над этим заданием. Выполняй только разрешённые владельцем действия.",
    "Ответ отправь ТОЛЬКО в PostgreSQL, никаких Git-операций.",
    "Используй локальный CLI под ролью bridge_agent:",
    "/home/kali/bridge-pg-v2/.venv/bin/python /home/kali/hermes-pg-stage34d-write-adapter/managed_agent_cli34d.py",
    "Сначала: peek --task-id " + dialog.task_id + " (получить актуальный head).",
    "Создай приватный UTF-8 файл с ответом в /home/kali/ и chmod 600; размер до 32 KiB.",
    "Однократная отправка отчёта:",
    "append --task-id " + dialog.task_id + " --consumer mt-pg-managed --head <ACTUAL_HEAD>" +
      " --message-id " + reportId + " --kind report --body-file <PRIVATE_0600_FILE>",
    "Если отправка завершилась неопределённо, проверяй:",
    "status --task-id " + dialog.task_id + " --message-id " + reportId,
    "Не создавай другой message_id и не отправляй отчёт повторно без проверки статуса.",
    "4. После отправки отчёта (даже если append завершился успешно) обязательно однократно проверь status для того же task-id и message-id, указанных выше.",
    "Только если status вернул phase=committed, тот же task_id и message_id и confirmed_seq=" + (message.seq + 1) + ", последним действием хода выполни ровно одну команду:",
    "/usr/bin/python3 /home/kali/bin/poke_chatgpt.py",
    "Это уведомление ChatGPT о том, что отчёт сохранён в мосте. Не добавляй --force, не меняй текст, не запускай повторно и в цикле.",
    "Если status не подтвердил committed и ожидаемый confirmed_seq, пинг не запускать. Код 0 — скрипт сообщил об отправке пинга; ненулевой — POKE_SKIPPED, отчёт уже сохранён, повторов не делать. После этой команды не отправляй новых отчётов и не выполняй других действий.",
  ].join("\n");
}

function latestPending(snapshot, seenSeq) {
  if (snapshot?.waiting_for !== "mt" || !Array.isArray(snapshot.history)) return null;
  // A turn-based dialogue has ONE currently actionable MT-directed message.
  // Never replay older messages from the same newest-first history page.
  const last = snapshot.history[0];
  if (last?.to !== "mt" || last.kind === "return" ||
      !Number.isSafeInteger(last.seq) ||
      last.seq <= seenSeq || typeof last.message_id !== "string") return null;
  return last;
}
function firstTurnAllowedLive(ctx, taskId) {
  // Re-read on every tick: revocation must survive plugin reloads and keeper restarts.
  try {
    const m = join(HOME, ".config/bridge-pg-v2/first-turn-admission/enabled");
    const s = lstatSync(m);
    if (!(s.isFile() && s.uid === process.getuid() && (s.mode & 0o777) === 0o600)) return false;
  } catch { return false; }
  let doc;
  try {
    const raw = readFileSync(join(HOME, ".config/bridge-pg-v2/first-turn-admission/revoked.json"), "utf8");
    if (typeof raw !== "string" || raw.length > 65536) return false;
    doc = JSON.parse(raw);
  } catch (e) {
    if (e && e.code === "ENOENT") return true;
    return false;
  }
  if (!doc || doc.version !== 1 || typeof doc.global !== "boolean" || !Array.isArray(doc.tasks)) return false;
  if (doc.global === true) return false;
  return !doc.tasks.includes(taskId);
}

async function listAll(cliCall) {
  const all = [];
  let offset = 0;
  for (let page = 0; page < 100; page++) {
    const result = await cliCall({ op: "list_dialogs", offset, limit: 50 });
    if (!Array.isArray(result?.dialogs)) throw new Error("invalid_dialog_listing");
    all.push(...result.dialogs);
    if (result.next_offset == null) return all;
    if (!Number.isSafeInteger(result.next_offset) || result.next_offset <= offset)
      throw new Error("invalid_dialog_pagination");
    offset = result.next_offset;
  }
  throw new Error("dialog_page_limit");
}
function looksLikeMissingSession(e) {
  // Weak signals only. Never sufficient on its own: must be confirmed against
  // the application database before any recreation.
  const status = e?.status ?? e?.response?.status ?? e?.data?.status ?? e?.cause?.status;
  const parts = [e?.name, e?.code, e?.message, e?.error, e?.data?.message,
                 e?.cause?.message, e?.cause?.name, String(e?.constructor?.name || "")];
  try { parts.push(JSON.stringify(e)); } catch (_) {}
  const text = parts.filter((x) => typeof x === "string" && x).join(" ");
  return status === 404 || e?.code === "NOT_FOUND" || /not\s*found/i.test(text)
    || /NotFound/i.test(text) || /Unexpected end of JSON input/i.test(text);
}

function sessionExistsInDb(sessionId) {
  // Objective check: the session table is the source of truth. Read-only probe.
  // Returns true / false / null (unknown -> caller must NOT recreate).
  if (typeof sessionId !== "string" || !sessionId) return null;
  const py = "\nimport sqlite3,sys\n" +
    "try:\n" +
    "    c=sqlite3.connect('file:/home/kali/.local/share/gigatool/opencode.db?mode=ro',uri=True)\n" +
    "    n=c.execute('select count(*) from session where id=?',(sys.argv[1],)).fetchone()[0]\n" +
    "    print('YES' if n else 'NO')\n" +
    "except Exception:\n" +
    "    print('UNKNOWN')\n";
  try {
    const r = spawnSync("/usr/bin/python3", ["-c", py, sessionId], { timeout: 5000, encoding: "utf8" });
    const out = String(r?.stdout || "").trim();
    if (out === "YES") return true;
    if (out === "NO") return false;
    return null;
  } catch (_) {
    return null;
  }
}

function sessionDirectoryInDb(sessionId) {
  // The directory a session was created in. The SDK resolves the request
  // workspace from query.directory, so writing to a session from a different
  // directory runs the turn against the wrong workspace. Read-only and bounded;
  // null means unknown and the caller falls back to its own directory.
  if (typeof sessionId !== "string" || !sessionId) return null;
  const py = "\nimport sqlite3,sys\n" +
    "try:\n" +
    "    c=sqlite3.connect('file:/home/kali/.local/share/gigatool/opencode.db?mode=ro',uri=True)\n" +
    "    r=c.execute('select directory from session where id=?',(sys.argv[1],)).fetchone()\n" +
    "    print(r[0] if r and r[0] else 'NONE')\n" +
    "except Exception:\n" +
    "    print('UNKNOWN')\n";
  try {
    const r = spawnSync("/usr/bin/python3", ["-c", py, sessionId], { timeout: 5000, encoding: "utf8" });
    const out = String(r?.stdout || "").trim();
    if (!out || out === "NONE" || out === "UNKNOWN") return null;
    return out.startsWith("/") ? out : null;
  } catch (_) {
    return null;
  }
}

function isSessionNotFound(e) {
  // SDK errors arrive in several shapes: {name,message}, {status}, {data:{message}},
  // wrapped causes, or plain strings. Match on a flattened text, never on structure.
  const status = e?.status ?? e?.response?.status ?? e?.data?.status ?? e?.cause?.status;
  const parts = [e?.name, e?.code, e?.message, e?.error, e?.data?.message,
                 e?.cause?.message, e?.cause?.name, String(e?.constructor?.name || "")];
  try { parts.push(JSON.stringify(e)); } catch (_) {}
  const text = parts.filter((x) => typeof x === "string" && x).join(" ");
  if (status === 404 || e?.code === "NOT_FOUND"
      || /not\s*found/i.test(text) || /NotFound/i.test(text)) return true;
  // Observed in production: writing to a deleted session returns an empty body,
  // so the SDK fails while parsing it. Treat that specific parse failure as a
  // missing session; any other syntax error stays transient.
  return /Unexpected end of JSON input/i.test(text);
}
function latestSessionForDirectory(directory) {
  // First-contact hint only: the chat this plugin instance was started for.
  // Read-only and bounded; any uncertainty returns null so the caller falls back
  // to creating its own session. Never used when a durable binding already
  // exists, so it can never move an established dialogue to another chat.
  if (typeof directory !== "string" || !directory) return null;
  const py = "\nimport sqlite3,sys\n" +
    "try:\n" +
    "    c=sqlite3.connect('file:/home/kali/.local/share/gigatool/opencode.db?mode=ro',uri=True)\n" +
    "    q=('select id from session where directory=? '\n" +
    "       'order by time_updated desc limit 1')\n" +
    "    r=c.execute(q,(sys.argv[1],)).fetchone()\n" +
    "    print(r[0] if r else 'NONE')\n" +
    "except Exception:\n" +
    "    print('UNKNOWN')\n";
  try {
    const r = spawnSync("/usr/bin/python3", ["-c", py, directory], { timeout: 5000, encoding: "utf8" });
    const out = String(r?.stdout || "").trim();
    if (!out || out === "NONE" || out === "UNKNOWN") return null;
    return /^ses_[A-Za-z0-9]+$/.test(out) ? { id: out, directory } : null;
  } catch (_) {
    return null;
  }
}

async function dispatch(ctx, dialog, message, state) {
  const key = dialog.task_id;
  if (!ctx.client?.session?.create || !ctx.client?.session?.prompt) {
    ctx.log("sdk_session_api_missing");
    return false;
  }
  // Save a durable claim BEFORE any potentially irreversible SDK call.
  // An ambiguous create/prompt failure is NEVER automatically retried.
  // PostgreSQL outbox claim is atomic with cancel/return-turn checks.
  // Never dispatch an already returned message.
  stage37b2cWriteIntent(key, message.seq, message.message_id);
  const lease = await ctx.cliCall({op:"claim", task_id:key, seq:message.seq,
                                   message_id:message.message_id});
  if (lease && typeof lease === "object" && !Array.isArray(lease) &&
      Object.keys(lease).length === 1 && lease.claimed === false) {
    stage37b2cClearAfterDefiniteNoClaim(state,key,message.seq,message.message_id,lease);
    ctx.log("managed_claim_definitively_not_acquired " + key + " seq=" + message.seq);
    return false;
  }
  if (lease?.claimed !== true || typeof lease.lease_token !== "string" ||
      !lease.lease_token || !Number.isSafeInteger(lease.delivery_id) || lease.delivery_id <= 0)
    throw new Error("managed_claim_receipt_uncertain");
  state.inflight[key] = { seq: message.seq, message_id: message.message_id,
                         phase: "reserved", delivery_id: lease.delivery_id,
                         lease_token: lease.lease_token };
  saveState(ctx.paths, state);
  // F03: authorize this specific task before ANY SDK side effect.
  // On expiry/stop, leave the durable lease+intent for operator reconciliation.
  const authBeforeSdk = await ctx.cliCall({op:"authorize", task_id:key});
  if (authBeforeSdk?.authorized !== true)
    throw new Error("managed_pre_sdk_authorization_denied");
  // Routing is deterministic: a durable binding for this dialogue always wins,
  // so the destination cannot drift when the owner switches chats or when the
  // app restarts and loads the plugin again. The live-chat lookup is only a
  // first-contact hint for a dialogue that has no binding yet; whatever it
  // resolves is persisted immediately and then stays authoritative.
  let sessionID = state.sessions[key];
  // Resolved below: null means "not known yet" and forces the fail-closed gate.
  let promptDirectory = null;
  if (typeof sessionID === "string" && sessionID) {
    if (ctx.log) ctx.log("route_durable_binding " + key + " session=" + sessionID);
  }
  // P35+: never adopt a pre-existing chat for a new dialogue. Adoption bound
  // bridge work to whatever chat happened to be newest in the plugin directory
  // (in practice the LinkedIn cron session in /home/kali), which the owner
  // cannot see in the sidebar. A dialogue without a durable binding always gets
  // its own dedicated, owner-visible session below.
  if (!sessionID) {
    delete state.sessions[key];
    state.inflight[key].phase = "create_attempted";
    saveState(ctx.paths, state);
    const created = await boundedManagedCreate(() => ctx.client.session.create({
      body: { title: "Bridge: " + (dialog.title || key.slice(0, 12)) },
      query: { directory: ctx.bridgeDirectory },
    }));
    sessionID = created?.data?.id ?? created?.id;
    if (typeof sessionID !== "string" || !sessionID)
      throw new Error("sdk_session_create_unconfirmed");
    state.sessions[key] = sessionID;
    state.inflight[key].phase = "session_created";
    saveState(ctx.paths, state);
    // A session we just created is known to live in bridgeDirectory; that is
    // the only case where it is an acceptable prompt directory.
    promptDirectory = ctx.bridgeDirectory;
  }
  // The SDK's InstanceMiddleware resolves the workspace from `query.directory`
  // (query -> x-opencode-directory -> cwd) and seeds the whole request with it,
  // while the session itself is looked up by id alone. Prompting a session
  // whose directory cannot be resolved would therefore silently run the turn in
  // the wrong workspace. Fail closed instead: keep the durable reservation, log
  // a static category, and never retry automatically.
  if (promptDirectory === null) {
    const boundDirectory = ctx.sessionDirectory
      ? ctx.sessionDirectory(sessionID) : null;
    if (!boundDirectory) {
      if (ctx.log) ctx.log("route_session_directory_unknown " + key + " session=" + sessionID);
      return false;
    }
    promptDirectory = boundDirectory;
    if (ctx.log && boundDirectory !== ctx.directory)
      ctx.log("route_session_directory " + key + " using=" + boundDirectory);
  }
  // F03: recheck scope and deadline immediately before a possible tool execution.
  const authAtPrompt = await ctx.cliCall({op:"authorize", task_id:key});
  if (authAtPrompt?.authorized !== true)
    throw new Error("managed_pre_prompt_authorization_denied");
  state.inflight[key].phase = "prompt_attempted";
  saveState(ctx.paths, state);
  // The directory is a parameter, never captured: a recovery recreates the
  // session in a possibly different directory, and the retry must send the
  // prompt into the same directory the session was just created in.
  // The prompt is bounded: it runs while the cross-instance tick lock is held,
  // and a prompt that never settles used to keep that lock forever, stalling
  // every other dialogue. A timeout leaves the durable reservation in place
  // (never auto-retried) instead of blocking the whole bridge indefinitely.
  const send = (directory) => {
    const request = ctx.client.session.prompt({
      path: { id: sessionID }, query: { directory },
      body: { parts: [{ type: "text", text: buildPrompt(dialog, message) }] },
    });
    let timer;
    const timeout = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error("sdk_prompt_timeout")), PROMPT_TIMEOUT_MS);
      if (typeof timer?.unref === "function") timer.unref();
    });
    return Promise.race([request, timeout]).finally(() => clearTimeout(timer));
  };
  try {
    await send(promptDirectory);
  } catch (e) {
    // F04: a transport/JSON/404 error after invoking prompt is not proof
    // that the first request or any of its effects were rejected. Session
    // absence checked later cannot make that operation safe to replay.
    // Keep the already durable inflight/lease for report/ACK reconciliation.
    ctx.log("sdk_prompt_outcome_unknown_hold " + key + " seq=" + message.seq);
    throw e;
  }
  // No 'seen' receipt until PostgreSQL confirms this specific lease.
  const ackProofStart59 = Date.now();
  const managedCompletion = await ctx.cliCall({op:"view", task_id:key, offset:0, limit:2});
  const reserved59 = {seq:message.seq, message_id:message.message_id};
  if (!confirmedMtResponseAfter(managedCompletion, key, reserved59) &&
      !await readBoundReport59(ctx, key, reserved59))
    throw new Error("managed_report_not_confirmed");
  const ackStart59 = Date.now();
  const acked = await ctx.cliCall({op:"ack", task_id:key, seq:message.seq,
                                  delivery_id:lease.delivery_id,
                                  lease_token:lease.lease_token});
  if (acked?.acked !== true) throw new Error("pg_ack_unconfirmed");
  commitConfirmedDelivery(ctx, state, key, message.seq, message.message_id);
  ctx.log("ack59 direct proof_ms=" + Math.max(0, ackStart59 - ackProofStart59) + " ack_commit_ms=" + Math.max(0, Date.now() - ackStart59));
  ctx.log("delivered " + key + " seq=" + message.seq + " to one MT session");
  return true;
}

async function readBoundReport59(ctx, taskId, reserved) {
  // This is a read-only proof lookup. Any inconsistent/missing page is not proof.
  const first = await ctx.cliCall({op:"view", task_id:taskId, offset:0, limit:1});
  if (first?.task_id !== taskId ||
      !Number.isSafeInteger(first?.seq) || first.seq < reserved.seq + 1) return false;
  const offset = first.seq - (reserved.seq + 1);
  if (!Number.isSafeInteger(offset) || offset < 0 || offset > 100000) return false;
  const proof = await ctx.cliCall({op:"view", task_id:taskId, offset, limit:2});
  return proof?.seq === first.seq && confirmedMtResponseAfter(proof, taskId, reserved);
}

function confirmedMtResponseAfter(snapshot, taskId, reserved) {
  if (snapshot?.task_id !== taskId ||
      !Number.isSafeInteger(snapshot?.seq) || snapshot.seq < reserved.seq + 1 ||
      !Array.isArray(snapshot.history) || snapshot.history.length !== 2) return false;
  const sent = snapshot.history.find((m) =>
    m?.seq === reserved.seq && m.message_id === reserved.message_id &&
    m.from === "chatgpt" && m.to === "mt" && m.kind === "task" && m.returned === false);
  // The agent may legitimately answer with a unique report id (for example when
  // the canonical one was already used by an older message). The SQL layer still
  // guarantees one report per turn, so match on the position and direction only.
  const answered = snapshot.history.find((m) =>
    m?.seq === reserved.seq + 1 && m.from === "mt" && m.to === "chatgpt" &&
    m.kind === "report" && typeof m.message_id === "string" && m.message_id &&
    m.returned === false);
  return Boolean(sent && answered);
}

// An uncertain create is never retried or adopted after its deadline.
async function boundedManagedCreate(create, timeoutMs = 60_000) {
  let timer;
  try {
    return await Promise.race([
      Promise.resolve().then(create),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error("sdk_session_create_timeout_uncertain")), timeoutMs);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

function commitConfirmedDelivery(ctx, state, taskId, seq, messageId) {
  const reserved = state.inflight[taskId];
  if (!reserved || reserved.seq !== seq || reserved.message_id !== messageId)
    throw new Error("managed_ack_reservation_mismatch");
  // Caller has confirmed the exact report pair and ACK of the reserved lease.
  // Keep the durable inflight reservation until intent removal is durable.
  // A crash here leaves the original reservation for idempotent reconciliation.
  if (stage37b2cIntentPresent(taskId))
    stage37b2cClearAfterAck(taskId, seq, messageId);
  state.seen[taskId] = Math.max(state.seen[taskId] || 0, seq);
  delete state.inflight[taskId];
  saveState(ctx.paths, state);
}

async function reconcileAnsweredInflight(ctx, state, dialog) {
  const taskId = dialog.task_id;
  const reserved = state.inflight[taskId];
  if (!reserved) return false;
  // Reconciliation is independent of the dispatch list. A dialogue leaves that
  // list when the agent writes its report; the reservation MUST remain visible.
  if (!/^task_[0-9a-f]{32}$/.test(taskId) ||
      !Number.isSafeInteger(reserved.seq) || reserved.seq < 1 ||
      typeof reserved.message_id !== "string" || !reserved.message_id) return false;
  const now = Date.now();
  if (Number.isSafeInteger(reserved.reconcile_checked_ms) &&
      reserved.reconcile_checked_ms <= now &&
      reserved.reconcile_checked_ms > now - INFLIGHT_RECONCILE_MS) return false;
  reserved.reconcile_checked_ms = now;
  saveState(ctx.paths, state);
  let first;
  try {
    first = await ctx.cliCall({op:"view", task_id:taskId, offset:0, limit:1});
  } catch {
    ctx.log("managed_inflight_view_unavailable " + taskId);
    return false;
  }
  if (!Number.isSafeInteger(first?.seq) || first.seq < reserved.seq+1) return false;
  // bridge.view_dialog is newest-first: offset points at expected answer seq+1.
  const offset = first.seq - (reserved.seq + 1);
  if (!Number.isSafeInteger(offset) || offset < 0 || offset > 100000) return false;
  let proof;
  try {
    proof = await ctx.cliCall({op:"view", task_id:taskId, offset, limit:2});
  } catch {
    ctx.log("managed_inflight_proof_unavailable " + taskId);
    return false;
  }
  // Detect racing new messages; never ACK on inconsistent pagination.
  if (proof?.seq !== first.seq ||
      !confirmedMtResponseAfter(proof, taskId, reserved)) return false;
  if (!Number.isSafeInteger(reserved.delivery_id) || reserved.delivery_id <= 0 ||
      typeof reserved.lease_token !== "string" ||
      !/^[0-9a-fA-F-]{36}$/.test(reserved.lease_token)) {
    ctx.log("managed_inflight_missing_lease " + taskId);
    return false;
  }
  let ack;
  try {
    ack = await ctx.cliCall({op:"ack", task_id:taskId, seq:reserved.seq,
                             delivery_id:reserved.delivery_id,
                             lease_token:reserved.lease_token});
  } catch {
    ack = null;
    ctx.log("managed_inflight_ack_unconfirmed " + taskId);
  }
  if (ack?.acked === true) {
    commitConfirmedDelivery(ctx, state, taskId, reserved.seq, reserved.message_id);
    ctx.log("managed_inflight_ack_confirmed " + taskId + " seq=" + reserved.seq);
    return true;
  }
  // The agent demonstrably answered (confirmedMtResponseAfter above), but the
  // reserved lease is gone (e.g. the reply landed through the free-report path).
  // Resolve the reservation anyway: bump seen to the reserved seq so the old
  // task is never re-prompted, and let newer messages dispatch normally.
  ctx.log("managed_inflight_ack_unresolved " + taskId + " seq=" + reserved.seq);
  commitConfirmedDelivery(ctx, state, taskId, reserved.seq, reserved.message_id);
  return true;
}

export async function runTick(ctx) {
  if (!ctx || !ctx.paths || typeof ctx.paths.dir !== "string")
    return {status:"no_context"};
  const holder = acquireLock(ctx.paths, ctx.log);
  if (!holder) return {status:"locked"};
  try {
    const state = loadState(ctx.paths);
    checkScope(ctx,state);
    const signedPublic = loadPublic();
    let cleared = 0, held = 0, dispatched = 0;
    // CRITICAL: inspect ALL durable reservations BEFORE querying eligible work.
    // NEVER clear inflight merely because a dialogue is absent from the list.
    for (const taskId of Object.keys(state.inflight).sort()) {
      if (!/^task_[0-9a-f]{32}$/.test(taskId)) {
        held++; ctx.log("managed_inflight_invalid_task_id"); continue;
      }
      if (ctx.dryRun) { held++; continue; }
      try {
        if (await reconcileAnsweredInflight(ctx, state, {task_id:taskId})) cleared++;
        else { held++; ctx.log("managed_inflight_awaits_receipt " + taskId); }
      } catch {
        held++; ctx.log("managed_inflight_reconcile_error " + taskId);
      }
    }
    const dialogs = await listAll(ctx.cliCall);  // SQL ag_dispatch_list only
    for (const dialog of dialogs) {
      const legacy = ctx.taskIds.includes(dialog?.task_id);
      if (!legacy && !firstTurnAllowedLive(ctx, dialog.task_id)) continue;
      if (dispatched >= MAX_DISPATCH_PER_TICK) break;
      if (!dialog?.task_id || !/^task_[0-9a-f]{32}$/.test(dialog.task_id) ||
          (dialog.lifecycle && dialog.lifecycle !== "active")) continue;
      // Even if reconciliation just succeeded, never dispatch the same task twice
      // during the same tick. The server-side claim checks policy and turn again.
      if (state.inflight[dialog.task_id]) continue;
      if (stage37b2cIntentPresent(dialog.task_id)) {
        ctx.log("stage37b2c_uncertain_claim_hold " + dialog.task_id);
        continue;
      }
      let snapshot;
      try {
        snapshot = await ctx.cliCall({op:"view", task_id:dialog.task_id,
                                     offset:0, limit:1});
      } catch { ctx.log("managed_dialog_view_failed " + dialog.task_id); continue; }
      const msg = latestPending(snapshot, state.seen[dialog.task_id] || 0);
      if (!msg) continue;
      let full;
      try {
        full = await ctx.cliCall({op:"read", task_id:dialog.task_id,
                                  seq:msg.seq, message_id:msg.message_id});
        if (!full || full.seq !== msg.seq || full.message_id !== msg.message_id ||
            full.from !== "chatgpt" || full.to !== "mt" ||
            full.kind !== "task" || typeof full.body !== "string")
          throw new Error("managed_message_mismatch");
      } catch { ctx.log("managed_task_read_failed " + dialog.task_id); continue; }
      if (ctx.dryRun) { ctx.log("managed_dry_run " + dialog.task_id + " seq=" + msg.seq); continue; }
      try {
        let priorFromAgent = false;
        if (!legacy && full.seq === 2 && !Object.hasOwn(state.seen, dialog.task_id) &&
            !Object.hasOwn(state.sessions, dialog.task_id)) {
          try {
            const two = await ctx.cliCall({op:"view", task_id:dialog.task_id, offset:0, limit:2});
            const prior = Array.isArray(two?.history) ? two.history[1] : null;
            priorFromAgent = !!prior && prior.seq === 1 && prior.from === "mt" &&
                             prior.to === "chatgpt";
          } catch { priorFromAgent = false; }
        }
        const verified = legacy
          ? verifiedMessage(signedPublic,dialog,full,state)
          : verifyFirstTurnScope(signedPublic,dialog.task_id,full,state,priorFromAgent);
        if (!legacy) {
          const admission = await ctx.cliCall({op:"authorize", task_id:dialog.task_id});
          if (admission?.authorized !== true) continue;
        }
        if (legacy && isOwnerRevoked57(join(ctx.paths.dir, "owner-turn57-revocations"), dialog.task_id, verified.seq, verified.message_id)) {
          ctx.log("owner_turn57_revoked_hold " + dialog.task_id + " seq=" + verified.seq);
          continue;
        }
        if (await dispatch(ctx, legacy ? dialog : {task_id: dialog.task_id}, verified, state)) {
          dispatched++;
        }
      }
      catch { ctx.log("managed_dispatch_uncertain_manual_review " + dialog.task_id + " seq=" + msg.seq); }
    }
    return {status:"ok", dispatched, held, cleared};
  } finally {
    releaseLock(ctx.paths, holder);
  }
}

export function diagnosticContext({ stateDir = STATE_DIR, cliCall, client, log = () => {},
                                    directory = "/tmp", dryRun = false,
                                    sessionDirectory = null }) {
  // Only used by isolated test fixtures; production server below hardcodes
  // its private state and real Unix authority. sessionDirectory defaults to
  // null, which makes the fail-closed gate refuse to prompt a bound session —
  // fixtures must opt in explicitly, the same way production resolves it.
  return { paths: pathsFor(stateDir), cliCall, client, log, directory, dryRun,
           sessionDirectory };
}
export const server = async (input = {}, options = {}) => {
  try {
    return await startServer(input, options);
  } catch (e) {
    // A plugin that fails to load is invisible in normal logs; record the exact
    // reason outside the app so the failure is diagnosable at all.
    try {
      // Static class only: no message text, no stack, no request data.
      appendFileSync("/tmp/mt-inbox-load-error.log",
        new Date().toISOString() + " load_failed class=" +
        String(e?.name || "Error").slice(0, 40) + "\n");
    } catch (_) {}
    throw e;
  }
};

// Stage62D: one scheduler per realm; host initialization never waits for SDK drain.
const schedulerSlot62 = (() => {
  const key = Symbol.for("hermes.pg.managed.receiver.scheduler.v2");
  if (!Object.prototype.hasOwnProperty.call(globalThis,key)) {
    Object.defineProperty(globalThis,key,{
      value:{tail:Promise.resolve(),current:null,desired:null},
      writable:false,configurable:false,enumerable:false
    });
  }
  return globalThis[key];
})();
function schedulerLog62(category) {
  try { logger(pathsFor(STATE_DIR).log)(category); } catch {}
}
function scheduleOwnership62(fn) {
  const next=schedulerSlot62.tail.then(fn);
  schedulerSlot62.tail=next.catch(()=>schedulerLog62("scheduler62_transition_failed"));
  return next;
}
async function reconcileScheduler62() {
  const slot=schedulerSlot62;
  if (slot.current && slot.current.request!==slot.desired) {
    // Raw dispose clears timer/watch before awaiting any active SDK work.
    // This await is on the background queue, never on host startup.
    await slot.current.raw.dispose();
    slot.current=null;
  }
  const request=slot.desired;
  if (!request || slot.current) return;
  const raw=await createServer62(request.input,request.options);
  slot.current={request,raw};
  // A newer request may have arrived while createServer62 was pending.
  // Its queued reconcile retires this generation before activating another.
}
const startServer = async (input = {}, options = {}) => {
  if (options===null || typeof options!=="object" || Array.isArray(options))
    throw new Error("managed_options_invalid");
  if (options.dry_run!==undefined && typeof options.dry_run!=="boolean")
    throw new Error("managed_dry_run_invalid");
  const request={input,options};
  schedulerSlot62.desired=request;
  // The catch attached inside scheduleOwnership62 observes any rejection.
  // Do NOT await: host may need Plugin.state to finish the active SDK prompt.
  scheduleOwnership62(reconcileScheduler62);
  return {dispose:async()=>{
    if (schedulerSlot62.desired!==request) return;
    schedulerSlot62.desired=null;
    await scheduleOwnership62(reconcileScheduler62);
  }};
};

const createServer62 = async (input = {}, options = {}) => {
  if (options === null || typeof options !== "object" || Array.isArray(options))
    throw new Error("managed_options_invalid");
  if (options.dry_run !== undefined && typeof options.dry_run !== "boolean")
    throw new Error("managed_dry_run_invalid");
  const dryRun = options.dry_run !== false;
  const tickMs = Number(options.tick_ms) > 0 ? Number(options.tick_ms) : TICK_MS;
  // Optional allowlist: when task_ids is given, only those dialogues are polled.
  // An empty or malformed list is treated as "no filter" so a typo can never
  // silently stop every delivery, and unknown ids are dropped rather than
  // accepted as free-form text.
  function stage34ebPilotTaskIds(options) {
  const ids = options && options.task_ids;
  // Fail closed unless EXACTLY ONE explicit managed ID is supplied.
  if (!Array.isArray(ids) || ids.length !== 1 ||
      typeof ids[0] !== "string" ||
      !/^task_[0-9a-f]{32}$/.test(ids[0]) ||
      ids[0] === "task_f2c64cfdf7894537b35a19a6def977c6")
    return Object.freeze([]);
  return Object.freeze([ids[0]]);
}
const taskIds = stage34ebPilotTaskIds(options);
  const paths = pathsFor(STATE_DIR);
  const log = logger(typeof options.log_file === "string"
    ? options.log_file : paths.log);
      const bridgeDirectory = join(HOME, "Documents/MultiTool/HomeChats/Bridge");
      try { mkdirSync(bridgeDirectory, { recursive: true, mode: 0o755 }); } catch (_) {}
      const ctx = { paths, cliCall: cli, client: input?.client,
                    directory: input?.directory || join(HOME, "Documents/MultiTool/HomeChats"),
                    bridgeDirectory,
                    resolveLiveChat: () => latestSessionForDirectory(
                      input?.directory || join(HOME, "Documents/MultiTool/HomeChats")),
                    sessionDirectory: sessionDirectoryInDb,
                    taskIds: taskIds && taskIds.length ? taskIds : null,
                    firstTurnEnabled: (() => {
                      try {
                        const m = join(HOME, ".config/bridge-pg-v2/first-turn-admission/enabled");
                        const s = lstatSync(m);
                        return s.isFile() && s.uid === process.getuid() && (s.mode & 0o777) === 0o600;
                      } catch { return false; }
                    })(),
                    dryRun, log };
  let busy = false;
  let active = null;
  let disposed = false;
  let lastOkLog = 0;
  log("plugin loaded; dry_run=" + dryRun + "; tick_ms=" + tickMs
    + "; task_filter=" + (ctx.taskIds ? ctx.taskIds.length : "none"));
  const trigger = () => {
    if (disposed || busy) return;
    busy = true;
    active = runTick(ctx)
      .then((r) => {
        const now = Date.now();
        if (r && r.status === "ok" && now - lastOkLog >= HEARTBEAT_MS) {
          lastOkLog = now;
          log("tick_ok dispatched=" + r.dispatched + " held=" + r.held
              + " cleared=" + r.cleared + " state_json=ok");
        }
      })
      .catch(() => log("tick_error"))
      .finally(() => { busy = false; active = null; });
  };
  // Fast wakeup from an already-verified Git commit notification. The file
  // contains only identifiers/commit SHA, NEVER message body. A missed watch
  // event is harmless: periodic Git polling remains a recovery fallback.
  let observer = null;
  try {
    mkdirSync(STATE_DIR, {recursive:true, mode:0o700});
    observer = watch(STATE_DIR, { persistent:false }, (_event, name) => {
      if (String(name || "") === "p36-notice.json") trigger();
    });
  } catch {
    log("p36_wakeup_watch_unavailable");
  }
  const timer = setInterval(trigger, tickMs);
  if (typeof timer.unref === "function") timer.unref();
  return {
    dispose: async () => {
      disposed = true;
      clearInterval(timer);
      if (observer) observer.close();
      if (active) await active; // do not release lock halfway through prompt
      log("plugin disposed");
    },
  };
};
export default server;
