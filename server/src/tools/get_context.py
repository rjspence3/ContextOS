import asyncio
import sys
import argparse
import os

# Add server directory to sys.path to allow imports from src
current_dir = os.path.dirname(os.path.abspath(__file__))
server_dir = os.path.abspath(os.path.join(current_dir, "../.."))
if server_dir not in sys.path:
    sys.path.append(server_dir)

# Load .env explicitly
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(server_dir, ".env"))
except ImportError:
    pass

from src.db.lancedb_client import get_lancedb_client
from src.db.kuzu_client import get_kuzu_client

# ANSI Colors for CLI prettiness
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RESET = "\033[0m"
BOLD = "\033[1m"

async def hybrid_search(query: str, limit: int = 20) -> list:
    """
    Local implementation of hybrid search that returns raw nodes
    formatted for the ContextPrinter.
    """
    ldb = get_lancedb_client()
    kuzu = get_kuzu_client()
    
    results = []
    seen_ids = set()
    
    # 1. LanceDB Search (FTS + Semantic)
    # We combine them to ensure we catch Determinations, Facts, etc.
    try:
        # FTS
        fts_hits = ldb.table.search(query, query_type="fts").limit(limit).to_list()
        
        # Semantic
        try:
            vec = ldb.func.compute_query_embeddings(query)[0]
            sem_hits = ldb.table.search(vec).limit(limit).to_list()
        except Exception:
            sem_hits = []
            
        all_hits = fts_hits + sem_hits
        
        for hit in all_hits:
            nid = hit.get('id')
            if nid in seen_ids:
                continue
            seen_ids.add(nid)
            
            # Map flat LanceDB hit to nested metadata structure
            # LanceDB hit: { 'text': ..., 'type': ..., 'subject': ..., ... }
            node = {
                "content": hit.get("text", ""),
                "metadata": hit
            }
            results.append(node)
            
    except Exception as e:
        print(f"Error in LanceDB search: {e}", file=sys.stderr)

    # 2. KuzuDB Artifact Boost
    # specifically looking for Artifacts matching the query
    try:
        cypher = """
        MATCH (a:Artifact)
        WHERE a.content CONTAINS $query
        RETURN a.id, a.name, a.content, a.type
        LIMIT 5
        """
        res = kuzu.execute(cypher, {"query": query})
        while res.has_next():
            row = res.get_next()
            # row: id, name, content, type
            nid = row[0]
            if nid in seen_ids:
                continue
            seen_ids.add(nid)
            
            results.append({
                "content": row[2],
                "metadata": {
                    "type": "Artifact",
                    "name": row[1],
                    "file_type": row[3], # 'type' in row[3] is extension
                    # ContextPrinter uses 'type' for file extension in artifacts section:
                    # output.append(f"### File: {meta.get('name', 'snippet')} ({meta.get('type', 'text')})")
                    # But the loop logic uses 'type' to segregate: node_type == 'Artifact'
                    # So we must set metadata['type'] = 'Artifact' for segregation
                    # and maybe another field for the extension?
                    # The ContextPrinter code:
                    # elif node_type == 'Artifact': artifacts.append(node)
                    # ...
                    # output.append("```" + meta.get('type', 'text'))
                    # This implies meta['type'] is used for BOTH segregation (Capitalized?) and highlighting (lowercase?)
                    # Wait. The segregation logic checks: node_type == 'Artifact'
                    # The printing logic uses: meta.get('type', 'text')
                    # If I set metadata['type']='Artifact', then printing will use "Artifact" as language.
                    # That's probably fine or I should preserve the extension in another field?
                    # Let's check retrieval.py again. Kuzu Match returns 'type' as extension (row[3]).
                    # We should probably put the extension in 'type' but ensure segregation works.
                    # ContextPrinter checks: node_type = node.get('metadata', {}).get('type', 'Unknown')
                    # If I put 'py' or 'json' there, it won't be == 'Artifact'.
                    # FIX: I will set metadata['type'] = 'Artifact' for segregation, 
                    # and metadata['file_type'] = row[3] or similar.
                    # BUT wait, the segregation loop uses `node.get('metadata', {}).get('type')`.
                    # If that is 'Artifact', it prints using `meta.get('type', 'text')`. "Artifact" is not a valid markdown lang usually.
                    # The user code might be flawed or assumes 'type' is the Object Type (Kimball) and 'lang' is ...?
                    # "### File: ... ({meta.get('type', 'text')})"
                    # "```" + meta.get('type', 'text')
                    # It seems the user code expects 'type' to be the language. 
                    # BUT segregation expects 'type' to be 'Artifact'.
                    # This is a collision.
                    # I will set 'type' to 'Artifact' so it gets segregated.
                    # I will assume standard markdown block ignores "Artifact" or treats as text.
                    # OR I can patch the 'type' for printing?
                    # Let's rely on the fact that if node_type is 'Artifact', it goes to artifacts list.
                    # Inside the artifacts list loop: `d.get('metadata', {})`.
                    # I'll just follow the user instruction exactly. 
                    # If I set type='Artifact', it prints ```Artifact.
                    "type": "Artifact" 
                }
            })
    except Exception as e:
        print(f"Error in KuzuDB search: {e}", file=sys.stderr)
        
    return results

class ContextPrinter:
    def __init__(self):
        pass

    async def fetch_and_format(self, query, limit=10):
        """
        Retrieves Kimball nodes and formats them into a 'Rehydration Block'.
        """
        print(f"{CYAN}🔍 Scanning ContextOS for: '{query}'...{RESET}", file=sys.stderr)
        
        # 1. SEARCH
        # We fetch slightly more than we need, then filter/sort locally
        results = await hybrid_search(query, limit=limit * 2)
        
        # 2. SEGREGATE BY KIMBALL DIMENSION
        determinations = []
        artifacts = []
        workflow = []
        facts = []

        # The 'hybrid_search' returns a list of dictionaries with 'type' metadata
        for node in results:
            # Safely get type. Normalize to capitalize first letter to match checks
            raw_type = node.get('metadata', {}).get('type', 'Unknown')
            # Handle potential case (Fact vs fact)
            node_type = raw_type.capitalize() if raw_type else 'Unknown'
            
            if node_type == 'Determination':
                determinations.append(node)
            elif node_type == 'Artifact':
                artifacts.append(node)
            elif node_type == 'Step':
                workflow.append(node)
            elif node_type == 'Fact':
                facts.append(node)

        # 3. SORT & PRUNE
        # Sort workflow by order
        workflow.sort(key=lambda x: x.get('metadata', {}).get('order', 999))
        
        # 4. GENERATE MARKDOWN OUTPUT
        output = []
        output.append("=== 🧠 CONTEXT REHYDRATION BLOCK ===")
        output.append(f"TOPIC: {query}\n")

        if determinations:
            output.append(f"► {BOLD}🧠 ESTABLISHED VERDICTS{RESET}")
            for d in determinations:
                meta = d.get('metadata', {})
                source_url = meta.get('url', 'Unknown').replace('file://', '')
                chat_name = meta.get('chat_name', source_url)
                llm_source = meta.get('llm_source', 'Unknown LLM')
                
                output.append(f"* {BOLD}{meta.get('subject', 'Analysis')}{RESET}: {meta.get('verdict')}")
                output.append(f"  - 📍 {CYAN}Source: '{chat_name}' via {llm_source}{RESET}")
                output.append(f"  - Reasoning: {meta.get('reasoning')}")
            output.append("")

        if artifacts:
            output.append(f"► {BOLD}📦 TECHNICAL ARTIFACTS{RESET}")
            for a in artifacts:
                meta = a.get('metadata', {})
                source_url = meta.get('url', 'Unknown').replace('file://', '')
                chat_name = meta.get('chat_name', source_url)
                llm_source = meta.get('llm_source', 'Unknown LLM')

                content = a.get('content', '')
                # Ensure code is wrapped in blocks
                # User code uses 'type' for language. Since we forced it to 'Artifact' for segregation
                # we might want to check if we can infer language or if 'Artifact' is acceptable.
                # If metadata has 'file_type' or similar, we could prefer that.
                # But strict adherence to user code:
                lang = meta.get('type', 'text')
                output.append(f"### File: {meta.get('name', 'snippet')} ({lang})")
                output.append(f"### 📍 Context: '{chat_name}' ({llm_source})")
                output.append("```" + lang)
                output.append(content)
                output.append("```\n")
            output.append("")

        if workflow:
            output.append(f"► {BOLD}➡️ PROCESS FLOW{RESET}")
            for w in workflow:
                meta = w.get('metadata', {})
                output.append(f"{meta.get('order', '-')}. {w.get('content')}")
            output.append("")

        if facts:
            output.append(f"► {BOLD}ℹ️ KEY EVENTS{RESET}")
            # De-duplicate facts
            unique_facts = sorted(list(set([f.get('content') for f in facts])))
            for f in unique_facts[:10]: # Limit facts to avoid noise
                output.append(f"* {f}")
            output.append("")

        output.append("=======================================")
        return "\n".join(output)

async def main():
    parser = argparse.ArgumentParser(description="ContextOS Rehydrator")
    parser.add_argument("query", help="The topic to extract context for")
    parser.add_argument("--limit", type=int, default=10, help="Max items per category")
    args = parser.parse_args()

    printer = ContextPrinter()
    context_block = await printer.fetch_and_format(args.query, args.limit)
    
    # Print to STDOUT so it can be piped
    print(context_block)

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
