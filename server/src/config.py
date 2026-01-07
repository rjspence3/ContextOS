import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# Global OpenAI Client
# We initialize it here so it can be imported across the app
api_key = os.getenv("OPENAI_API_KEY")
OPENAI_CLIENT = OpenAI(api_key=api_key) if api_key else None
