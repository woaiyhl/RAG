#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd "$(dirname "$0")" && pwd)"
backend_port="${RAG_BACKEND_PORT:-8000}"
frontend_port="${RAG_FRONTEND_PORT:-5173}"
[[ "$backend_port" =~ ^[0-9]+$ && "$frontend_port" =~ ^[0-9]+$ ]] || { echo "端口必须为数字。" >&2; exit 1; }
pids=()
cleanup() {
  trap - EXIT INT TERM
  set +u # macOS Bash 3 treats an empty declared array as unset under nounset.
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
trap 'exit 130' INT TERM
cd "$project_root/backend"
if [[ ! -d venv ]]; then
  python3 -m venv venv
  venv/bin/python -m pip install -r requirements.txt
fi
venv/bin/python - "$backend_port" "$frontend_port" <<'PY'
import socket, sys
for port in sys.argv[1:]:
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("127.0.0.1", int(port)))
        except OSError:
            raise SystemExit(f"端口 {port} 已被占用，请设置 RAG_BACKEND_PORT / RAG_FRONTEND_PORT。")
PY
venv/bin/python -c 'from app.core.config import settings; from app.seed_demo import seed_demo; seed_demo() if settings.DEMO_MODE else None'
venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$backend_port" &
pids+=("$!")
for attempt in {1..40}; do
  if curl --fail --silent "http://127.0.0.1:$backend_port/api/v1/health" >/dev/null; then break; fi
  kill -0 "${pids[0]}" 2>/dev/null || { echo "后端启动失败。" >&2; exit 1; }
  if [[ "$attempt" == 40 ]]; then echo "后端健康检查超时。" >&2; exit 1; fi
  sleep 1
done
cd "$project_root/frontend"
if [[ ! -d node_modules ]]; then npm ci; fi
VITE_API_PROXY_TARGET="http://127.0.0.1:$backend_port" node node_modules/vite/bin/vite.js --host 127.0.0.1 --port "$frontend_port" --strictPort &
pids+=("$!")
echo "项目首页：http://localhost:$frontend_port/"
echo "问答工作台：http://localhost:$frontend_port/chat"
wait "${pids[@]}"
