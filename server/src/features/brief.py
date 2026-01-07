import kuzu
from datetime import datetime, timedelta, timezone
from src.extraction.prompts import MORNING_BRIEF_PROMPT
from src.config import OPENAI_CLIENT
from src.db.kuzu_client import get_kuzu_client

def generate_brief(hours=24):
    # TODO: Roadmap item - Cache the generated brief to avoid API costs if generated < 1 hour ago.
    client = get_kuzu_client()
    
    # 1. Calculate the "Since" timestamp
    since_date = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    
    nodes = []
    
    # helper for safe iteration
    def collect_updates(query, update_format):
        try:
            results = client.execute(query)
            while results.has_next():
                row = results.get_next()
                # format using the row content
                nodes.append(update_format(row))
        except Exception:
            # Table might not exist yet or other query error, ignore
            pass

    # 2. Query for New Nodes (The "News")
    
    # Artifacts: RETURN n.name, n.content
    collect_updates(
        f"MATCH (n:Artifact) WHERE n.created_at >= '{since_date}' RETURN n.name, n.content",
        lambda r: f"- [Artifact] {r[0]}: {r[1][:100]}..." if r[1] else f"- [Artifact] {r[0]}"
    )

    # Facts: RETURN n.claim
    collect_updates(
        f"MATCH (n:Fact) WHERE n.created_at >= '{since_date}' RETURN n.claim",
        lambda r: f"- [Fact] {r[0]}"
    )
    
    # Events: RETURN n.name, n.description
    collect_updates(
        f"MATCH (n:Event) WHERE n.created_at >= '{since_date}' RETURN n.name, n.description",
        lambda r: f"- [Event] {r[0]}: {r[1]}" if r[1] else f"- [Event] {r[0]}"
    )

    if not nodes:
        return "Nothing significant happened in the recorded context."

    # 3. LLM Synthesis (The "Newscaster")
    raw_text = "\n".join(nodes)
    
    if not OPENAI_CLIENT:
        return "OpenAI Client not available. Here are the raw updates:\n" + raw_text

    response = OPENAI_CLIENT.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": MORNING_BRIEF_PROMPT},
            {"role": "user", "content": f"Summarize these changes:\n{raw_text}"}
        ]
    )
    
    return response.choices[0].message.content
