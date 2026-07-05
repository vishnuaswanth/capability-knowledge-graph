# Project: Capability Knowledge Graph — Team Requirement Matcher

## What this is

An internal tool for teams to describe a problem or requirement in plain
language and get matched against past projects the org has already built,
based on underlying *capability* overlap — not text/keyword similarity.
Example: "we need to fetch data from a vendor's website" should match a
past project that used Playwright for browser-based scraping, even though
neither phrase shares a word with the other.

Once a match is found, the tool surfaces the point of contact (POC) who
owns that past project, with supporting evidence (which capability/tool
overlapped, and why), plus optional follow-ups: show that person's
portfolio of past work, or their team's delivery dashboard.

## Who uses it

Internal team members with a new requirement or problem, who want to know
"has someone already solved something like this, and who do I talk to?"
Conversation needs to resolve in minutes, not require the user to already
know technical vocabulary (they may not know if their target is scrapable,
what tools apply, etc. — the assistant should help them figure that out).

## Core design principle: two-stage LLM + graph, not "dump graph in prompt"

This is the single most important architectural decision in the codebase.
Feeding the entire knowledge graph into the LLM's context on every query
works for a demo (a handful of projects) and breaks down at real scale —
cost and latency grow with graph size, and it eventually hits context
limits. Instead:

```
requirement text (free-form, from the user)
      |
      v
STAGE 1 — Capability resolution
  LLM sees ONLY the fixed capability taxonomy (schema/capabilities.json,
  currently 12 nodes). Cost is constant regardless of graph size.
  Output: resolved capability id(s), or a clarifying question if the
  requirement is ambiguous (e.g. web vs desktop app, API access unknown,
  auth required unknown).
      |
      v
Graph lookup (NO LLM call)
  Indexed capability -> project lookup in the graph store. Cost depends on
  how many projects match, not on total graph size.
      |
      v
STAGE 2 — Ranking + reasoning
  LLM sees ONLY the narrowed candidate set returned by the lookup (capped,
  e.g. top 10-20 projects). Produces a score + plain-language reasoning
  per candidate. Cost is bounded, independent of graph size.
      |
      v
Ranked matches with score, reasoning, and POC
```

This was benchmarked in `build_and_test.py`: at 10,000 synthetic projects,
the naive "whole graph in prompt" approach needs ~795K tokens per query;
the two-stage approach stays flat at ~1,700 tokens. Any change to the
matching logic should preserve this property — don't reintroduce
whole-graph-in-context anywhere in the pipeline.

## Current state of the codebase

Everything below is built and has been run end-to-end successfully.

```
kg_mvp/
  CLAUDE.md                          - this file
  README.md                          - detailed docs on the Python pipeline
  schema/capabilities.json           - fixed capability taxonomy (hand-curated, 12 nodes)
  synthetic_data.py                  - generates realistic synthetic project records
  graph_store.py                     - NetworkX-based graph with indexed capability lookup
  match_engine.py                    - two-stage LLM matching (Stage 1 + Stage 2 above)
  build_and_test.py                  - end-to-end run + scalability benchmark
  graph_snapshot.json                - saved output of a sample graph build
  prototypes/
    01_scripted_logic_demo.html      - UX-proving demo, hardcoded matching logic
    02_live_llm_demo.html            - LLM+graph-proving demo, naive whole-graph-in-prompt
```

Also included, in `prototypes/`, are two standalone HTML files — browser-only
demos, not part of the Python pipeline, built earlier to validate UX and
prove the "real LLM call" concept before this codebase existed. Open either
directly in a browser (no build step). Note: both call
`https://api.anthropic.com/v1/messages` with no API key attached — that
only resolves inside a Claude.ai artifact context, which authenticates the
call transparently. Opened as a plain local file, the live-LLM one will
fail its fetch call; that's expected, not a bug to fix here.

- `prototypes/01_scripted_logic_demo.html` — hardcoded if/else matching
  logic against a mock dataset. Proved the UX and conversational flow
  (clarifying questions, match card with evidence, POC follow-up actions)
  before any real graph or LLM matching existed.
- `prototypes/02_live_llm_demo.html` — real LLM call, but stuffs the whole
  graph into a single prompt as JSON context. Proved LLM+graph reasoning
  works end-to-end (dynamic clarification, grounded matching, visible
  reasoning) but is the "naive" approach the Python pipeline in this repo
  replaces with the bounded two-stage design above. Keep this around as a
  reference for what "ungrounded scale" looks like, not as code to extend.

### Data model (the shape every project record must have)

```python
{
  "id": "p1",
  "name": "Vendor Portal Extractor",
  "caps": ["web-scraping-browser", "auth-handling"],   # capability ids from taxonomy
  "tools": ["Playwright", "Python"],
  "poc": {"name": "Priya Nair", "team": "Data Automation"},
  "outcome": "Cut manual entry from 40 hrs/month to under 2",
  "year": 2025,
  "source_type": "synthetic"   # or "transcript" / "manual" once real ingestion exists
}
```

Graph node types: `capability`, `project`, `person`. Edge types:
`DEMONSTRATES` (project -> capability), `OWNED_BY` (project -> person).

### Key interfaces to preserve when extending

- `KnowledgeGraph.get_projects_for_capabilities(cap_ids, max_results)` —
  the indexed lookup. Any new query pattern should go through something
  like this, not a full scan.
- `resolve_capabilities(requirement_text, taxonomy)` and
  `rank_and_explain(requirement_text, candidate_projects)` in
  `match_engine.py` — the two bounded LLM calls. Keep their inputs bounded
  by taxonomy size and candidate count respectively, not graph size.
- `match_engine.py` falls back to an offline heuristic (clearly labeled
  `"OFFLINE FALLBACK"`) when `ANTHROPIC_API_KEY` isn't set, so the pipeline
  stays testable without a key. Preserve this fallback when modifying.

## What's NOT built yet (in priority order)

1. **Real ingestion**: a script that takes an actual transcript/manual/demo
   description and extracts it into the project record shape above via
   Claude, replacing `synthetic_data.py`'s output. Needs: (a) prompt that
   asks the model to classify against the *existing* taxonomy rather than
   inventing new capability labels freely, (b) a low-confidence path that
   flags for human review instead of silently creating a bad node, (c)
   manual validation against 10-15 real projects before trusting it at scale.
2. **Multi-turn clarifying question loop** in the Python pipeline (currently
   single-shot for clean benchmarking; the earlier HTML prototype has the
   full multi-turn version worth porting over).
3. **Entity resolution** — collapsing duplicate person/project mentions
   ("Priya Nair" vs "P. Nair"). Not urgent at current scale, will matter
   once ingestion is automated and less curated.
4. **Follow-up actions**: portfolio view (`get_person_projects` already
   exists in `graph_store.py`), team dashboard, draft-intro-message
   generation. These were prototyped in the HTML demo and need porting to
   a real interface (see "Target interface" below).
5. **Neo4j migration**: `graph_store.py` has the exact swap point commented
   in the code — `get_projects_for_capabilities` becomes a Cypher query.
   Do this when moving beyond local/single-process use, not before.

## Target interface (not yet decided/built)

Not yet built: the actual chat interface team members will use day to day
(the HTML files were throwaway demos, not the real frontend). Whoever picks
this up next should treat interface choice as an open decision — e.g. a
lightweight web app calling this pipeline as a backend, vs. a Slack bot,
vs. something else — rather than assuming the HTML prototypes are the
starting point.

## Environment / running

```bash
cd kg_mvp
pip install networkx
python3 build_and_test.py            # offline fallback, no key needed
export ANTHROPIC_API_KEY=your_key    # for real LLM calls
python3 build_and_test.py
```

## Conventions to follow

- Don't let the LLM invent new capability taxonomy labels on the fly during
  matching or extraction — classify against `schema/capabilities.json`,
  and add a human-review step for anything that doesn't fit well, to avoid
  fragmenting the graph into near-duplicate capability nodes.
- Keep `source_type` on every project record so it's always clear which
  records are synthetic/unvalidated vs. real.
- Any new matching or retrieval path should stay bounded (taxonomy size or
  capped candidate count), not scan or embed the whole graph — this is the
  scalability property the whole design rests on.
