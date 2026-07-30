# Copilot instructions — GraphRAG (AI Copyright & Governance)

This repo builds a knowledge graph from Markdown articles about AI copyright
and governance, then lets you ask questions over it. Read this before
touching code or data here.

This is split into two tasks, each with its own scoped instructions file
that Copilot applies automatically based on what you're working on:

- **Extraction** (`data/**`) — turning a website or Markdown article into a
  `data/*.entities.json` sidecar. See
  [`.github/instructions/extraction.instructions.md`](instructions/extraction.instructions.md).
- **Querying** (`graph_data.json`) — answering questions or writing
  summaries about the built graph. See
  [`.github/instructions/querying.instructions.md`](instructions/querying.instructions.md).

## Hard constraints (apply to both tasks)

- **No LLM API calls anywhere in the Python code.** `build_graph.py` is 100%
  deterministic: it parses Markdown + JSON and builds/clusters the graph with
  `networkx` alone (Louvain community detection). It has no OpenAI/Anthropic/etc.
  client and no API key of any kind.
- **No LangChain, no LlamaIndex, no Graspologic.** Don't add any of these as
  a dependency — `networkx.community.louvain_communities` covers clustering
  without pulling in Graspologic's heavy (and fragile-to-build) dependency
  chain.
- All the "intelligence" — extracting entities/relationships from an
  article, writing community summaries, answering questions — is **your
  job, done interactively in chat**, not something the pipeline calls out
  to at runtime.
- The ontology (`ontology.json`) is the single source of truth for allowed
  entity types and relationship types. `build_graph.py` validates every
  sidecar against it and will reject anything using an unlisted type.

## Conventions

- Visualization changes belong in `graph_template.html` / `lib/`, not in
  `build_graph.py` — the script only ever writes `graph_data.json` and
  substitutes it into the template.
