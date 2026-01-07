# Changelog

## [v1.2-rc1] - 2026-01-07

### Added
- **Morning Brief**: Implemented logic to synthesize recent graph updates (Artifacts, Facts, Events) into a daily summary using OpenAI GPT-4o.
  - *Note: Caching logic is currently a roadmap item (not yet active).*
- **Graph Traversal**: Fixed `hasNext()` iteration bug in KuzuDB client (`src/features/brief.py` and `src/db/kuzu_client.py`).
- **Clean State**: "Zombie Schema" risk mitigated by enforcing clean data directory on startup.

### Security
- **API Key**: Enforced validation for all endpoints (ingest & recall).
