// The whole back end of CourtClips Review: one address, and "do" says what's wanted.
// Rules: docs/spec/review.md, "The website".
const { Pool } = require("pg");
const { createHash, timingSafeEqual } = require("node:crypto");

const pool = new Pool({ connectionString: process.env.DATABASE_URL, max: 3 });
pool.on("error", (error) => console.error(error));  // a dropped idle connection mustn't take the function down
const ENOUGH = 2, MOST = 3;  // answers a rally gets before it stops being handed out; up to MOST when they don't agree
// How often someone is handed a rally that already has an answer, to see whether people agree: 1 in 20 while they do,
// rising to 1 in 4 as the share of twice-answered rallies whose two answers differ nears half
const AGAIN = "least(0.25, 0.05 + 0.4 * (select share from differ))";
const SEEN = 30;   // people a rally is shown to at most, so made-up raters can't fill the tables

const TABLES = `
  create table if not exists match (id serial primary key, youtube text unique not null, sent timestamptz not null default now());
  create table if not exists rally (id serial primary key, match int not null references match on delete cascade,
    t0 double precision not null, t1 double precision not null, unique (match, t0, t1));
  create table if not exists answer (rally int not null references rally on delete cascade, rater text not null,
    starts text, ends text, not_rally boolean not null default false, two_serves boolean not null default false,
    highlight boolean not null default false, blooper boolean not null default false,
    at timestamptz not null default now(), primary key (rally, rater));
  create index if not exists answer_rater on answer (rater);
  alter table match add column if not exists gone boolean not null default false;
  drop table if exists broken;`;
let ready;

// Being handed a rally makes a blank row: it keeps the rally from coming back to that person, and isn't an answer
const SAID = "(starts is not null or ends is not null or not_rally or two_serves or highlight or blooper)";
// For each rally: answers given, people it was handed to, and whether the answers differ on anything but taste
const COUNTS = `select rally, count(*) filter (where ${SAID}) said, count(*) seen,
  coalesce(min(starts) <> max(starts), false) or coalesce(min(ends) <> max(ends), false)
  or coalesce(bool_or(not_rally) filter (where ${SAID}) <> bool_and(not_rally) filter (where ${SAID}), false)
  or coalesce(bool_or(two_serves) filter (where ${SAID}) <> bool_and(two_serves) filter (where ${SAID}), false) split
  from answer group by rally`;

const digest = (text) => createHash("sha256").update(String(text)).digest();
const holds = (given, key) => !!key && timingSafeEqual(digest(given), digest(key));
class Refused extends Error { constructor(status, message) { super(message); this.status = status; } }
const need = (ok, message) => { if (!ok) throw new Refused(400, message); };
const whole = (n) => Number.isInteger(n) && n > 0 && n < 2 ** 31;
const rater = (body) => { need(/^[A-Za-z0-9-]{16,40}$/.test(body.rater || ""), "Who is rating?"); return body.rater; };

const does = {
  // Hands out a rally this person hasn't had, from those with the fewest answers, and notes that they've had it.
  // Now and then one that somebody else has answered comes first instead
  async next(body) {
    const who = rater(body);
    const { rows } = await pool.query(`
      with c as (${COUNTS}),
      differ as (select coalesce(avg(split::int), 0) share from c where said >= ${ENOUGH}),
      per as (select r.match, sum(c.said) said from rally r join c on c.rally = r.id group by r.match),  -- answers a match has
      last as (select r.match from answer a join rally r on r.id = a.rally where a.rater = $1 order by a.at desc limit 1),
      pick as (
        select r.id, m.youtube, r.t0 as start, r.t1 as "end"
        from rally r join match m on m.id = r.match
        left join c on c.rally = r.id left join per on per.match = r.match
        where not m.gone and (coalesce(c.said, 0) < $2 or c.split and c.said < ${MOST}) and coalesce(c.seen, 0) < $3
          and not exists (select 1 from answer a where a.rally = r.id and a.rater = $1)
        order by ($4 < ${AGAIN} and coalesce(c.said, 0) = 0), coalesce(c.split, false) desc, coalesce(c.said, 0),  -- a check goes first to a rally people split on
          r.match = (select match from last), coalesce(per.said, 0),  -- then another match than this person's last, and the one with the fewest answers
          random() limit 1),
      had as (insert into answer (rally, rater) select id, $1 from pick on conflict do nothing)
      select * from pick`, [who, ENOUGH, SEEN, Math.random()]);
    const rated = await pool.query(`select count(*)::int n from answer where rater = $1 and ${SAID}`, [who]);
    return { rally: rows[0] || null, rated: rated.rows[0].n };
  },

  // Only for a rally this person was handed
  async answer(body) {
    const who = rater(body), part = (v) => (v == null ? null : v);
    need(whole(body.rally), "Which rally?");
    for (const key of ["starts", "ends"]) need([undefined, null, "good", "early", "late"].includes(body[key]), "That isn't one of the answers.");
    const ticks = ["not_rally", "two_serves", "highlight", "blooper"].map((key) => body[key] === true);
    const { rowCount } = await pool.query(`
      update answer set starts = $3, ends = $4, not_rally = $5, two_serves = $6, highlight = $7, blooper = $8, at = now()
      where rally = $1 and rater = $2`, [body.rally, who, part(body.starts), part(body.ends), ...ticks]);
    need(rowCount, "That rally isn't yours to rate.");
    return {};
  },

  // The video wouldn't play for someone. YouTube is asked, not believed on their word: a blocker or a bad connection
  // looks the same from a phone. Gone, private or not allowed on other sites, and nobody is handed that match again
  async broken(body) {
    rater(body);
    need(whole(body.rally), "Which rally?");
    const { rows } = await pool.query("select m.id, m.youtube from rally r join match m on m.id = r.match where r.id = $1", [body.rally]);
    need(rows.length, "That rally isn't here any more.");
    const asked = await fetch(`https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=${rows[0].youtube}`,
      { signal: AbortSignal.timeout(5000) }).catch(() => null);
    const gone = !!asked && [400, 401, 403, 404].includes(asked.status);
    if (gone) await pool.query("update match set gone = true where id = $1", [rows[0].id]);
    return { gone };
  },

  // From the app: a match's video and the rallies found in it. Sending again adds the new ones, keeps the old,
  // and gives a video that had gone another go
  async send(body) {
    need(/^[A-Za-z0-9_-]{11}$/.test(body.youtube || ""), "That isn't a YouTube video.");
    const list = body.rallies;
    need(Array.isArray(list) && list.length && list.length <= 2000, "No rallies to send.");
    need(list.every((r) => Array.isArray(r) && r.length === 2 && r.every(Number.isFinite) && r[0] >= 0 && r[0] < r[1] && r[1] <= 86400), "Those aren't rally times.");
    const tenth = (i) => list.map((r) => Math.round(r[i] * 10) / 10);  // as the app keeps its own answers: a start that moved a hair is the same rally
    const match = await pool.query("insert into match (youtube) values ($1) on conflict (youtube) do update set sent = now(), gone = false returning id", [body.youtube]);
    const added = await pool.query("insert into rally (match, t0, t1) select $1, * from unnest($2::float8[], $3::float8[]) on conflict do nothing",
      [match.rows[0].id, tenth(0), tenth(1)]);
    return { added: added.rowCount };
  },

  // For the app: the matches here, and how far along each is
  async matches() {
    const { rows } = await pool.query(`
      select m.youtube, m.gone, count(distinct r.id)::int rallies, count(a.rally) filter (where ${SAID})::int answers
      from match m left join rally r on r.match = m.id left join answer a on a.rally = r.id group by m.id order by m.sent`);
    return { matches: rows };
  },

  // For the app: takes a match off the site. Nobody is handed it again, its answers are kept, and sending it again puts it back
  async hide(body) {
    need(/^[A-Za-z0-9_-]{11}$/.test(body.youtube || ""), "That isn't a YouTube video.");
    const { rowCount } = await pool.query("update match set gone = true where youtube = $1", [body.youtube]);
    need(rowCount, "That match isn't on the site.");
    return { hidden: true };
  },

  // For the app: everything people have said about one match, by rally times
  async answers(body) {
    need(/^[A-Za-z0-9_-]{11}$/.test(body.youtube || ""), "That isn't a YouTube video.");
    const { rows } = await pool.query(`
      select r.t0 as start, r.t1 as "end", a.rater, a.starts, a.ends, a.not_rally, a.two_serves, a.highlight, a.blooper, c.split as disagreed, a.at
      from answer a join rally r on r.id = a.rally join match m on m.id = r.match join (${COUNTS}) c on c.rally = a.rally where m.youtube = $1 and ${SAID.replace(/\b(starts|ends|not_rally|two_serves|highlight|blooper)\b/g, "a.$1")} order by r.t0, a.at`, [body.youtube]);
    return { answers: rows };
  },
};
const OWNERS = ["send", "answers", "matches", "hide"];

module.exports = async (req, res) => {
  try {
    if (req.method !== "POST") throw new Refused(405, "Post only.");
    const body = req.body;
    // A string and nothing else: ["send"] would name the same action and slip past the owners' check below
    need(body && typeof body === "object" && typeof body.do === "string" && Object.hasOwn(does, body.do), "Nothing to do.");
    const given = (req.headers.authorization || "").replace(/^Bearer /, "");
    const owner = holds(given, process.env.OWNER_KEY);
    if (!owner && (OWNERS.includes(body.do) || !holds(given, process.env.RATER_KEY))) throw new Refused(401, "This link doesn't work. Ask whoever invited you for a new one.");
    await (ready ||= pool.query(TABLES).catch((error) => { ready = null; throw error; }));
    res.status(200).json(await does[body.do](body));
  } catch (error) {
    if (!(error instanceof Refused)) console.error(error);  // never the key: only the error
    res.status(error.status || 500).json({ error: error instanceof Refused ? error.message : "Something went wrong on the site." });
  }
};
module.exports.pool = pool;
