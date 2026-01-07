# ContextOS ("The Brain")

An Active Memory Operating System that transforms AI interactions from stateless chats into continuous, evolving relationships.

## Project Structure
- `server/`: Python FastAPI backend with KuzuDB (Graph) and LanceDB (Vector).
- `extension/`: Chrome Extension for scraping chat context (Claude/ChatGPT).

## Prerequisites
- Python 3.11+
- Chrome Browser

## Installation

### 1. Server Setup
```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configuration
Create a `.env` file in `server/`:
```bash
OPENAI_API_KEY=sk-your-key-here
SERVER_PORT=8742
```

### 3. Extension Setup
1. Open Chrome and navigate to `chrome://extensions`.
2. Enable "Developer mode" (top right).
3. Click "Load unpacked".
4. Select the `extension/` directory.

## Usage

### Running the Brain
Start the local server:
```bash
cd server
source .venv/bin/activate
python src/main.py
```
You should see: `INFO: Uvicorn running on http://127.0.0.1:8742`.

### Ingesting Context
1. Open [Claude.ai](https://claude.ai) or [ChatGPT](https://chatgpt.com).
2. Have a conversation.
3. **Manual Sync**: Right-Click anywhere on the page and select **"Ingest to ContextOS"**.
4. **Visual Feedback**:
   - ✅ **Green Badge**: Sync Successful.
   - ❗ **Red Badge**: Server Error (Check logs).
   - **ERR**: Connection Failed (Is server running?).

*Note: The extension also periodically checks for inactivity (10 mins) to auto-sync.*

### Retrieving Context (For Agents)
Query the local API to get context for your agent:

```bash
curl http://localhost:8742/api/v1/context?agent_type=general
```

**Response:**
```xml
<context_injection>
  <active_projects>
    - Project Phoenix (high)
  </active_projects>
  <recent_facts>
    - User is rewriting legacy auth system.
  </recent_facts>
</context_injection>
```

## Architecture
- **Graph DB**: KuzuDB (`server/data/context_graph.kuzu`)
- **Vector DB**: LanceDB (`server/data/lancedb`)
- **Privacy**: All data stored locally in `./data`. API keys used only for extraction.

## Troubleshooting
- **Extension Errors?** If you see connection errors or "Receiving end does not exist", please **Reload** the extension in `chrome://extensions` to apply the latest patches.
