# Capability Knowledge Graph — Starter Pipeline

A working, testable pipeline for LLM + knowledge-graph capability matching,
built to run on synthetic data today and swap in real data with no redesign.

## Why it's structured this way

The single biggest scalability risk in this kind of system is feeding the
whole graph to the LLM on every query. That works fine in a demo with 8
projects and quietly breaks down as you add real data — cost and latency
both grow with graph size, and eventually you hit context limits outright.

This pipeline avoids that by splitting the LLM's job into two bounded
stages, with a real (indexed) graph lookup in between:

```
requirement text
      |
      v
[STAGE 1] LLM resolves capability id(s)
      |    <- sees ONLY the fixed taxonomy (schema/capabilities.json)
      |       cost is constant, independent of graph size
      v
[graph lookup] indexed capability -> project lookup (no LLM call)
      |    <- cost depends on how many projects match, not total graph size
      v
[STAGE 2] LLM ranks + explains the narrowed candidates
      |    <- sees ONLY the capped candidate set (e.g. top 10-20)
      |       cost is bounded, independent of graph size
      v
ranked matches with reasoning + POC
```

`build_and_test.py` benchmarks this against the naive "whole graph in the
prompt" approach and prints the token cost at increasing graph sizes —
see the numbers for yourself by running it.

## Files

- `schema/capabilities.json` — the fixed capability taxonomy. Curate this
  by hand; don't let extraction invent new capability labels freely, or
  you'll fragment the graph (see prior discussion on taxonomy design).
- `synthetic_data.py` — generates realistic synthetic project records
  shaped exactly like real extracted ones. Swap this for real ingestion
  later (see "Moving to real data" below) without touching anything else.
- `graph_store.py` — local graph store on NetworkX, with an indexed
  capability -> project lookup. The interface (`add_project`,
  `get_projects_for_capabilities`, `get_person_projects`) is written to
  match what you'd call against Neo4j, so swapping the backend later is a
  contained change (marked in the file).
- `match_engine.py` — the two-stage LLM logic described above. Falls back
  to a clearly-labeled offline heuristic if `ANTHROPIC_API_KEY` isn't set,
  so the rest of the pipeline stays testable without a key.
- `build_and_test.py` — runs the pipeline end-to-end and the scalability
  benchmark.

## Running it

```bash
cd kg_mvp
pip install networkx
python3 build_and_test.py
```

To get real LLM resolution/reasoning instead of the offline fallback:

```bash
export ANTHROPIC_API_KEY=your_key_here
python3 build_and_test.py
```

## Moving from synthetic to real data

1. Replace `synthetic_data.py`'s output with a real extraction script that
   reads your transcripts/manuals and calls Claude to produce the same
   shape of record: `{id, name, caps[], tools[], poc{name, team}, outcome,
   year, source_type}`. Keep `source_type` on every record ("synthetic" vs
   "transcript" vs "manual") so you can always tell what's been validated
   against real data and what hasn't.
2. Validate extraction quality by hand on 10-15 real projects before
   trusting it at scale — this is the step most likely to silently produce
   a bad graph if skipped.
3. Everything downstream (`graph_store.py`, `match_engine.py`) needs no
   changes, because it only depends on the record shape, not on where the
   records came from.

## Moving from NetworkX to Neo4j (when you outgrow local/single-process)

`graph_store.py` marks the exact swap point. `get_projects_for_capabilities`
becomes a Cypher query:

```cypher
MATCH (p:Project)-[:DEMONSTRATES]->(c:Capability)
WHERE c.id IN $cap_ids
RETURN p LIMIT $max_results
```

Nothing in `match_engine.py` or `build_and_test.py` needs to change, since
they only call the `KnowledgeGraph` interface, not its internals.

## What's still a placeholder / next milestone

- Real transcript/manual extraction (see step 1 above) — currently synthetic.
- Entity resolution (e.g. "Priya Nair" vs "P. Nair" collapsing to one node)
  — not needed yet at this scale, will matter once ingestion is automated.
- Clarifying-question loop is single-shot here for benchmarking clarity;
  the earlier browser prototype shows the full multi-turn version.
