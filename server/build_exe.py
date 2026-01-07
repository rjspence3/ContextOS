import PyInstaller.__main__
import os
import sys

# Helper: helper to ensure we run from the correct directory so 'src' is found
# If running from project root (ContextOS), cd into server
if os.path.exists("server") and os.path.basename(os.getcwd()) != "server":
    print("Switching to server directory for build...")
    os.chdir("server")

PyInstaller.__main__.run([
    'src/main.py',                       # Entry point
    '--name=ContextOS_Server',           # Name of exe
    '--onefile',                         # Single file output
    '--clean',
    
    # HIDDEN IMPORTS: Uvicorn and DBs often get missed by auto-analysis
    '--hidden-import=uvicorn.logging',
    '--hidden-import=uvicorn.loops',
    '--hidden-import=uvicorn.loops.auto',
    '--hidden-import=uvicorn.protocols',
    '--hidden-import=uvicorn.protocols.http',
    '--hidden-import=uvicorn.protocols.http.auto',
    '--hidden-import=uvicorn.lifespan.on',
    '--hidden-import=kuzu',
    '--hidden-import=lancedb',
    '--hidden-import=openai',
    '--hidden-import=tenacity',
])
