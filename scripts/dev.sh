#!/usr/bin/env sh
set -eu
python -m mcp_server.server &
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
