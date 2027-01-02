// Needs a Postgres it may empty: TEST_DATABASE_URL=postgres://... npm test. Without one the tests are skipped.
// Never the site's own database: every test starts by emptying the tables.
const test = require("node:test");
const assert = require("node:assert");
process.env.DATABASE_URL = process.env.TEST_DATABASE_URL || "";
process.env.OWNER_KEY = "owner-key-for-tests";
process.env.RATER_KEY = "rater-key-for-tests";
const rpc = require("./api/rpc.js");

const call = async (body, key = "rater-key-for-tests", method = "POST") => {
  const out = {};
  await rpc({ method, body, headers: key ? { authorization: "Bearer " + key } : {} },
    { status(code) { out.status = code; return this; }, json(data) { out.data = data; } });
  return out;
};
const person = (n) => "rater-" + String(n).padStart(12, "0");
const send = (rallies, youtube = "aaaaaaaaaaa") => call({ do: "send", youtube, rallies }, "owner-key-for-tests");
const next = async (n) => (await call({ do: "next", rater: person(n) })).data.rally;
const answers = async (youtube = "aaaaaaaaaaa") => (await call({ do: "answers", youtube }, "owner-key-for-tests")).data.answers;
const skip = !process.env.TEST_DATABASE_URL && "no TEST_DATABASE_URL";

test.beforeEach(async () => {
  if (skip) return;
  await call({ do: "next", rater: person(0) });  // makes the tables the first time
  await rpc.pool.query("truncate answer, rally, match restart identity");
});
test.after(() => rpc.pool.end());

test("a wrong or missing key gets nothing, and a rater's key can't send a match or read the answers", { skip }, async () => {
  assert.equal((await call({ do: "next", rater: person(1) }, "")).status, 401);
  assert.equal((await call({ do: "next", rater: person(1) }, "guess")).status, 401);
  assert.equal((await call({ do: "send", youtube: "aaaaaaaaaaa", rallies: [[1, 9]] })).status, 401);
  assert.equal((await call({ do: "answers", youtube: "aaaaaaaaaaa" })).status, 401);
  assert.equal((await call({ do: "matches" })).status, 401);
  assert.equal((await call({ do: "hide", youtube: "aaaaaaaaaaa" })).status, 401);
  for (const owners of ["send", "answers", "matches", "hide"]) assert.equal((await call({ do: [owners], youtube: "aaaaaaaaaaa", rallies: [[1, 9]] })).status, 400, owners);  // not by wrapping the name either
  assert.equal((await call({ do: "next", rater: person(1) }, "rater-key-for-tests", "GET")).status, 405);
});

test("nobody is handed the same rally twice, and sending again adds only the new ones", { skip }, async () => {
  assert.deepEqual((await send([[10, 20], [30, 45]])).data, { added: 2 });
  assert.deepEqual((await send([[10.04, 20], [50, 60]])).data, { added: 1 });  // a start a hair off is the same rally
  const got = [await next(1), await next(1), await next(1)].map((rally) => rally.id);
  assert.equal(new Set(got).size, 3);
  assert.equal(await next(1), null);
});

test("an answer is only taken for a rally that person was handed, and can be taken back", { skip }, async () => {
  await send([[10, 20]]);
  assert.equal((await call({ do: "answer", rater: person(1), rally: 1, ends: "good" })).status, 400);
  const rally = await next(1);
  assert.equal((await call({ do: "answer", rater: person(1), rally: rally.id, starts: "good", ends: "late", highlight: true })).status, 200);
  assert.deepEqual(await answers(), [{ start: 10, end: 20, rater: person(1), starts: "good", ends: "late", not_rally: false, two_serves: false, highlight: true, blooper: false, disagreed: false, at: (await answers())[0].at }]);
  assert.ok(Date.now() - (await answers())[0].at < 60000, "when it was answered");
  assert.deepEqual(await answers("bbbbbbbbbbb"), []);
  assert.deepEqual((await call({ do: "matches" }, "owner-key-for-tests")).data, { matches: [{ youtube: "aaaaaaaaaaa", gone: false, rallies: 1, answers: 1 }] });
  assert.equal((await call({ do: "next", rater: person(1) })).data.rated, 1);
  await call({ do: "answer", rater: person(1), rally: rally.id });
  assert.deepEqual(await answers(), []);
});

test("the rally with the fewest answers comes first", { skip }, async () => {
  await send([[10, 20], [30, 45], [50, 60]]);
  for (const n of [1, 2]) for (let i = 0; i < 2; i++) {  // two people answer two rallies each: one rally is left with fewer
    const rally = await next(n);
    await call({ do: "answer", rater: person(n), rally: rally.id, ends: "good" });
  }
  const { rows } = await rpc.pool.query("select r.id from rally r left join answer a on a.rally = r.id and a.ends is not null group by r.id order by count(a.rally), r.id");
  const fewest = (await rpc.pool.query("select count(*)::int n from answer where rally = $1 and ends is not null", [rows[0].id])).rows[0].n;
  for (const n of [3, 4, 5, 6]) {
    const got = (await rpc.pool.query("select count(*)::int n from answer where rally = $1 and ends is not null", [(await next(n)).id])).rows[0].n;
    assert.equal(got, fewest);
  }
});

test("the match with the fewest answers comes first, but not the same match twice running", { skip }, async () => {
  const [a, b, c] = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"];
  for (const match of [a, b, c]) await send([[10, 20], [30, 40], [50, 60], [70, 80]], match);
  const give = async (n, times) => { const from = []; for (let i = 0; i < times; i++) { const rally = await next(n); from.push(rally.youtube); await call({ do: "answer", rater: person(n), rally: rally.id, ends: "good" }); } return from; };
  const first = await give(1, 6);
  assert.deepEqual([a, b, c].map((match) => first.filter((one) => one === match).length), [2, 2, 2]);  // kept level
  first.forEach((match, at) => assert.notEqual(match, first[at + 1]));  // never twice running
  await call({ do: "hide", youtube: c }, "owner-key-for-tests");
  const behind = (await give(2, 1))[0];  // someone new: a and b are level, so either
  const other = behind === a ? b : a;
  assert.deepEqual(await give(3, 1), [other]);  // the one now behind
});

test("now and then a rally someone else answered comes first, and otherwise the ones nobody has", { skip }, async (t) => {
  await send([[10, 20], [30, 45], [50, 60], [70, 80]]);
  const first = await next(1);
  await call({ do: "answer", rater: person(1), rally: first.id, ends: "good" });
  const roll = t.mock.method(Math, "random", () => 0.99);
  assert.notEqual((await next(2)).id, first.id);
  roll.mock.mockImplementation(() => 0.01);
  assert.equal((await next(3)).id, first.id);
  assert.ok(await next(1), "with nothing answered by others left for them, they still get an unrated one");
});

test("a match taken off the site isn't handed out, keeps its answers, and comes back when sent again", { skip }, async () => {
  await send([[10, 20], [30, 40]]);
  await call({ do: "answer", rater: person(1), rally: (await next(1)).id, ends: "good" });
  assert.equal((await call({ do: "hide", youtube: "bbbbbbbbbbb" }, "owner-key-for-tests")).status, 400);
  assert.deepEqual((await call({ do: "hide", youtube: "aaaaaaaaaaa" }, "owner-key-for-tests")).data, { hidden: true });
  assert.equal(await next(2), null);
  assert.equal((await answers()).length, 1);
  assert.equal((await call({ do: "matches" }, "owner-key-for-tests")).data.matches[0].gone, true);
  await send([[10, 20]]);
  assert.ok(await next(2));
});

test("two answers are enough, and being handed a rally without answering isn't one", { skip }, async () => {
  await send([[10, 20]]);
  for (const n of [1, 2, 3, 4]) assert.ok(await next(n), "looked at by " + (n - 1));  // four people see it and say nothing
  await call({ do: "answer", rater: person(1), rally: 1, ends: "good" });
  assert.ok(await next(5), "one answer isn't enough");
  await call({ do: "answer", rater: person(2), rally: 1, ends: "good", highlight: true });  // agreed: taste doesn't count
  assert.equal(await next(6), null);
  assert.deepEqual((await answers()).map((answer) => answer.disagreed), [false, false]);
});

test("a rally two people disagree on goes to a third and is marked", { skip }, async () => {
  await send([[10, 20]]);
  for (const n of [1, 2, 3, 4]) await next(n);
  await call({ do: "answer", rater: person(1), rally: 1, ends: "good" });
  await call({ do: "answer", rater: person(2), rally: 1, ends: "late" });
  assert.ok(await next(5), "a third look");
  await call({ do: "answer", rater: person(3), rally: 1, ends: "late" });
  assert.equal(await next(6), null, "never a fourth");
  assert.deepEqual((await answers()).map((answer) => answer.disagreed), [true, true, true]);
});

test("the more people disagree, the more often an answered rally comes first", { skip }, async (t) => {
  await send([[10, 20], [30, 45], [50, 60], [70, 80], [90, 99]]);  // one stays unanswered to the end
  t.mock.method(Math, "random", () => 0.2);  // not under 1 in 20, under 1 in 4
  const once = await next(1);
  await call({ do: "answer", rater: person(1), rally: once.id, ends: "good" });
  await rpc.pool.query("insert into answer (rally, rater) values ($1, $2)", [once.id, person(6)]);  // handed it and said nothing: that isn't disagreeing
  await rpc.pool.query("update answer set not_rally = true where rally = $1 and rater = $2", [once.id, person(1)]);
  const fresh = await next(2);
  assert.notEqual(fresh.id, once.id, "nobody has disagreed yet");
  const other = await next(1);
  await call({ do: "answer", rater: person(1), rally: other.id, ends: "good" });
  await call({ do: "answer", rater: person(2), rally: fresh.id, ends: "good" });
  const { rows: [split] } = await rpc.pool.query("select id from rally where id not in ($1, $2, $3) limit 1", [once.id, fresh.id, other.id]);
  for (const [n, ends] of [[3, "good"], [4, "late"]]) await rpc.pool.query("insert into answer (rally, rater, ends) values ($1, $2, $3)", [split.id, person(n), ends]);  // two people who don't agree
  assert.equal((await next(5)).id, split.id, "and the rally they split on is the first to be checked");
});

test("a video is hidden only when YouTube says it's gone, and sending it again gives it another go", { skip }, async (t) => {
  await send([[10, 20], [30, 40]]);
  const says = (status) => t.mock.method(globalThis, "fetch", async (url) => { assert.match(String(url), /youtube\.com\/oembed.*aaaaaaaaaaa/); return { status }; });
  says(200);
  assert.deepEqual((await call({ do: "broken", rater: person(1), rally: (await next(1)).id })).data, { gone: false });
  assert.ok(await next(2), "YouTube says it plays: still handed out");
  t.mock.method(globalThis, "fetch", async () => { throw new Error("no connection"); });
  assert.deepEqual((await call({ do: "broken", rater: person(1), rally: 1 })).data, { gone: false });
  says(401);
  assert.deepEqual((await call({ do: "broken", rater: person(1), rally: 1 })).data, { gone: true });
  assert.equal(await next(3), null);
  await send([[10, 20]]);
  assert.ok(await next(3));
});

test("what isn't a rater, an answer or a rally time is turned away", { skip }, async () => {
  await send([[10, 20]]);
  await next(1);
  const bad = [{ do: "next", rater: "x" }, { do: "next" }, { do: "constructor", rater: person(1) }, { rater: person(1) }, null,
    { do: "answer", rater: person(1), rally: 1, starts: "perfect" }, { do: "answer", rater: person(1), rally: "1; drop table rally" },
    { do: "answer", rater: person(1), rally: 999 }, { do: "answer", rater: person(1), rally: 1e12 }, { do: "broken", rater: person(1) }];
  for (const body of bad) assert.equal((await call(body)).status, 400, JSON.stringify(body));
  for (const [youtube, rallies] of [["short", [[1, 2]]], ["aaaaaaaaaaa", []], ["aaaaaaaaaaa", [[5, 2]]], ["aaaaaaaaaaa", [[1, "2"]]], ["aaaaaaaaaaa", [[-1, 2]]], ["aaaaaaaaaaa", "x"]])
    assert.equal((await send(rallies, youtube)).status, 400, youtube + JSON.stringify(rallies));
  assert.equal((await call({ do: "answers", youtube: "nope" }, "owner-key-for-tests")).status, 400);
});
