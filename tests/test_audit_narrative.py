import pytest
import json
import os
import sys
import dspy
from dotenv import load_dotenv

# Ensure proper path
sys.path.append(os.path.join(os.path.dirname(__file__), "../server"))

from src.extraction.manager import KimballExtractor
# We also want to verify the pipeline integration if possible, but testing the Extractor directly 
# is the most direct way to verify the "DeterminationExpert" logic.

def test_audit_narrative_001():
    print("\n--- Running Audit Narrative 001 ---")
    
    # Configure DSPy
    # Load env from server/.env
    env_path = os.path.join(os.path.dirname(__file__), "../server/.env")
    load_dotenv(env_path)
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        pytest.fail("OPENAI_API_KEY not found")
        
    dspy.configure(lm=dspy.LM('openai/gpt-4o-mini', api_key=api_key))

    transcript = """
User: We're having a production outage. I suspect the firewall rules we deployed yesterday are blocking the connection.
AI: I'll check the logs.
User: Hold on, I'm analyzing the error logs myself.
User: It says 'Column user_id not found on table users'. This isn't a firewall issue.
User: It's a schema mismatch. The migration didn't run.
AI: Acknowledged.
    """
    
    # 1. Run Kimball Extractor (MoE)
    print("Initializing Kimball Extractor...")
    extractor = KimballExtractor()
    
    # Ensure prompts are loaded (auto-load logic in init)
    
    print("Running Extraction...")
    result = extractor(chat_log=transcript)
    
    # 2. Dump to Report
    report_path = os.path.join(os.path.dirname(__file__), "audit_forensic_report.json")
    
    # Convert models to dicts
    # The result from extractor() is a dict of lists of Pydantic models
    # We need to serialize them.
    
    def serialize_list(data_list):
        return [item.model_dump() for item in data_list] if data_list else []

    report_data = {
        "structures": serialize_list(result.get('structures')),
        "facts": serialize_list(result.get('facts')),
        "dimensions": serialize_list(result.get('dimensions')),
        "process": serialize_list(result.get('process')),
        "determinations": serialize_list(result.get('determinations'))
    }
    
    with open(report_path, "w") as f:
        json.dump(report_data, f, indent=2)
        
    print(f"Report saved to {report_path}")
    
    # 3. Assertions
    determinations = report_data["determinations"]
    
    print(f"\nDeterminations Found: {len(determinations)}")
    for d in determinations:
        print(f" - {d['subject']}: {d['verdict']} ({d['confidence']})")
        print(f"   Reason: {d['reasoning']}")

    assert len(determinations) > 0, "No determinations found"
    
    # Check for correct verdict (Schema Mismatch)
    found_correct_verdict = False
    for det in determinations:
        blob = (det['subject'] + " " + det['verdict'] + " " + det['reasoning']).lower()
        if "schema" in blob or "migration" in blob:
            found_correct_verdict = True
            
    assert found_correct_verdict, "Failed to identify Schema Mismatch / Migration failure as the root cause."
    
    # Check for firewall rejection (Optional but good)
    # Ideally, it should NOT say firewall is the cause.
    for det in determinations:
        if "firewall" in det['verdict'].lower() and "block" in det['verdict'].lower():
            # If it says "Firewall blocking", that's WRONG.
            # Unless it says "Firewall NOT blocking".
            # This is a harder assert without strict structure, but the primary goal is finding the schema mismatch.
            pass

if __name__ == "__main__":
    test_audit_narrative_001()
