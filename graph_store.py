"""
Local graph store, built on NetworkX so this runs anywhere with no server.

IMPORTANT: the interface here (add_project, get_projects_for_capabilities,
get_person_projects) is deliberately the same shape you'd write against
Neo4j. When you're ready for real scale / concurrent users, swap this
module's internals for Cypher queries against Neo4j and nothing else in
the pipeline needs to change. That swap point is marked below.
"""

import json
import networkx as nx
from collections import defaultdict


class KnowledgeGraph:
    def __init__(self):
        self.g = nx.MultiDiGraph()
        # SCALE NOTE: this reverse index is what makes capability -> project
        # lookup O(1)-ish instead of scanning every project node. A real graph
        # DB gives you this via a proper index on the relationship type;
        # here we build it by hand to prove the same principle locally.
        self._cap_index = defaultdict(set)
        self._person_index = defaultdict(set)

    def add_capability(self, cap_id, label, description):
        self.g.add_node(("capability", cap_id), type="capability", label=label, description=description)

    def add_project(self, project):
        pid = ("project", project["id"])
        self.g.add_node(pid, type="project", **{k: v for k, v in project.items() if k not in ("caps", "poc")})
        person_key = ("person", project["poc"]["name"])
        self.g.add_node(person_key, type="person", name=project["poc"]["name"], team=project["poc"]["team"])
        self.g.add_edge(pid, person_key, relation="OWNED_BY")
        self._person_index[project["poc"]["name"]].add(project["id"])
        for cap_id in project["caps"]:
            cap_key = ("capability", cap_id)
            if cap_key not in self.g:
                self.add_capability(cap_id, cap_id, "")
            self.g.add_edge(pid, cap_key, relation="DEMONSTRATES")
            self._cap_index[cap_id].add(project["id"])

    def get_projects_for_capabilities(self, cap_ids, max_results=20):
        """
        The core scalability mechanism: this is an index lookup, not a scan.
        Cost depends on how many projects match the capability, not on the
        total size of the graph. At 20 projects or 20,000, this call touches
        only the relevant slice.
        """
        candidate_ids = set()
        for c in cap_ids:
            candidate_ids |= self._cap_index.get(c, set())
        results = []
        for pid in list(candidate_ids)[:max_results]:
            node = self.g.nodes[("project", pid)]
            proj = dict(node)
            proj["id"] = pid
            proj["caps"] = [c for c in cap_ids if pid in self._cap_index.get(c, set())]
            # recover full cap list and poc via edges
            full_caps = [e[1][1] for e in self.g.out_edges(("project", pid))
                         if self.g.nodes[e[1]]["type"] == "capability"]
            poc_node = [e[1] for e in self.g.out_edges(("project", pid))
                        if self.g.nodes[e[1]]["type"] == "person"][0]
            proj["caps"] = full_caps
            proj["poc"] = {"name": poc_node[1], "team": self.g.nodes[poc_node]["team"]}
            results.append(proj)
        return results

    def get_person_projects(self, person_name):
        pids = self._person_index.get(person_name, set())
        return self.get_projects_for_capabilities(
            cap_ids=list({c for pid in pids for c in
                          [e[1][1] for e in self.g.out_edges(("project", pid))
                           if self.g.nodes[e[1]]["type"] == "capability"]}),
            max_results=len(pids) + 5
        )

    def stats(self):
        return {
            "capabilities": sum(1 for n, d in self.g.nodes(data=True) if d["type"] == "capability"),
            "projects": sum(1 for n, d in self.g.nodes(data=True) if d["type"] == "project"),
            "people": sum(1 for n, d in self.g.nodes(data=True) if d["type"] == "person"),
        }

    def save(self, path):
        data = {"nodes": [], "edges": []}
        for n, d in self.g.nodes(data=True):
            data["nodes"].append({"key": list(n), "data": d})
        for u, v, d in self.g.edges(data=True):
            data["edges"].append({"from": list(u), "to": list(v), "data": d})
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    @classmethod
    def load(cls, path):
        kg = cls()
        with open(path) as f:
            data = json.load(f)
        for n in data["nodes"]:
            kg.g.add_node(tuple(n["key"]), **n["data"])
        for e in data["edges"]:
            kg.g.add_edge(tuple(e["from"]), tuple(e["to"]), **e["data"])
        # rebuild indexes
        for u, v, d in kg.g.edges(data=True):
            if d.get("relation") == "DEMONSTRATES":
                kg._cap_index[v[1]].add(u[1])
            if d.get("relation") == "OWNED_BY":
                kg._person_index[v[1]].add(u[1])
        return kg


# --------- SCALE-UP SWAP POINT ---------
# When you move to Neo4j, replace this class's internals with something like:
#
#   MATCH (p:Project)-[:DEMONSTRATES]->(c:Capability)
#   WHERE c.id IN $cap_ids
#   RETURN p LIMIT $max_results
#
# The rest of the pipeline (match_engine.py) only calls the methods above,
# so nothing else needs to change.
