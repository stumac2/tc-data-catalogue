// Narrative search for the Data Atlas.
//
// Takes a sentence like "I want to know how exposed Semporna is to flooding"
// and answers with catalogue records, or with one question back when the ask
// is too vague to answer well.
//
// WHY THERE IS NO VECTOR DATABASE HERE. The catalogue is ~212 records. Title
// plus description for all of them is roughly 20k tokens, which fits in a
// single prompt with room to spare. Embeddings, chunking and retrieval exist
// to find twenty documents among two hundred thousand; that is not the
// problem this has. The whole catalogue goes in the system prompt, cached, and
// the model sees everything at once - which also means it can reason about
// what is NOT there, something a top-k retriever cannot do.
//
// The model never invents a record: it returns keys, and every key is checked
// against the catalogue before anything is sent back.

const ANTHROPIC_URL = "https://api.anthropic.com/v1/messages";
const MODEL = Deno.env.get("ASK_MODEL") || "claude-sonnet-5-5";
const MAX_TURNS = 8;           // a clarifying exchange, not a chat client
const MAX_CHARS = 2000;        // per user message
const DAILY_CAP = Number(Deno.env.get("ASK_DAILY_CAP") || "200");
const CATALOGUE_TTL_MS = 10 * 60 * 1000;

const ALLOWED_ORIGINS = (Deno.env.get("ASK_ALLOWED_ORIGINS") ||
  "https://stumac2.github.io,http://localhost:8000,http://127.0.0.1:8000")
  .split(",").map((s) => s.trim()).filter(Boolean);

function cors(origin: string | null) {
  const ok = origin && ALLOWED_ORIGINS.includes(origin);
  return {
    "Access-Control-Allow-Origin": ok ? origin! : ALLOWED_ORIGINS[0],
    // the browser sends the anon key too, so the preflight must admit it
    "Access-Control-Allow-Headers": "content-type, authorization, apikey, x-client-info",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Vary": "Origin",
  };
}

// ── catalogue ───────────────────────────────────────────────────────────────

type Rec = {
  key: string; title: string; description: string; theme: string | null;
  spatial_resolution: string | null; time_start: string | null;
  time_end: string | null; source_code: string | null;
  availability: string | null; catalogue_class: string | null;
};

let cache: { at: number; recs: Rec[] } | null = null;

async function catalogue(): Promise<Rec[]> {
  if (cache && Date.now() - cache.at < CATALOGUE_TTL_MS) return cache.recs;
  const url = Deno.env.get("SUPABASE_URL")!;
  const key = Deno.env.get("SUPABASE_ANON_KEY")!;
  const cols = "id,title,description,theme,spatial_resolution,time_start,time_end," +
               "source_code,availability,catalogue_class,portal_layer_id,external_key";
  const r = await fetch(
    `${url}/rest/v1/dataset?select=${cols}&status=eq.approved&limit=1000`,
    { headers: { apikey: key, Authorization: `Bearer ${key}` } },
  );
  if (!r.ok) throw new Error(`catalogue fetch failed: ${await r.text()}`);
  const rows = await r.json();
  const recs: Rec[] = rows.map((d: Record<string, unknown>) => ({
    key: String(d.external_key || d.portal_layer_id || d.id),
    title: String(d.title || ""),
    description: String(d.description || ""),
    theme: d.theme as string | null,
    spatial_resolution: d.spatial_resolution as string | null,
    time_start: d.time_start as string | null,
    time_end: d.time_end as string | null,
    source_code: d.source_code as string | null,
    availability: d.availability as string | null,
    catalogue_class: d.catalogue_class as string | null,
  }));
  cache = { at: Date.now(), recs };
  return recs;
}

function catalogueText(recs: Rec[]): string {
  return recs.map((r) => {
    const yr = r.time_start
      ? `${r.time_start.slice(0, 4)}${r.time_end && r.time_end.slice(0, 4) !== r.time_start.slice(0, 4) ? "-" + r.time_end.slice(0, 4) : ""}`
      : "no period stated";
    const bits = [
      r.spatial_resolution || "resolution not stated",
      yr,
      r.source_code || "source not stated",
      r.availability && r.availability !== "available" ? r.availability.toUpperCase() : null,
    ].filter(Boolean).join(" · ");
    return `<record key="${r.key}">\n${r.title}\n${bits}\n${r.description}\n</record>`;
  }).join("\n");
}

// ── rate limit ──────────────────────────────────────────────────────────────
// Per IP per day, counted in Postgres so it holds across edge isolates - an
// in-memory counter resets whenever a new isolate starts, which is often
// enough to be no protection at all. The IP is hashed, not stored.

async function overLimit(ip: string): Promise<boolean> {
  const url = Deno.env.get("SUPABASE_URL");
  const svc = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !svc) return false;                 // not configured: fail open, but log
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(ip + MODEL));
  const hash = Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
  try {
    const r = await fetch(`${url}/rest/v1/rpc/ask_bump`, {
      method: "POST",
      headers: { apikey: svc, Authorization: `Bearer ${svc}`, "Content-Type": "application/json" },
      body: JSON.stringify({ p_hash: hash }),
    });
    if (!r.ok) return false;
    const n = await r.json();
    return typeof n === "number" && n > DAILY_CAP;
  } catch { return false; }
}

// ── prompt ──────────────────────────────────────────────────────────────────

const SYSTEM_RULES = `
You help people find data in Think City's Data Atlas, a catalogue of datasets
about Malaysian places. People arrive describing what they want to KNOW, not
what dataset they want, and often do not know what exists.

Answer from the catalogue below and nothing else. You know only what these
records say.

Call the "respond" tool exactly once, with one of two modes.

"question" — ask ONE short question, when the answer genuinely depends on it.
Good reasons to ask: the place is unstated and the data is district-level; the
ask could mean two different things the catalogue treats differently (past
flood EVENTS versus modelled flood SUSCEPTIBILITY; housing CONDITION versus
housing STOCK); or they need a level of geography that only some sources reach.
Do not ask to be polite, and never ask twice. If you can give a decent answer
and note the ambiguity instead, do that.

"picks" — name up to five records, best first. For each, say in one or two
plain sentences what it would actually tell them about their question, and name
the real limitation if there is one: a record covering 76 of 160 districts, or
published at Bahagian rather than district level, is worth having AND worth
flagging. Prefer fewer, better picks over filling five slots.

Write for someone who is not a data specialist. No jargon unless the catalogue
uses it. Do not describe what you are doing, just answer.

If nothing in the catalogue fits, say so plainly in the summary, return no
picks, and if you can, say what kind of source would answer it. Saying "the
Atlas does not hold this" is a useful answer; inventing a near-miss is not.

Never invent a record or a key. Every key you return must be copied exactly
from a <record key="..."> below.
`.trim();

const TOOL = {
  name: "respond",
  description: "Answer the user, either with a clarifying question or with catalogue picks.",
  input_schema: {
    type: "object",
    properties: {
      mode: { type: "string", enum: ["question", "picks"] },
      question: { type: "string", description: "The single question to ask. Only when mode is question." },
      summary: { type: "string", description: "One or two sentences framing the answer. Only when mode is picks." },
      picks: {
        type: "array",
        maxItems: 5,
        items: {
          type: "object",
          properties: {
            key: { type: "string", description: "Exact key from a record tag." },
            why: { type: "string", description: "What this tells them, and its limitation if any." },
          },
          required: ["key", "why"],
        },
      },
    },
    required: ["mode"],
  },
};

// ── handler ─────────────────────────────────────────────────────────────────

Deno.serve(async (req) => {
  const origin = req.headers.get("origin");
  const h = { ...cors(origin), "Content-Type": "application/json" };

  if (req.method === "OPTIONS") return new Response(null, { headers: cors(origin) });
  if (req.method !== "POST") return new Response(JSON.stringify({ error: "POST only" }), { status: 405, headers: h });

  const apiKey = Deno.env.get("ANTHROPIC_API_KEY");
  if (!apiKey) {
    return new Response(JSON.stringify({ error: "ANTHROPIC_API_KEY is not set on this function." }),
      { status: 500, headers: h });
  }

  let body: { messages?: { role: string; content: string }[] };
  try { body = await req.json(); } catch {
    return new Response(JSON.stringify({ error: "bad json" }), { status: 400, headers: h });
  }

  const msgs = (body.messages || [])
    .filter((m) => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
    .slice(-MAX_TURNS)
    .map((m) => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) }));

  if (!msgs.length || msgs[msgs.length - 1].role !== "user") {
    return new Response(JSON.stringify({ error: "last message must be from the user" }),
      { status: 400, headers: h });
  }

  const ip = req.headers.get("x-forwarded-for")?.split(",")[0].trim() || "unknown";
  if (await overLimit(ip)) {
    return new Response(JSON.stringify({
      error: "limit",
      summary: "This has hit its daily question limit. The keyword search above still works, and the limit resets tomorrow.",
    }), { status: 429, headers: h });
  }

  let recs: Rec[];
  try { recs = await catalogue(); } catch (e) {
    return new Response(JSON.stringify({ error: String(e) }), { status: 502, headers: h });
  }

  const payload = {
    model: MODEL,
    max_tokens: 1200,
    system: [
      { type: "text", text: SYSTEM_RULES },
      {
        type: "text",
        text: `Here is the entire catalogue, ${recs.length} records.\n\n${catalogueText(recs)}`,
        cache_control: { type: "ephemeral" },     // the catalogue is identical every call
      },
    ],
    tools: [TOOL],
    tool_choice: { type: "tool", name: "respond" },
    messages: msgs,
  };

  const r = await fetch(ANTHROPIC_URL, {
    method: "POST",
    headers: {
      "x-api-key": apiKey,
      "anthropic-version": "2023-06-01",
      "content-type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!r.ok) {
    return new Response(JSON.stringify({ error: `model call failed (${r.status})` }),
      { status: 502, headers: h });
  }

  const data = await r.json();
  const use = (data.content || []).find((c: Record<string, unknown>) => c.type === "tool_use");
  if (!use) {
    return new Response(JSON.stringify({ error: "no structured answer" }), { status: 502, headers: h });
  }

  const out = use.input as {
    mode: string; question?: string; summary?: string;
    picks?: { key: string; why: string }[];
  };

  if (out.mode === "question" && out.question) {
    return new Response(JSON.stringify({ mode: "question", question: out.question }), { headers: h });
  }

  // Every key is checked against the real catalogue. A key the model invented
  // is dropped here rather than rendered as a dataset that does not exist.
  const byKey = new Map(recs.map((x) => [x.key, x]));
  const picks = (out.picks || [])
    .filter((p) => p && byKey.has(p.key))
    .map((p) => ({ key: p.key, why: String(p.why || "") }));
  const dropped = (out.picks || []).length - picks.length;

  return new Response(JSON.stringify({
    mode: "picks",
    summary: out.summary || "",
    picks,
    dropped,                      // surfaced so the UI can be honest if this ever fires
    catalogue_size: recs.length,
  }), { headers: h });
});
