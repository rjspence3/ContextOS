import pytest
from playwright.sync_api import sync_playwright
import requests
import json
import os
import time
from datetime import datetime
from tenacity import retry, stop_after_delay, wait_fixed, retry_if_exception_type

# CONFIGURATION
API_URL = "http://localhost:8742/api/v1"
FIXTURE_PATH = f"file://{os.path.abspath('tests/fixtures/universal_chat.html')}"
LOG_DIR = os.path.abspath("tests/execution_logs")

# Ensure Log Directory Exists
os.makedirs(LOG_DIR, exist_ok=True)

class MemoryNotReady(Exception):
    pass

def load_scenarios():
    # Toggle between standard and stress file based on ENV var
    filename = "tests/scenarios_stress.json" if os.environ.get("STRESS_MODE") else "tests/scenarios.json"
    if os.environ.get("UTILITY_MODE"): filename = "tests/scenarios_utility.json"
    
    with open(filename, "r") as f:
        return json.load(f)

def log_trace(scenario_id, data):
    """
    Writes the full interaction trace to a JSON file.
    Using individual files avoids locking issues with parallel workers.
    """
    filepath = os.path.join(LOG_DIR, f"{scenario_id}.json")
    with open(filepath, "w", encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

@pytest.mark.parametrize("scenario", load_scenarios())
def test_end_to_endingestion(scenario):
    test_start = datetime.now()
    trace = {
        "id": scenario['id'],
        "timestamp": test_start.isoformat(),
        "input_scenario": scenario,
        "steps": {}
    }

    try:
        with sync_playwright() as p:
            # 1. Setup Browser
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(FIXTURE_PATH)
            
            # 2. Inject Data
            page.evaluate(f"""
                () => {{
                    document.getElementById('mock-user').innerText = {json.dumps(scenario['user_text'])};
                    document.getElementById('mock-ai').innerText = {json.dumps(scenario['ai_text'])};
                }}
            """)
            
            # 3. Scrape
            scraped_payload = page.evaluate("""
                () => {
                    const user = document.querySelector('[data-message-author-role="user"]').innerText;
                    const ai = document.querySelector('[data-message-author-role="assistant"]').innerText;
                    const timestamp = new Date().toISOString();
                    return { 
                        platform: "test_suite", 
                        url: window.location.href,
                        messages: [
                            { role: "user", content: user, timestamp: timestamp },
                            { role: "assistant", content: ai, timestamp: timestamp }
                        ]
                    };
                }
            """)
            trace['steps']['scrape'] = scraped_payload

            # 4. Ingest
            ingest_res = requests.post(f"{API_URL}/ingest", json=scraped_payload, headers={"x-api-key": "dev-secret"})
            trace['steps']['ingest_response'] = {
                "status": ingest_res.status_code,
                "body": ingest_res.json() if ingest_res.status_code == 200 else ingest_res.text
            }
            assert ingest_res.status_code == 200

            # 5. Polling Recall
            @retry(stop=stop_after_delay(60), wait=wait_fixed(2), retry=retry_if_exception_type(MemoryNotReady))
            def wait_for_recall():
                res = requests.post(f"{API_URL}/recall", json={"query": scenario['expected_recall']}, headers={"x-api-key": "dev-secret"})
                
                if res.status_code != 200:
                    raise MemoryNotReady(f"Server Error: {res.status_code}")
                
                data = res.json()
                text = data.get("injection_text", "")
                
                # Check for recall match
                if scenario['expected_recall'] not in text:
                    raise MemoryNotReady("Memory not found yet")
                
                return data

            try:
                recall_data = wait_for_recall()
                trace['steps']['recall_result'] = recall_data
                trace['outcome'] = "PASSED"
            except Exception as e:
                trace['error'] = str(e)
                trace['outcome'] = "FAILED"
                pytest.fail(f"Recall timed out or failed: {e}")

            # 6. Artifact Check (if needed)
            if scenario.get('should_contain_artifact'):
                graph_dump = json.dumps(recall_data.get('graph_data', {}))
                if "Artifact" not in graph_dump and "Artifact Found" not in recall_data.get('injection_text', ''):
                    trace['outcome'] = "FAILED_ARTIFACT_MISSING"
                    pytest.fail("Artifact missing")

    except Exception as e:
        trace['outcome'] = "CRASHED"
        trace['error'] = str(e)
        raise e
    finally:
        # ALWAYS write the log, even if test crashes
        trace['duration_seconds'] = (datetime.now() - test_start).total_seconds()
        log_trace(scenario['id'], trace)
