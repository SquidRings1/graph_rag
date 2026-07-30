"""
Deterministic GraphRAG build step — no LLM calls, no LangChain, no LlamaIndex.

Entity/relationship extraction happens *before* this script runs: you (or
GitHub Copilot, per .github/copilot-instructions.md) read each data/*.md
file and write a matching data/*.entities.json sidecar. This script only
merges those sidecars into a graph, clusters it, and exports it —
everything here is plain parsing + NetworkX, pure Python, no compiled
dependencies.

Usage:
    python build_graph.py
"""

import json
import pathlib
from dataclasses import dataclass, field
from typing import List

import networkx as nx
import yaml
from pydantic import BaseModel, Field, field_validator

DATA_DIR = pathlib.Path("data")
ONTOLOGY_FILE = pathlib.Path("ontology.json")
GRAPH_DATA_FILE = pathlib.Path("graph_data.json")
TEMPLATE_FILE = pathlib.Path("graph_template.html")
OUTPUT_HTML_FILE = pathlib.Path("ai_copyright_graph.html")

ontology = json.loads(ONTOLOGY_FILE.read_text())
ENTITY_TYPES = set(ontology["entity_types"])
RELATION_TYPES = set(ontology["relation_types"])


class ExtractedEntity(BaseModel):
    name: str
    type: str
    description: str = ""

    @field_validator("type")
    @classmethod
    def check_type(cls, v):
        if v not in ENTITY_TYPES:
            raise ValueError(f"unknown entity type {v!r}, must be one of {sorted(ENTITY_TYPES)}")
        return v


class ExtractedRelationship(BaseModel):
    source: str
    target: str
    relation: str
    description: str = ""

    @field_validator("relation")
    @classmethod
    def check_relation(cls, v):
        if v not in RELATION_TYPES:
            raise ValueError(f"unknown relation type {v!r}, must be one of {sorted(RELATION_TYPES)}")
        return v


class ExtractionResult(BaseModel):
    entities: List[ExtractedEntity] = Field(default_factory=list)
    relationships: List[ExtractedRelationship] = Field(default_factory=list)


@dataclass
class Entity:
    name: str
    label: str
    properties: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.name


@dataclass
class Relation:
    label: str
    source_id: str
    target_id: str
    properties: dict = field(default_factory=dict)


class GraphStore:
    """In-memory property graph plus Louvain community detection. No LLM involved."""

    def __init__(self):
        self.nodes: dict[str, Entity] = {}
        self.relations: List[Relation] = []
        self.communities: dict[str, int] = {}

    def upsert_node(self, entity: Entity):
        self.nodes[entity.id] = entity

    def add_relation(self, relation: Relation):
        self.relations.append(relation)

    def to_networkx(self) -> nx.Graph:
        nx_graph = nx.Graph()
        for node_id in self.nodes:
            nx_graph.add_node(node_id)
        for relation in self.relations:
            if relation.source_id in self.nodes and relation.target_id in self.nodes:
                nx_graph.add_edge(
                    relation.source_id,
                    relation.target_id,
                    relationship=relation.label,
                    description=relation.properties.get("relationship_description", ""),
                )
        return nx_graph

    def detect_communities(self, seed: int = 42):
        nx_graph = self.to_networkx()
        if not nx_graph.nodes:
            print("Graph is empty — no communities to detect")
            return
        clusters = nx.community.louvain_communities(nx_graph, seed=seed)
        for community_id, members in enumerate(clusters):
            for node_id in members:
                self.communities[node_id] = community_id
        print(f"Found {len(clusters)} communities across {len(self.communities)} entities")


def load_front_matter(md_path: pathlib.Path) -> tuple[dict, str]:
    """Split a `---\\n...yaml...\\n---\\nbody` Markdown file into (metadata, body)."""
    text = md_path.read_text()
    if not text.startswith("---"):
        return {}, text
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm) or {}, body.strip()


def merge_article(md_path: pathlib.Path, store: GraphStore):
    sidecar_path = md_path.with_suffix("").with_suffix(".entities.json")
    if not sidecar_path.exists():
        print(f"  skip {md_path.name} — no {sidecar_path.name} yet (ask Copilot to extract it)")
        return

    metadata, _ = load_front_matter(md_path)
    base_properties = {
        "title": str(metadata.get("title", md_path.stem)),
        "source": str(metadata.get("source", "")),
        "date": str(metadata.get("date", "")),
    }

    try:
        result = ExtractionResult.model_validate_json(sidecar_path.read_text())
    except Exception as e:
        print(f"  ✗ {sidecar_path.name} failed validation, skipping: {e}")
        return

    entity_types = {e.name: e.type for e in result.entities}

    for entity in result.entities:
        store.upsert_node(Entity(
            name=entity.name,
            label=entity.type,
            properties={**base_properties, "entity_description": entity.description},
        ))

    for rel in result.relationships:
        for endpoint in (rel.source, rel.target):
            if endpoint not in entity_types:
                store.upsert_node(Entity(name=endpoint, label="ENTITY", properties=base_properties))
        store.add_relation(Relation(
            label=rel.relation,
            source_id=rel.source,
            target_id=rel.target,
            properties={**base_properties, "relationship_description": rel.description},
        ))

    print(f"  ✓ {md_path.name} — {len(result.entities)} entities, {len(result.relationships)} relationships")


def export_graph_data(store: GraphStore, output_file: pathlib.Path = GRAPH_DATA_FILE) -> dict:
    nx_graph = store.to_networkx()

    node_meta = {
        entity.id: {
            "id": entity.id,
            "label": entity.name,
            "type": entity.label or "OTHER",
            "description": entity.properties.get("entity_description", ""),
            "community": store.communities.get(entity.id),
        }
        for entity in store.nodes.values()
    }
    nodes_data = [node_meta[n] for n in nx_graph.nodes() if n in node_meta]

    links_data = [
        {
            "source": source,
            "target": target,
            "label": data.get("relationship", ""),
            "description": data.get("description", ""),
        }
        for source, target, data in nx_graph.edges(data=True)
    ]

    graph_data = {
        "nodes": nodes_data,
        "links": links_data,
        "communities": len(set(store.communities.values())),
    }
    output_file.write_text(json.dumps(graph_data, indent=2))
    print(f"✅ Graph data exported to '{output_file}' "
          f"({len(nodes_data)} nodes, {len(links_data)} edges, {graph_data['communities']} communities)")
    return graph_data


def render_visualization(
    graph_data: dict,
    template_file: pathlib.Path = TEMPLATE_FILE,
    output_file: pathlib.Path = OUTPUT_HTML_FILE,
):
    if not template_file.exists():
        print(f"⚠️  '{template_file}' not found — skipping visualization")
        return
    html = template_file.read_text().replace("GRAPH_DATA_PLACEHOLDER", json.dumps(graph_data))
    output_file.write_text(html)
    print(f"✅ Visualization saved to '{output_file}'")


def main():
    store = GraphStore()

    md_files = sorted(DATA_DIR.glob("*.md"))
    if not md_files:
        print(f"No Markdown files found in {DATA_DIR}/ — add some, then ask Copilot to extract them")
        return

    print(f"Merging {len(md_files)} article(s) from {DATA_DIR}/ ...")
    for md_path in md_files:
        merge_article(md_path, store)

    print(f"\nGraph so far: {len(store.nodes)} entities, {len(store.relations)} relationships")

    store.detect_communities()
    graph_data = export_graph_data(store)
    render_visualization(graph_data)


if __name__ == "__main__":
    main()
