// Replay the fixed cache workload from scratch for every prefix.
// Inputs, policy code and observations are local to Node.
const enabled = ["clear", "read:A", "read:B", "read:C"];

function read(cache, key, refresh) {
  const hit = cache.has(key);
  let victim = null;
  if (hit) {
    if (refresh) {
      const value = cache.get(key);
      cache.delete(key);
      cache.set(key, value);
    }
  } else {
    if (cache.size === 2) {
      victim = cache.keys().next().value;
      cache.delete(victim);
    }
    cache.set(key, key);
  }
  return { hit, victim };
}

// Rank all distinct reads since clear by their most recent input position.
function recent(times) {
  return Object.keys(times).sort((a, b) => times[b] - times[a]).slice(0, 2);
}

function replay(path, refresh) {
  const cache = new Map();
  let times = {};
  let event = null;
  let steps = [];
  for (const [index, action] of path.entries()) {
    if (action === "clear") {
      cache.clear();
      times = {};
      event = null;
      steps = ["clear"];
      continue;
    }
    const key = action.slice(5);
    const before = recent(times);
    const expected = before.length === 2 && !before.includes(key) ? before[1] : null;
    times[key] = index;
    event = { ...read(cache, key, refresh), expected };
    steps = [];
    if (event.victim === expected) steps.push("correct_victim");
    if (expected !== null) steps.push("evict");
    if (event.hit) steps.push("hit");
  }

  const members = recent(times);
  const order = Array.from(cache.keys());
  const ages = Object.fromEntries(members.map((key, rank) => [key, rank]));
  const states = [];
  if (cache.size <= 2) states.push("bounded");
  if (!cache.size) states.push("empty");
  if (cache.size === members.length && members.every(key => cache.has(key))) {
    states.push("members_match");
  }
  return { path, enabled, event, key: { order, ages }, states, steps };
}

const paths = [[]];
for (const path of paths) {
  if (path.length < 5) {
    for (const action of enabled) paths.push([...path, action]);
  }
}
process.stdout.write(JSON.stringify({
  node: process.version,
  lru: paths.map(path => replay(path, true)),
  fifo: paths.map(path => replay(path, false)),
}));
