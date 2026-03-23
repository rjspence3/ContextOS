import os
import anthropic
from dotenv import load_dotenv

load_dotenv()

# Global Anthropic Client
# We initialize it here so it can be imported across the app
api_key = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_CLIENT = anthropic.Anthropic(api_key=api_key) if api_key else None
