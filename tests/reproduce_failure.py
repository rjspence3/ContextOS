import os
import sys
import dspy # To check config

# Configure paths
sys.path.append(os.path.join(os.path.dirname(__file__), "../server"))

from src.ingest.pipeline import IngestionPipeline
from src.api.schemas import IngestRequest, Message

def test_repro():
    print("reproduce_failure.py: Initializing Pipeline...")
    pipeline = IngestionPipeline()
    
    transcript_msgs = [
        Message(role="user", content="Here is the schema mapping:", timestamp="2024-01-01"),
        Message(role="assistant", content="```json\n{\"user_id\": \"pk_001\", \"email\": \"text\"}\n```", timestamp="2024-01-01")
    ]
    
    req = IngestRequest(platform="test", url="http://test", messages=transcript_msgs)
    
    print("Running pipeline.run()...")
    try:
        # Pipeline.run calls _extract_with_llm synchronously for extraction, then queues writing
        job_id = pipeline.run(req)
        print(f"Pipeline ran successfully. Job ID: {job_id}")
        
        # Verify writing (optional, but let's assume if run() works, extraction worked)
    except Exception as e:
        print(f"Pipeline Failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_repro()
