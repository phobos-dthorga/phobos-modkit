// RULES-BEGIN: the line's rules, as docs/session-coordination.md states them. The tool's own code is held to these answers.
const PASSED_LIMIT = 3;

/** Compares versions such as 0.1015.0. */
function older(a, b) {
  const x = a.split(".").map(Number), y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] < y[i];
  return false;
}
/** What an entry waits for: a version ("framework 0.1015.0") once main holds it or a newer one, or a session once its run has passed. */
function isMet(wait, world) {
  if (world.passed.includes(wait)) return true;
  const [product, version] = wait.split(" ");
  const held = world.landed[product];
  return Boolean(version && /^\d/.test(version) && held && !older(held, version));
}
const unmet = (entry, world) => entry.after.filter((wait) => !isMet(wait, world));
/** The entry that will bring what is waited for, or nothing: a newer version of the same product brings it too (30 Dec 2026). */
const bringer = (wait, line) => {
  const named = line.find((e) => e.who === wait);
  if (named) return named;
  const [product, version] = wait.split(" ");
  if (!version || !/^\d/.test(version)) return undefined;
  let best;
  for (const e of line)
    for (const v of e.lands ?? []) {
      const [brought, at] = v.split(" ");
      if (brought === product && !older(at, version) && (!best || older(at, best.at))) best = { e, at };
    }
  return best?.e;
};

/** How many in the line wait for this one, straight or through others. */
function waitersOn(entry, line, world) {
  const seen = new Set();
  const visit = (one) => {
    for (const other of line)
      if (other !== one && !seen.has(other.who) && unmet(other, world).some((w) => bringer(w, line) === one)) {
        seen.add(other.who);
        visit(other);
      }
  };
  visit(entry);
  seen.delete(entry.who);
  return seen.size;
}
/** The ring this entry would close, as names, or null. */
function ringOf(entry, line, world) {
  const all = [...line.filter((e) => e.who !== entry.who), entry];
  const walk = (one, path) => {
    for (const wait of unmet(one, world)) {
      const next = bringer(wait, all.filter((e) => e !== one || e.who === wait));      // its own newer version is not what it waits for
      if (!next) continue;
      if (next === entry) return [...path, entry.who];
      if (path.includes(next.who)) continue;
      const found = walk(next, [...path, next.who]);
      if (found) return found;
    }
    return null;
  };
  return walk(entry, [entry.who]);
}
/** Who goes next, and why; null when nobody can. */
function pick(line, world) {
  const free = line.filter((e) => e.alive !== false && unmet(e, world).length === 0);
  if (!free.length) return null;
  const first = (list) => list.reduce((a, b) => (b.joined < a.joined ? b : a));
  const marked = free.filter((e) => e.marked);
  if (marked.length) return { entry: first(marked), why: "you put it next" };
  const patient = free.filter((e) => e.passedBy >= PASSED_LIMIT);
  if (patient.length) return { entry: first(patient), why: `passed ${PASSED_LIMIT} times, so it goes first` };
  const lowerWaits = (e) => (e.lands ?? []).some((v) => {
    const [product, version] = v.split(" ");
    return free.some((o) => o !== e && (o.lands ?? []).some((w) => w.split(" ")[0] === product && older(w.split(" ")[1], version)));
  });
  const inNumber = free.filter((e) => !lowerWaits(e));
  const left = inNumber.length ? inNumber : free;
  const counts = new Map(left.map((e) => [e, waitersOn(e, line, world)]));
  const most = Math.max(...counts.values());
  const best = first(left.filter((e) => counts.get(e) === most));
  const longest = first(free);
  const why = best === longest && most === 0 ? "the longest wait of those left"
    : most > 0 && left.length > 1 ? `${most} ${most === 1 ? "other waits" : "others wait"} for it`
    : longest !== best && lowerWaits(longest) ? "its version number comes first" : "the longest wait of those left";
  return { entry: best, why };
}
/** Takes the next one out of the line, counting whom it passed. */
function takeNext(line, world) {
  const chosen = pick(line, world);
  if (!chosen) return null;
  for (const e of line)
    if (e !== chosen.entry && e.joined < chosen.entry.joined && unmet(e, world).length === 0) e.passedBy = (e.passedBy ?? 0) + 1;
  line.splice(line.indexOf(chosen.entry), 1);
  return chosen;
}
/** What a pass changes for the others. */
function markPassed(entry, world) {
  world.passed.push(entry.who);
  for (const v of entry.lands ?? []) {
    const [product, version] = v.split(" ");
    if (!world.landed[product] || older(world.landed[product], version)) world.landed[product] = version;
  }
}
/** The whole line in the order it will go if every check passes, then those that cannot go yet. */
function forecast(line, world, running) {
  const w = { passed: [...world.passed], landed: { ...world.landed } };
  const rest = line.map((e) => ({ ...e, own: e }));
  const out = [];
  if (running) markPassed(running, w);
  for (let next; (next = takeNext(rest, w)); ) {
    out.push({ entry: next.entry.own, why: next.why });
    markPassed(next.entry, w);
  }
  // One that others wait for stands above them, so what holds everybody up is read first.
  rest.sort((a, b) => waitersOn(b, rest, w) - waitersOn(a, rest, w) || a.joined - b.joined);
  for (const e of rest) out.push({ entry: e.own, why: e.alive === false ? "its session is not running: its place is kept" : `waits for ${unmet(e, w)[0]}`, stuck: true });
  return out;
}
// RULES-END
