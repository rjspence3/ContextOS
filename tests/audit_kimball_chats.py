import os
import requests
import json
import time
import glob

# CONFIGURATION
DATA_DIR = "tests/real_data"
REPORT_FILE = "tests/kimball_audit_report.md"
API_URL = "http://localhost:8742/api/v1"
DELIMITER = "*********"  # <--- The Magic Separator

def split_episodes(raw_text):
    """Splits a single messy dump into distinct episodes based on the separator."""
    # Split and remove empty chunks
    chunks = [c.strip() for c in raw_text.split(DELIMITER) if c.strip()]
    return chunks

def print_section(f, title, items, icon="🔹"):
    """Helper to print a clean markdown section"""
    if not items: return
    f.write(f"### {icon} {title} ({len(items)})\n")
    for item in items:
        # Check 'name' then 'label'
        name = item.get('name') or item.get('label') or 'Unknown'
        content = item.get('content', 'Unknown')
        meta = item.get('metadata', {})
        
        # Truncate content for display
        snippet = content.replace("\n", " ")[:100] + "..." if len(content) > 100 else content.replace("\n", " ")
        
        if title == "Determinations":
            f.write(f"- **{meta.get('subject', 'Analysis')}**: {meta.get('verdict', 'N/A')}\n")
            f.write(f"  - *Reasoning:* {meta.get('reasoning', 'N/A')}\n")
        elif title == "Artifacts":
            f.write(f"- **{name}** (`{meta.get('type', 'code')}`)\n")
            f.write(f"  - *Snippet:* {snippet}\n")
        else:
            f.write(f"- [{name}] {content}\n")
    f.write("\n")

def run_audit():
    files = glob.glob(os.path.join(DATA_DIR, "*.txt"))
    if not files:
        print(f"⚠️ No files found in {DATA_DIR}.")
        return

    print(f"🕵️‍♂️ Kimball Inspector: Scanning {len(files)} files (Splitting by '{DELIMITER}')...\n")
    
    with open(REPORT_FILE, "w", encoding="utf-8") as report:
        report.write(f"# 🧠 Kimball Brain Audit Report\n")
        report.write(f"**Generated:** {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        for filepath in files:
            filename = os.path.basename(filepath)
            
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()

            # 1. SPLIT EPISODES
            episodes = split_episodes(content)
            print(f"📄 {filename}: Found {len(episodes)} distinct episodes.")

            for i, episode_text in enumerate(episodes):
                episode_id = f"{filename}_part_{i+1}"
                print(f"   > Processing Episode {i+1} ({len(episode_text)} chars)...")
                
                report.write(f"---\n## 📂 Episode: `{episode_id}`\n")
                
                # 2. INGEST (As a distinct session)
                ingest_res = requests.post(f"{API_URL}/ingest", json={
                    "platform": "kimball_audit",
                    "url": f"file://{episode_id}",
                    "messages": [
                        {
                            "role": "user",
                            "content": episode_text,
                            "timestamp": time.strftime('%Y-%m-%dT%H:%M:%S')
                        }
                    ]
                }, headers={"x-api-key": "dev-secret"})

                if ingest_res.status_code != 200:
                    report.write(f"❌ Ingest Failed: {ingest_res.text}\n")
                    continue
                
                # Wait for graph processing (Increased for Chunked Processing)
                time.sleep(60) 

                # 3. RECALL (Fetch ONLY this episode's context)
                # We query specifically for the file URL to get the exact nodes from this chunk
                recall_res = requests.post(f"{API_URL}/recall", json={
                    "query": "summary and artifacts",
                    "filter_url": f"file://{episode_id}" # <--- FILTER BY EPISODE
                }, headers={"x-api-key": "dev-secret"})
                
                data = recall_res.json()
                nodes = data.get("graph_data", {}).get("nodes", [])

                # 4. REPORT CARD
                determinations = [n for n in nodes if n.get('type') == 'Determination']
                artifacts = [n for n in nodes if n.get('type') == 'Artifact']
                facts = [n for n in nodes if n.get('type') == 'Fact']
                
                if not nodes:
                    report.write("*(No structured data extracted)*\n\n")
                else:
                    print_section(report, "Determinations", determinations, "🧠")
                    print_section(report, "Artifacts", artifacts, "📦")
                    print_section(report, "Facts", facts, "ℹ️")

    print(f"\n✅ Audit Complete! Open: {REPORT_FILE}")

if __name__ == "__main__":
    run_audit()
