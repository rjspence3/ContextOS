# ContextOS Recall Data Flow: "Quickbase Bucket" Test Case

This document illustrates the complete end-to-end data flow for the ContextOS Recall feature, based on the **"Quickbase Bucket Channel"** test case executed and verified on Jan 6, 2026.

## 1. The Input (Raw Context)
**Source**: A chat transcript between the User and ChatGPT.
**Topic**: Implementing a CSV export pipeline using Quickbase Bucket Channels.
**Snippet**:
> **User**: "i am running a report using the quickbase api, then i want to iterate over it using the json and use bucket to create a CSV..."
> **ChatGPT**: "Yep — this is a clean “API → loop JSON → Bucket → CSV → Outlook email” pattern..."

---

## 2. Ingestion Process (The Brain)
The raw text is sent to the **Ingestion Pipeline** (`src.ingest.pipeline.py`), which uses an LLM to extract structured knowledge.

### A. Extraction (LLM Output)
The LLM converts the unstructured chat into a structured JSON object (`ExtractionResult`):
```json
{
  "entities": [
    { "type": "Person", "name": "User", "id": "e1" },
    { "type": "Tool", "name": "Quickbase", "id": "e2" },
    { "type": "Tool", "name": "Outlook", "id": "e3" }
  ],
  "relationships": [
    { "from": "e1", "to": "e2", "type": "USES" },
    { "from": "e1", "to": "e3", "type": "USES" }
  ],
  "facts": [
    { 
      "claim": "User is using a Quickbase bucket pattern to create a CSV.", 
      "confidence": 0.95 
    },
    { 
      "claim": "API → loop JSON → Bucket → CSV → Outlook email pattern is used.", 
      "confidence": 1.0 
    }
  ]
}
```

### B. Storage (Dual-Write)
1.  **LanceDB (Vector Store)**:
    *   **Facts**: The plain text claims are embedded and stored.
    *   **Entities**: The entity names ("Quickbase") are embedded and stored as "Anchors".
    *   *Key Detail*: Both are assigned consistent UUIDs.
2.  **KuzuDB (Graph Store)**:
    *   **Nodes**: `(:Person {name: "User"})`, `(:Tool {name: "Quickbase"})`.
    *   **Edges**: `(User)-[:USES]->(Quickbase)`.
    *   *Purpose*: This enables the "Explain Why" capability during recall.

---

## 3. Recall Process (The "Remember" Action)
**User Query**: *"What did i do in the Quickbase Bucket chat"*

### Step A: Hybrid Search (`src.features.retrieval.py`)
1.  **Semantic Search (LanceDB)**:
    *   The system queries LanceDB for the user's string.
    *   **Result 1 (Fact)**: *"User is using a Quickbase bucket pattern..."* (High similarity)
    *   **Result 2 (Entity)**: *"Quickbase"* (High similarity)
    *   *Logic*: The results are deduplicated and interleaved (Fact, Entity, Fact...) to ensure diversity.

2.  **Graph Expansion (KuzuDB)**:
    *   For every "Anchor" found (e.g., the "Quickbase" entity), the system queries the Graph:
        ```cypher
        MATCH (a)-[r]-(b) WHERE a.id = $id RETURN r, b LIMIT 5
        ```
    *   **Result**: It finds that *Quickbase* is connected to *User* via `[USES]`.

### Step B: Formatting
The system compiles the text and graph inputs into the final Markdown injection block.

---

## 4. The Output (What the User Sees)
The final `ContextString` injected into the LLM context window:

```markdown
## 🧠 CONTEXTOS RECALL
- 🧩 **Found:** User is using a Quickbase bucket pattern to create a CSV.

- 🔗 **Found:** Quickbase
  └── `[USES]` → User (Person)

- 🧩 **Found:** User is running a report using the Quickbase API
```

### Why This Matters
*   **🧩 Facts** provide the specific technical detail (the "Bucket pattern") that simple keyword search might miss or hallucinations might invent.
*   **🔗 Graph Connections** provide the relational context (User *uses* this tool), grounding the memory in the user's specific world model.
