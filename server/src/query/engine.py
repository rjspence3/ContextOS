from src.db.kuzu_client import get_kuzu_client
from src.db.lancedb_client import get_lancedb_client

class ContextEngine:
    def __init__(self):
        self.kuzu = get_kuzu_client()
        self.lancedb = get_lancedb_client()

    def get_context(self, agent_type: str = "general", max_tokens: int = 500) -> dict:
        """
        Retrieve context based on agent type.
        MVP Strategy:
        1. Get Active Projects (Kuzu)
        2. Get Recent Facts (Kuzu/Chroma? Kuzu has Fact nodes)
        3. Format as XML/Markdown
        """
        
        # 1. Active Projects
        # Query: Match (p:Project) WHERE p.status = 'active'
        # Query: Match (p:Project) WHERE p.status = 'active'
        projects_result = self.kuzu.execute("MATCH (p:Project) WHERE p.status = 'active' RETURN p.name, p.status, p.priority")
        
        project_list = []
        while projects_result.has_next():
            row = projects_result.get_next()
            # row is a list of [p.name, p.status, p.priority]
            project_list.append(f"- {row[0]} ({row[2]})")
        
        # 2. Recent Facts (from Kuzu for structured, or Chroma for semantic?)
        # Let's use Kuzu Fact nodes for now as they are structured
        # Query: Match (f:Fact) RETURN f.claim ORDER BY f.extracted_at DESC LIMIT 5
        # Note: extracted_at is string ISO, correct? Sorting might be string based but ISO works.
        # Query: Match (f:Fact) RETURN f.claim ORDER BY f.extracted_at DESC LIMIT 5
        facts_result = self.kuzu.execute("MATCH (f:Fact) RETURN f.claim ORDER BY f.extracted_at DESC LIMIT 5")
        
        fact_list = []
        while facts_result.has_next():
            row = facts_result.get_next()
            fact_list.append(f"- {row[0]}")

        # 3. Assemble
        injection = "<context_injection>\n"
        
        if project_list:
            injection += "  <active_projects>\n" + "\n".join(project_list) + "\n  </active_projects>\n"
            
        if fact_list:
             injection += "  <recent_facts>\n" + "\n".join(fact_list) + "\n  </recent_facts>\n"

        injection += "</context_injection>"
        
        return {
            "injection": injection,
            "token_count": len(injection) // 4, # Rough estimate
            "sources": [] # TODO: specific source IDs
        }

engine = ContextEngine()
