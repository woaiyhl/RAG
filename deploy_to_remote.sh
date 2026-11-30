#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
remote_host="${RAG_REMOTE_HOST:-47.96.23.187}"
remote_user="${RAG_REMOTE_USER:-root}"
project_dir="${RAG_REMOTE_DIRECTORY:-/root/rag-project}"
[[ "$project_dir" =~ ^/[a-zA-Z0-9_./-]+$ ]] || { echo "远端目录必须是无空格的绝对路径。" >&2; exit 1; }
remote_target="${remote_user}@${remote_host}"
# Provision Docker/Compose and server .env separately; never restart the host daemon.
ssh "$remote_target" "docker compose version >/dev/null && mkdir -p '$project_dir' && test -f '$project_dir/backend/.env'"
rsync -avz \
  --exclude='.git/' --exclude='node_modules/' --exclude='venv/' --exclude='.venv/' \
  --exclude='__pycache__/' --exclude='.pytest_cache/' --exclude='dist/' \
  --exclude='backend/data/' --exclude='backend/demo_data/' --exclude='certs/' \
  --exclude='backend/evaluation/results/' \
  --exclude='.env' --exclude='.env.local' --exclude='*.log' \
  ./ "$remote_target:$project_dir/"
ssh "$remote_target" "cd '$project_dir' && bash deploy.sh"
echo "部署与健康检查完成；请使用正式域名验证真实问答。"
