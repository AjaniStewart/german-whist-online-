# German Whist — backend

Pure rules engine (`german_whist.rules`) plus a FastAPI WebSocket server.

```bash
uv sync --extra dev
uv run pytest
uv run uvicorn german_whist.server:app --reload
```
