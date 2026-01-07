# server/scripts/seed_db.py
import sys
import os
import json
import logging
from unittest.mock import MagicMock

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import AFTER path fix
from src.ingest.pipeline import pipeline
from src.api.schemas import IngestRequest, Message

# 1. Authentic Transcript
transcript = [
    Message(role="user", content="Hey pipeline, let's track a new initiative called 'Project Chimera'.", timestamp="2024-01-01T10:00:00Z"),
    Message(role="assistant", content="Sure, what's the goal?", timestamp="2024-01-01T10:00:05Z"),
    Message(role="user", content="It's a stealth startup mode for the new mobile app. Status is 'Planning'. Deadline Oct 2024.", timestamp="2024-01-01T10:01:00Z"),
    Message(role="assistant", content="Got it. Who is leading it?", timestamp="2024-01-01T10:01:30Z"),
    Message(role="user", content="Sarah Connor is the Lead. I'll be the Sponsor. Also, we need to hire a designer.", timestamp="2024-01-01T10:02:00Z"),
    Message(role="user", content="IMPORTANT: The budget is capped at $50k for Q1.", timestamp="2024-01-01T10:02:30Z")
]

# 2. Mock Extraction (High Quality)
mock_extraction_json = {
    "entities": [
        {"id": "p1", "type": "Project", "name": "Project Chimera", "properties": {"status": "Planning", "deadline": "Oct 2024", "description": "Stealth startup mode for new mobile app"}},
        {"id": "p2", "type": "Person", "name": "Sarah Connor", "properties": {"role": "Lead"}},
        {"id": "p3", "type": "Person", "name": "User", "properties": {"role": "Sponsor"}},
        {"id": "e1", "type": "Event", "name": "Hire Designer", "properties": {"type": "Hiring", "status": "Task"}}
    ],
    "relationships": [
        {"from_id": "p2", "to_id": "p1", "type": "WORKS_ON", "properties": {"role": "Lead"}},
        {"from_id": "p3", "to_id": "p1", "type": "WORKS_ON", "properties": {"role": "Sponsor"}},
        {"from_id": "p1", "to_id": "e1", "type": "HAS_TASK", "properties": {}}
    ],
    "facts": [
        {"claim": "Project Chimera budget is capped at $50k for Q1.", "confidence": 1.0},
        {"claim": "Sarah Connor is leading Project Chimera.", "confidence": 0.98}
    ]
}

import shutil

def seed():
    print("🌱 Seeding ContextOS Database...")
    
    # MOCK LLM (unless real key exists)
    if not os.getenv("OPENAI_API_KEY"):
        print("   -> No API Key found. Using Mock LLM & Embeddings.")
        
        # Mock Completion
        mock_response = MagicMock()
        mock_response.choices[0].message.content = json.dumps(mock_extraction_json)
        pipeline._client = MagicMock()
        pipeline._client.chat.completions.create.return_value = mock_response
        
        # Mock Embeddings (LanceDB)
        # Create 1536-dim float vectors
        print("   -> Mocking Embeddings...")
        mock_ef = MagicMock()
        mock_ef.compute_source_embeddings.side_effect = lambda docs: [[0.001] * 1536 for _ in docs]
        mock_ef.compute_query_embeddings.side_effect = lambda docs: [[0.001] * 1536 for _ in docs]
        pipeline.lancedb.func = mock_ef
    else:
        print("   -> 🔑 API Key found! Using REAL OpenAI calls.")

    # Run Ingestion
    print(f"   -> Ingesting {len(transcript)} messages...")
    req = IngestRequest(platform="script", url="local://seed", messages=transcript)
    job_id = pipeline.run(req)
    print(f"✅ Job Completed: {job_id}")
    
    print("\n🔎 Verifying Data...")
    
    # 1. Check Graph (Kuzu)
    print("   -> Querying KuzuDB for 'Project Chimera'...")
    try:
        res = pipeline.kuzu.execute("MATCH (n:Project) WHERE n.name = 'Project Chimera' RETURN n.name, n.status, n.deadline")
        if res.has_next():
            row = res.get_next()
            print(f"      Found: {row}")
        else:
            print("      ❌ Project NOT found in Graph")
    except Exception as e:
        print(f"      ❌ Kuzu Error: {e}")

    # 2. Check Vector (LanceDB)
    print("   -> Querying LanceDB for 'Budget'...")
    try:
        # Note: If mocked, vector search is trivial/random, but we check presence
        # We need to query the table directly
        tbl = pipeline.lancedb.table
        print(f"      Table rows: {len(tbl)}")
        
        # Simple search
        # If mocked, we must mock the query embedding too (handled above)
        results = pipeline.lancedb.query("budget", n_results=1)
        if results:
            print(f"      Found Fact: {results[0]['text']}")
        else:
            print("      ❌ No Facts found in Vector DB")
            
    except Exception as e:
        print(f"      ❌ LanceDB Error: {e}")

if __name__ == "__main__":
    seed()
