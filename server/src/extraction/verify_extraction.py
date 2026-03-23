import os
import dspy
from dotenv import load_dotenv
from extraction.manager import KimballExtractor
import json

# 1. Setup Environment
dotenv_path = os.path.join(os.path.dirname(__file__), "../../.env")
load_dotenv(dotenv_path)

api_key = os.getenv("ANTHROPIC_API_KEY")
if not api_key:
    raise ValueError("ANTHROPIC_API_KEY not found")

dspy.configure(lm=dspy.LM('anthropic/claude-haiku-3-5', api_key=api_key))

# 2. Load the Module
extractor = KimballExtractor()
# Prompts are now auto-loaded by KimballExtractor.__init__

# 3. Define Test Input (from scenario util_003_raw_code)
test_input = """
User: Here is the schema mapping:
AI: ```json
{"user_id": "pk_001", "email": "text"}
```
"""

# 4. Run Extraction
print("\n--- Input Chat Log ---")
print(test_input.strip())
print("\n--- Running Kimball Extractor ---")

result = extractor(chat_log=test_input)

# 5. Display Results
# The result from forward() is a Dict.
# But dspy.Module returns a Prediction object if we call it directly?
# Wait, my manager.py 'forward' returns a Dict. 
# dspy.Module.__call__ usually wraps the output of forward into a Prediction if forward returns kwargs?
# If forward returns a Dict, dspy might wrap it or return it as is.
# Let's inspect 'result'.

def pretty_print_models(label, data):
    print(f"\n[{label}]")
    if not data:
        print("  (None)")
        return
    for item in data:
        print(f"  - {item}")

# Accessing keys from the Dict returned by forward
# NOTE: If dspy wraps it in Prediction, we access via attributes.
# If it returns the plain dict, we access via ["key"].
# I'll try attribute access first (dspy standard), or fallback to dict.

try:
    structures = getattr(result, "structures", result.get("structures"))
    facts = getattr(result, "facts", result.get("facts"))
    dimensions = getattr(result, "dimensions", result.get("dimensions"))
    process = getattr(result, "process", result.get("process"))
    determinations = getattr(result, "determinations", result.get("determinations"))
    
    pretty_print_models("STRUCTURES", structures)
    pretty_print_models("FACTS", facts)
    pretty_print_models("DIMENSIONS", dimensions)
    pretty_print_models("PROCESS", process)
    pretty_print_models("DETERMINATIONS", determinations)

except Exception as e:
    print(f"Error parsing result: {e}")
    print(f"Raw Result Type: {type(result)}")
    print(f"Raw Result: {result}")
