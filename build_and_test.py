import json
from synthetic_data import generate_synthetic_projects
from graph_store import KnowledgeGraph
from match_engine import resolve_capabilities, rank_and_explain

with open("schema/capabilities.json") as f:
    TAXONOMY = json.load(f)["capabilities"]

SAMPLE_REQUIREMENT = "We need to pull daily numbers out of a partner's website that doesn't have an API"

def build_graph(n_projects):
    kg = KnowledgeGraph()
    for cap in TAXONOMY:
        kg.add_capability(cap["id"], cap["label"], cap["description"])
    for p in generate_synthetic_projects(n_projects):
        kg.add_project(p)
    return kg

def run_pipeline_demo():
    print("=" * 70)
    print("END-TO-END PIPELINE RUN (n=25 synthetic projects)")
    print("=" * 70)
    kg = build_graph(25)
    print(f"Graph stats: {kg.stats()}")

    resolved = resolve_capabilities(SAMPLE_REQUIREMENT, TAXONOMY)
    print(f"\nStage 1 - resolved capabilities: {resolved}")

    candidates = kg.get_projects_for_capabilities(resolved["capability_ids"], max_results=10)
    print(f"\nStage 2a - candidate projects pulled from graph index: {len(candidates)}")
    for c in candidates:
        print(f"   - {c['id']}: caps={c['caps']} poc={c['poc']['name']}")

    ranked = rank_and_explain(SAMPLE_REQUIREMENT, candidates)
    print(f"\nStage 2b - ranked matches:")
    for m in ranked:
        print(f"   - {m['id']}: score={m['score']} | {m['reasoning']}")

    kg.save("graph_snapshot.json")
    print("\nGraph saved to graph_snapshot.json (reload with KnowledgeGraph.load)")


def estimate_tokens(obj):
    """Rough token estimate: ~4 chars per token, good enough for a relative comparison."""
    return len(json.dumps(obj)) // 4


def run_scalability_benchmark():
    print("\n" + "=" * 70)
    print("SCALABILITY BENCHMARK: naive (whole graph in prompt) vs two-stage")
    print("=" * 70)
    sizes = [20, 100, 500, 2000, 10000]
    print(f"{'Graph size':>12} | {'Naive: whole-graph tokens':>28} | {'Two-stage: bounded tokens':>28}")
    print("-" * 76)
    for n in sizes:
        kg = build_graph(n)
        all_projects = kg.get_projects_for_capabilities([c["id"] for c in TAXONOMY], max_results=n)
        naive_tokens = estimate_tokens(TAXONOMY) + estimate_tokens(all_projects)

        resolved_ids = ["web-scraping-browser", "auth-handling"]
        candidates = kg.get_projects_for_capabilities(resolved_ids, max_results=15)
        stage1_tokens = estimate_tokens(TAXONOMY)  # taxonomy only, constant
        stage2_tokens = estimate_tokens(candidates)  # bounded to max_results
        two_stage_tokens = stage1_tokens + stage2_tokens

        print(f"{n:>12} | {naive_tokens:>28,} | {two_stage_tokens:>28,}")

    print("\nTakeaway: naive approach grows ~linearly with graph size and will hit context")
    print("limits and rising per-query cost well before real project counts get large.")
    print("The two-stage approach stays flat because stage 1 only ever sees the fixed")
    print("taxonomy, and stage 2 only ever sees the indexed, capped candidate set.")


if __name__ == "__main__":
    run_pipeline_demo()
    run_scalability_benchmark()
