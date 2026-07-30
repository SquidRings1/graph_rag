---
applyTo: "graph_data.json"
---

# Querying — answering questions about the built graph

This applies whenever `graph_data.json` is open or referenced (e.g.
`#file:graph_data.json`) and you're asked to summarize or answer a question
about the knowledge graph.

There is no query engine in this repo — you are the query engine.

1. Read `graph_data.json` — `nodes` carry `id`, `type`, `description`, and a
   `community` id; `links` carry `source`, `target`, `label`, `description`.
2. Group by `community` to reason about a specific cluster, or read across
   the whole file for cross-cutting questions.
3. Answer directly in chat, grounded in that data — don't invent entities or
   relationships that aren't in the file.
4. If the graph doesn't contain enough information to answer, say so rather
   than guessing — suggest what source material would need to be added and
   extracted (see `.github/instructions/extraction.instructions.md`) to
   answer it.
