import logging
import json
from dspy import Prediction
from extraction.kimball_experts import Artifact, Fact, Dimension, Step, Determination
from extraction.adapter import KimballAdapter

# Configure basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_adapter():
    print("--- Testing KimballAdapter ---")

    # 1. Create a mock Kimball Output (Simulating what KimballExtractor returns)
    # Note: manager.py returns a Dict, but let's assume worst case or robust case inputs.
    
    kimball_output = {
        "structures": [
            Artifact(name="config.json", type="json", content='{"timeout": 30}'),
            Artifact(name="main.py", type="code", content='print("Hello World")')
        ],
        "facts": [
            Fact(event_type="Action", description="User updated config", impact="System restart required"),
            Fact(event_type="Error", description="Connection refused", impact=None)
        ],
        "dimensions": [
            Dimension(category="Person", value="Rob"),
            Dimension(category="Tool", value="VS Code"),
            Dimension(category="Environment", value="Production")
        ],
        "process": [
            # Intentionally out of order to test sorting
            Step(order=2, action="Restart Server", depends_on="Update Config"),
            Step(order=1, action="Update Config", depends_on=None),
            Step(order=3, action="verify_health", depends_on="Restart Server")
        ],
        "determinations": [
            Determination(subject="Root Cause", verdict="Misconfiguration", reasoning="Timeout was too low", confidence="High"),
            Determination(subject="Next Step", verdict="Deploy", reasoning="Fix is verified", confidence="Medium")
        ]
    }

    print("\n[Input] Mock Kimball Data:")
    for k, v in kimball_output.items():
        print(f"  {k}: {len(v) if isinstance(v, list) else v}")

    # 2. Run Adapter
    print("\n[Action] Running Adapter...")
    result = KimballAdapter.adapt(kimball_output)

    # 3. Analyze Result
    print("\n[Output] ExtractionResult:")
    
    # Artifacts
    print(f"\n  Artifacts ({len(result.artifacts)}):")
    for a in result.artifacts:
        print(f"    - ID: {a.id} | Name: {a.name} | Type: {a.type} | Content: {a.content[:20]}...")
        if a.name == "config.json" and a.type == "json" and 'timeout' in a.content:
             print("      [PASS] structure -> artifact mapping verified.")
        else:
             if a.name == "config.json": print("      [FAIL] Content/Type mismatch.")

    # Entities (Dimensions + Process Steps)
    print(f"\n  Entities ({len(result.entities)}):")
    # We expect 3 dimensions + 3 process steps = 6 entities
    step_entities = [e for e in result.entities if e.type == "Step"]
    dim_entities = [e for e in result.entities if e.type != "Step"]
    
    print(f"    - Dimensions: {len(dim_entities)}")
    for e in dim_entities:
        print(f"      - {e.type}: {e.name} (ID: {e.id})")
        
    print(f"    - Steps: {len(step_entities)}")
    for e in step_entities:
        print(f"      - {e.name} (ID: {e.id})")
        # Check properties
        if "action" not in e.properties:
            print("      [FAIL] Missing 'action' property in Step entity.")

    if len(step_entities) == 3:
        print("      [PASS] Process steps mapped to Entities.")
        # Verify ordering logic in adapter (Sorts by order)
        orders = [e.properties['order'] for e in step_entities]
        if orders == [1, 2, 3]:
             print("      [PASS] Steps sorted correctly by order.")
        else:
             print(f"      [FAIL] Step sort order: {orders}")
    else:
        print("      [FAIL] Incorrect number of step entities.")

    # Relationships
    print(f"\n  Relationships ({len(result.relationships)}):")
    for r in result.relationships:
        print(f"    - {r.from_id} -> {r.to_id} ({r.type})")
    
    # We expect linking between steps: 1->2, 2->3. So 2 relationships.
    if len(result.relationships) == 2:
        print("      [PASS] Process flow linked correctly.")
    else:
         print("      [FAIL] Unexpected relationship count (expected 2 for 3 linear steps).")

    # Facts
    print(f"\n  Facts ({len(result.facts)}):")
    # 2 Facts + 2 Determinations = 4 Facts
    for f in result.facts:
        print(f"    - [{f.confidence}] {f.claim}")
    
    if len(result.facts) == 4:
         print("      [PASS] Facts and Determinations merged correctly.")
    else:
         print(f"      [FAIL] Expected 4 facts, got {len(result.facts)}.")

if __name__ == "__main__":
    test_adapter()
