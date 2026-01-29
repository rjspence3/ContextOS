import json
import random
import uuid

def generate_messy_json():
    """Generates deep, nested, annoying JSON structures."""
    return json.dumps({
        "layer_1": {
            "layer_2": [
                {"id": str(uuid.uuid4()), "val": "x" * 100} for _ in range(50)
            ],
            "weird_chars": "ñåéïø \n \t \r" * 10
        }
    })

def create_scenario(index):
    topic = random.choice(["Docker", "Python", "Rust", "Kubernetes", "Quickbase"])
    is_artifact = random.choice([True, False])
    
    # Chaos: Sometimes inject 50KB of text to test token limits
    payload_size = random.choice([1, 10, 100]) 
    noise = "blah " * (100 * payload_size)
    
    scenario = {
        "id": f"stress_{index:04d}_{topic}",
        "description": f"Stress test {index} for {topic} with size {payload_size}x",
        "user_text": f"How do I fix {topic}? {noise}",
        "ai_text": f"Here is the fix for {topic}. {noise}",
        "expected_recall": topic,
        "should_contain_artifact": False
    }

    if is_artifact:
        scenario["ai_text"] += f"\n\nUse this config:\n{generate_messy_json()}"
        scenario["should_contain_artifact"] = True

    return scenario

if __name__ == "__main__":
    print("🚀 Generating 500 stress scenarios...")
    data = [create_scenario(i) for i in range(500)]
    
    with open("tests/scenarios_stress.json", "w") as f:
        json.dump(data, f, indent=2)
    
    print("✅ Created tests/scenarios_stress.json with 500 cases.")
