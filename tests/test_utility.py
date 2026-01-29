import pytest
import requests
import json
import time

API_URL = "http://localhost:8742/api/v1"
HEADERS = {"x-api-key": "dev-secret"}

def load_utility_scenarios():
    with open("tests/scenarios_utility.json", "r") as f:
        return json.load(f)

@pytest.mark.parametrize("scenario", load_utility_scenarios())
def test_memory_utility(scenario):
    print(f"\n🧠 Testing Utility: {scenario['description']}")
    
    # 1. Ingest (Simulated)
    # 1. Ingest (Simulated)
    # Using ISO format for timestamp as required by schema
    timestamp = "2026-01-07T12:00:00Z"
    payload = {
        "platform": "test_utility",
        "url": "http://utility-test",
        "messages": [
            {"role": "user", "content": scenario['user_text'], "timestamp": timestamp},
            {"role": "assistant", "content": scenario['ai_text'], "timestamp": timestamp}
        ]
    }
    requests.post(f"{API_URL}/ingest", json=payload, headers=HEADERS)
    
    # 2. Wait for processing (Quality takes a moment)
    time.sleep(12) 
    
    # 3. Recall
    res = requests.post(f"{API_URL}/recall", json={"query": scenario['expected_recall']})
    data = res.json()
    injection_text = data.get("injection_text", "")
    graph_data = data.get("graph_data", {})

    # 4. Strict Validation Logic
    
    # Check A: The Needle (Did we lose the detail?)
    if scenario['expected_recall'] not in injection_text:
        pytest.fail(f"❌ COMPRESSION LOSS: Searched for '{scenario['expected_recall']}' but it was compressed away.\nResult: {injection_text}")
    
    # Check B: The Artifact (Did we turn code into text?)
    if scenario['validation_type'] == "artifact_content":
        found_artifact = False
        for node in graph_data.get("nodes", []):
            if node["type"] == "Artifact" and scenario['expected_recall'] in node["content"]:
                found_artifact = True
                break
        
        if not found_artifact:
            pytest.fail("❌ FORMAT LOSS: JSON/Code was summarized into text instead of stored as an Artifact node.")

    # Check C: The Sequence (Did we flatten the list?)
    if scenario['validation_type'] == "logical_flow":
        # We look for arrows in the injection text or graph links
        # Simple text check: does "Stop" appear before "Restart"?
        pos_1 = injection_text.find("Stop")
        pos_2 = injection_text.find("Restart")
        
        if pos_1 == -1 or pos_2 == -1:
            pytest.fail("❌ CONTENT LOSS: Steps missing.")
        if pos_1 > pos_2:
            pytest.fail(f"❌ LOGIC LOSS: Sequence scrambled. 'Restart' appeared before 'Stop'.")

    print(f"✅ PASSED: {scenario['id']} - Utility Confirmed.")
