#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -f backend/.env ]]; then
  echo "缺少 backend/.env，请先按 backend/.env.example 配置运行模式和模型服务。" >&2
  exit 1
fi
docker compose version >/dev/null
compose=(docker compose -f docker-compose.yml)
if [[ -f certs/fullchain.pem && -f certs/privkey.pem ]]; then
  compose+=(-f docker-compose.https.yml)
  echo "使用已安装证书启用 HTTPS。"
else
  echo "尚未安装证书，将启动 HTTP；公开演示前请按部署文档配置 HTTPS。"
fi
"${compose[@]}" config --quiet
"${compose[@]}" build
# Seed embedded Chroma with one writer, after all image builds have succeeded.
"${compose[@]}" stop backend
"${compose[@]}" run --rm --no-deps backend python -c \
  'from app.core.config import settings; from app.seed_demo import seed_demo; seed_demo() if settings.DEMO_MODE else print("自用模式：保留现有知识库。")'
"${compose[@]}" up -d --wait --wait-timeout 180
"${compose[@]}" exec -T backend python -c \
  'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8000/api/v1/health", timeout=10).read().decode())'
echo "容器与健康检查通过。请继续验证实际域名下的问答、历史记录和引用预览。"
