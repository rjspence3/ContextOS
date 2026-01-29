import json
import dspy
from dspy.teleprompt import BootstrapFewShot
from extraction.kimball_experts import Artifact, Fact, Dimension, Step, Determination
from extraction.manager import KimballExtractor
import os

# Ensure OpenAI API Key is loaded (ContextOS usually sets this in env)
# We assume dspy is configured elsewhere or we configure it roughly here if needed.
# Since this is a script, likely run in an environment with keys.
# dspy.configure(lm=dspy.OpenAI(model='gpt-3.5-turbo')) # User didn't specify, assuming env or user runs setup.
# But for the script to RUN, it needs config. I'll omit explicit config assuming the user's env has it 
# or I should add a check. Ideally the main app configures it. 
from dotenv import load_dotenv
import os
import dspy

# Load environment variables from .env file (assuming it's in server/.env)
dotenv_path = os.path.join(os.path.dirname(__file__), "../../server/.env")
load_dotenv(dotenv_path)

# Configure DSPy with OpenAI
openai_api_key = os.getenv("OPENAI_API_KEY")
if openai_api_key:
    # dspy > 2.5 uses dspy.LM with 'provider/model' format or just 'model' if litellm is backing it
    dspy.configure(lm=dspy.LM('openai/gpt-3.5-turbo', api_key=openai_api_key))
else:
    print("WARNING: OPENAI_API_KEY not found in environment. DSPy execution will likely fail.")


def load_scenarios(path: str):
    with open(path, 'r') as f:
        return json.load(f)

def validate_kimball_recall(example, pred, trace=None):
    """
    Checks if the expected_recall string exists within the correct output field.
    """
    target_field = example.target_field
    expected_recall = example.expected_recall
    
    # Get prediction for the target expert
    # The pred object from KimballExtractor returns a dict-like or object with attributes
    # The forward method returns a Dict.
    # Ah, dspy Module's forward returns what?
    # In my manager.py, forward returns a Dict used as:
    # return { "structures": ... }
    # But dspy.Module when called returns a Prediction object with keys from the return value of forward IF return value is compatible?
    # No, typically dspy.Module returns what forward returns.
    # However, BootstrapFewShot expects `pred` to be a Prediction object?
    # If KimballExtractor returns a dict, usage in optimization might be tricky if not wrapped in dspy.Prediction.
    # Let's verify manager.py return.
    # "Return: A dictionary with keys: structures, facts, dimensions, process, determinations."
    # To be safe for dspy.teleprompt, the module should return dspy.Prediction(**dict).
    
    # I will handle both Dict and dspy.Prediction just in case.
    if isinstance(pred, dict):
        extracted_data = pred.get(target_field, [])
    else:
        extracted_data = getattr(pred, target_field, [])

    # Convert extracted objects to string for search
    # extracted_data is likely a List of Pydantic models
    if not extracted_data:
        return False
        
    search_space = str([item.model_dump() if hasattr(item, 'model_dump') else str(item) for item in extracted_data])
    
    return expected_recall in search_space

def main():
    # Load Data
    scenarios_path = os.path.join(os.path.dirname(__file__), "../../tests/scenarios_utility.json")
    scenarios = load_scenarios(scenarios_path)
    
    trainset = []
    for s in scenarios:
        # Map Inputs
        chat_log = s.get("user_text", "")
        
        # Determine Target Field
        val_type = s.get("validation_type", "")
        should_contain_artifact = (val_type == "artifact_content") # Inferred logic
        is_sequence = (val_type == "logical_flow") or (val_type == "sequence") # Inferred logic
        
        if should_contain_artifact:
            target_field = "structures"
        elif is_sequence:
            target_field = "process"
        else:
            # Default to facts (could also be determinations)
            target_field = "facts"
            
        example = dspy.Example(
            chat_log=chat_log,
            expected_recall=s.get("expected_recall", ""),
            target_field=target_field
        ).with_inputs("chat_log")
        
        trainset.append(example)

    # Initialize Module
    # We assume 'dspy.configure' is done externally or we rely on defaults.
    # For robust script execution, we usually need an LM.
    # Assuming the user runs this with proper env vars.
    extractor = KimballExtractor()

    # Define Teleprompter
    teleprompter = BootstrapFewShot(
        metric=validate_kimball_recall,
        max_labeled_demos=4,
        max_bootstrapped_demos=4
    )
    
    print(f"Compiling KimballExtractor with {len(trainset)} examples...")
    
    # Compile
    try:
        compiled_extractor = teleprompter.compile(extractor, trainset=trainset)
        
        # Save
        output_path = os.path.join(os.path.dirname(__file__), "../optimized_kimball_prompts.json")
        compiled_extractor.save(output_path)
        print(f"Optimized prompts saved to {output_path}")
        
    except Exception as e:
        print(f"Compilation failed (ensure LM is configured): {e}")

if __name__ == "__main__":
    main()
