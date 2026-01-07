
import sys
import os
import asyncio
from dotenv import load_dotenv

# Load env from server/.env
env_path = os.path.join(os.path.dirname(__file__), "../../.env")
load_dotenv(env_path)

# FORCE DB PATH 
os.environ["LANCEDB_DB_PATH"] = "server/data/lancedb"

# Add server/src to path
sys.path.append(os.path.join(os.path.dirname(__file__), "../.."))

from src.ingest.pipeline import pipeline
from src.api.schemas import IngestRequest, Message
from src.features.retrieval import brain

def run_simulation():
    print("--- SIMULATING ARTIFACT INGESTION ---")
    
    transcript = """
You said:
i need a quickbase bucket schema for my csv
ChatGPT said:
use this json:
{
    "30": "Customer PO Number",
    "10": "When Created",
    "32": "MHC Landing Date",
    "20": "Warehouse"
}
    """
    
    req = IngestRequest(
        url="https://chatgpt.com/c/artifact-simulation",
        platform="mock",
        messages=[
            Message(role="user", content="i need a quickbase bucket schema for my csv", timestamp="2026-01-07T10:00:00Z"),
            Message(role="assistant", content=transcript, timestamp="2026-01-07T10:00:05Z")
        ]
    )
    
    try:
        job_id = pipeline.run(req)
        print(f"Ingestion Job Completed: {job_id}")
    except Exception as e:
        print(f"Ingestion Failed: {e}")
        import traceback
        traceback.print_exc()

    print("\n--- TESTING ARTIFACT RECALL ---")
    output = brain.hybrid_search("quickbase bucket schema")
    print(output)

if __name__ == "__main__":
    run_simulation()
