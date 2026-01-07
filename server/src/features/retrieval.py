import logging
from src.db.lancedb_client import get_lancedb_client
from src.db.kuzu_client import get_kuzu_client

logger = logging.getLogger(__name__)

class BrainRecall:
    def __init__(self):
        # Initialize/Get DB Clients
        # Using existing singletons to ensure consistent configuration and connection pooling
        self.ldb_client = get_lancedb_client()
        self.kuzu_client = get_kuzu_client()
        logger.info("BrainRecall initialized with shared DB clients.")

    def hybrid_search(self, query: str, limit: int = 5) -> str:
        """
        Performs vector search to find nodes, then graph traversal to find context.
        Returns a formatted markdown block.
        """
        logger.info(f"🔎 Recalling: '{query}'")
        
        # Step A: Hybrid Search (FTS + Semantic)
        raw_limit = limit * 10
        
        # 1. FTS (Exact Match) - Good for specific codes, API keys, unique identifiers
        exact_matches = []
        try:
            # We access the underlying table directly for FTS
            # Note: exact_matches might duplicate semantic matches, but we dedup later
            exact_matches = self.ldb_client.table.search(query, query_type="fts").limit(5).to_list()
        except Exception as e:
            # FTS might fail if index doesn't exist or syntax error
            logger.debug(f"FTS search skipped: {e}")
            exact_matches = []

        # 2. Semantic Vector Search
        # Retrieve significantly more candidates to bypass duplicate/low-value anchor texts
        semantic_matches = self.ldb_client.query(query, n_results=raw_limit)
        
        # 3. Merge Results
        results = exact_matches + semantic_matches
        
        if not results:
            return "## 🧠 MEMORY SEARCH\nNo relevant memories found."

        # Buckets for diversification
        entities = []
        facts = []
        artifacts = []
        
        seen_ids = set()
        seen_texts = set()
        
        # Deduplicate and sort into buckets
        for hit in results:
            node_id = hit["id"]
            node_text = hit["text"]
            # LanceDB client 'query' returns items with 'type' field due to schema update
            # But let's be safe with .get() as old schema rows might not have it (though we wiped DB)
            node_type = hit.get("type", "unknown").lower()
            
            # Global Dedup
            if node_id in seen_ids:
                continue
            seen_ids.add(node_id)
            
            text_norm = node_text.strip().lower()
            if text_norm in seen_texts:
                continue
            seen_texts.add(text_norm)
            
            if node_type == "fact":
                facts.append(hit)
            elif node_type == "artifact":
                artifacts.append(hit)
            else:
                # Treat 'unknown' or 'entity' as entity for now
                entities.append(hit)

        # Interleave Logic: Fact, Artifact, Entity...
        final_selection = []
        
        # Use simple zip_longest style
        max_idx = max(len(entities), len(facts), len(artifacts))
        for i in range(max_idx):
            if len(final_selection) >= limit:
                break
                
            # Priority 1: High-value Facts
            if i < len(facts):
                final_selection.append(facts[i])
                if len(final_selection) >= limit: break
            
            # Priority 2: Technical Artifacts (The "How")
            if i < len(artifacts):
                final_selection.append(artifacts[i])
                if len(final_selection) >= limit: break

            # Priority 3: Entities (The "Anchors")
            if i < len(entities):
                final_selection.append(entities[i])
        
        context_lines = []
        
        # Graph Data Containers
        graph_nodes = []
        graph_links = []
        graph_node_ids = set() # For graph dedup
        
        def add_node(nid, label, ntype, **kwargs):
            if nid not in graph_node_ids:
                graph_nodes.append({
                    "id": nid, 
                    "label": label, 
                    "type": ntype,
                    **kwargs
                })
                graph_node_ids.add(nid)
                
        def add_link(source, target, relation):
            graph_links.append({"source": source, "target": target, "label": relation})

        for hit in final_selection:
            node_id = hit["id"]
            node_text = hit["text"]
            node_type = hit.get("type", "unknown")
            
            # Formatting
            if node_type == "artifact":
                # Enhance content from Kuzu if possible to get clean fields
                try:
                    art_query = "MATCH (a:Artifact) WHERE a.id = $id RETURN a.name, a.context, a.type, a.content"
                    art_res = self.kuzu_client.execute(art_query, {"id": node_id})
                    if art_res.has_next():
                        row = art_res.get_next()
                        # a.name, context, type, content
                        a_name, a_ctx, a_type, a_content = row[0], row[1], row[2], row[3]
                        
                        context_lines.append(f"- 📦 **Artifact Found:** {a_name}")
                        if a_ctx:
                            context_lines.append(f"  (Context: {a_ctx})")
                        context_lines.append(f"  ```{a_type}")
                        context_lines.append(a_content)
                        context_lines.append("  ```")
                        
                        # Graph Node
                        add_node(node_id, a_name, "Artifact", full_text=a_content)
                    else:
                        # Fallback
                        context_lines.append(f"- 📦 **Artifact Found:** {node_text}")
                        add_node(node_id, "Artifact", "Artifact", full_text=node_text)
                except:
                    context_lines.append(f"- 📦 **Artifact Found:** {node_text}")
                    add_node(node_id, "Unknown Artifact", "Artifact", full_text=node_text)

            else:
                # Dynamic Type Handling (Fact, Step, Entity, etc.)
                # We want to preserve specific types like "Step" for the graph
                graph_type = "Fact"
                icon = "🧩" 
                
                if node_type == "step":
                    graph_type = "Step"
                    icon = "⚡" # Lightning for Action/Step
                elif node_type == "entity":
                    graph_type = "Entity"
                    icon = "🔗"
                elif node_type != "fact":
                     # Fallback for unknown types -> treat as Fact or keep raw?
                     # Let's keep raw if meaningful, else Fact
                     if node_type and node_type != "unknown":
                         graph_type = node_type.capitalize()
                         icon = "🔹"
                
                context_lines.append(f"- {icon} **Found:** {node_text}")
                
                # Add node with correctly resolved type
                add_node(node_id, node_text[:20]+"...", graph_type, full_text=node_text)

            # Step B: 1-Hop Graph Traversal (The "Why")
            # "Go to this node in Kuzu and tell me what it is connected to (incoming or outgoing)"
            
            # Use undirected pattern -(r)- to find both User->Tool (Usage) and Tool->Project (Usage?) cases
            cypher_query = f"""
                MATCH (a)-[r]-(b)
                WHERE a.id = $node_id
                RETURN label(r) AS relation, b.name AS target_name, label(b) AS target_type, b.id AS target_id
                LIMIT 5
            """
            
            try:
                # Execute with parameters for safety
                params = {"node_id": node_id}
                graph_results = self.kuzu_client.execute(cypher_query, params)
                
                while graph_results.has_next():
                    row = graph_results.get_next()
                    # Results are ordered as per RETURN: relation, target_name, target_type, target_id
                    rel = row[0]
                    target_name = row[1]
                    target_type = row[2]
                    target_id = row[3]
                    
                    if target_name:
                        context_lines.append(f"  └── `[{rel}]` → {target_name} ({target_type})")
                        
                        # Add Target Node
                        # Be careful with ID. If target_id is None, we need a synthesized ID.
                        # Kuzu nodes should have random UUIDs usually.
                        t_id = target_id if target_id else f"syn_{target_name}"
                        
                        add_node(t_id, target_name, target_type, full_text=target_name)
                        add_link(node_id, t_id, rel)
                        
                    else:
                        # Fallback if name is None
                         context_lines.append(f"  └── `[{rel}]` → [{target_type}]")
                         
            except Exception as e:
                # Log at error level to debug issues
                logger.error(f"Graph traversal error for node {node_id}: {e}")

            context_lines.append("") # Spacer

        # Step C: Wrap in standard Injection Block
        formatted_output = "## 🧠 CONTEXTOS RECALL\n" + "\n".join(context_lines) + "\n---\n"
        
        return {
            "text": formatted_output,
            "graph": {
                "nodes": graph_nodes,
                "links": graph_links
            }
        }

# Singleton instance
brain = BrainRecall()
