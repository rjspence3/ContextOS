import dspy
from pydantic import BaseModel, Field
from typing import Literal, List, Optional

# --- Pydantic Data Models ---

class Artifact(BaseModel):
    name: str = Field(..., description="The filename or identifier for the artifact")
    type: Literal["json", "sql", "code", "config", "text"] = Field(..., description="The technical type of the artifact")
    content: str = Field(..., description="The VERBATIM content of the artifact. Do not summarize.")

class Fact(BaseModel):
    event_type: Literal["Decision", "Action", "Error", "Observation"] = Field(..., description="Category of the event")
    description: str = Field(..., description="Concise description of what happened")
    impact: Optional[str] = Field(None, description="Potential consequence or significance of this fact")

class Dimension(BaseModel):
    category: Literal["Environment", "Language", "Person", "Tool", "Project"] = Field(..., description="Contextual category")
    value: str = Field(..., description="The specific tag or entity value")

class Step(BaseModel):
    order: int = Field(..., description="The sequential position in the workflow")
    action: str = Field(..., description="The specific action taken")
    depends_on: Optional[str] = Field(None, description="Reference to a prerequisite step or artifact")

class Determination(BaseModel):
    subject: str = Field(..., description="The topic being analyzed")
    verdict: str = Field(..., description="The final conclusion or status")
    reasoning: str = Field(..., description="Why this conclusion was reached")
    confidence: Literal["High", "Medium", "Low"] = Field(..., description="Assessment of certainty")

# --- DSPy Signatures ---

class StructureExpert(dspy.Signature):
    """
    Extract rigid STRUCTURES (Artifacts) from the text.
    
    CRITICAL RULES:
    1. EXTRACT VERBATIM: Do not summarize. Do not create a list of "what is in the code." 
       Copy the actual code block, JSON object, or SQL query exactly as it appears.
    2. RAW CONTENT: If the input contains a JSON blob, the 'content' field must be that valid JSON string, not a description of it.
    3. NO CHATTER: Ignore the conversation around the code. Just grab the code.
    4. ORPHANS: If the input is just a code file without chat, extract the whole thing as one artifact.
    """
    chat_log = dspy.InputField()
    artifacts = dspy.OutputField(desc="List of raw, executable code/data blocks", type=List[Artifact])

class FactExpert(dspy.Signature):
    """
    Extract discrete FACTS (Events) from the text.
    
    RULES:
    1. IMPLICIT ACTORS: If no "User:" or "AI:" label exists, infer the actor from the text (e.g., questions = User, answers = AI).
    2. CLEAN OUTPUT: Do not use brackets like [[Action]]. Just write the description.
    3. ORPHANS: If the input is a raw log or code dump, record a Fact: "User uploaded raw [Type] file."
    """
    chat_log = dspy.InputField()
    facts = dspy.OutputField(desc="List of transactional events", type=List[Fact])

class DimensionExpert(dspy.Signature):
    """Tag the environment, tools, and people."""
    
    chat_log: str = dspy.InputField(desc="The raw conversation text")
    dimensions: List[Dimension] = dspy.OutputField(desc="List of contextual tags")

class ProcessExpert(dspy.Signature):
    """Map the chronological sequence of steps."""
    
    chat_log: str = dspy.InputField(desc="The raw conversation text")
    process: List[Step] = dspy.OutputField(desc="Ordered list of workflow steps")

class DeterminationExpert(dspy.Signature):
    """Identify root causes, final verdicts, and reasoning. Distinguish between false leads and actual conclusions."""
    
    chat_log: str = dspy.InputField(desc="The raw conversation text")
    determinations: List[Determination] = dspy.OutputField(desc="Synthesized conclusions and verdicts")
