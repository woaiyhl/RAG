# RAG Knowledge 部署与公开演示

## 1. 准备运行环境

服务器需已安装 Docker Engine 与 Docker Compose v2，开放所用 HTTP / HTTPS 端口。部署脚本不会安装 Docker、修改镜像源或重启宿主机 Docker 服务。

进入项目目录，首次配置：

```bash
cp backend/.env.example backend/.env
```

编辑服务器上的 `backend/.env`，填写已有服务商的 API 地址、聊天与嵌入模型和凭据。公开演示设置：

```dotenv
DEMO_MODE=true
USE_MOCK_RAG=false
DEMO_VISITOR_DAILY_LIMIT=10
DEMO_DAILY_LIMIT=100
DEMO_MAX_OUTPUT_TOKENS=800
DEMO_COOKIE_SECURE=true
```

HTTP 本地验收时设 `DEMO_COOKIE_SECURE=false`；正式域名使用 HTTPS 后设置为 `true`。演示问题长度为 1～2000 字符；额度按 UTC 自然日重置，已接受的失败或中断请求也计数。自用模式不增加这些演示限制。

## 2. 数据隔离与首次导入

默认挂载两个目录：

| 主机目录 | 容器目录 | 用途 |
|---|---|---|
| `backend/data` | `/app/data` | 原有自用数据库、索引和上传文档 |
| `backend/demo_data` | `/app/demo_data` | 公开演示数据、Cookie 签名密钥、额度 |

开启演示模式后默认只访问第二个目录。不要将演示 `DATA_DIRECTORY` 指向自用数据。若需要自定义容器目录，须同时提供对应持久化挂载。

`deploy.sh` 在演示模式下导入 `backend/demo/` 三篇虚构资料。导入会调用真实嵌入服务；已导入且未变更的文件会跳过。失败的记录可再次导入，避免重复插入残留向量。嵌入配置变化时应指定新目录重新建库。

无 API 演示可设置 `USE_MOCK_RAG=true`。界面始终标注模拟状态；切回真实模型时使用新的数据目录。模拟结果不能作为 RAG 质量评测。

## 3. 域名与 HTTPS

将自己的域名解析到服务器，并通过证书服务配置该域名的有效证书：

```text
certs/fullchain.pem
certs/privkey.pem
```

然后运行：

```bash
bash deploy.sh
```

脚本发现这两个文件时，自动合并 `docker-compose.https.yml`，启用 HTTPS 和 HTTP 跳转。未安装证书时使用基础 HTTP 配置，方便先验收容器，不会因为找不到证书导致 Nginx 启动失败。

Nginx 对 `/api/` 关闭流式响应缓冲和缓存，读取超时为 180 秒；上传体积上限为 25 MB。`/chat` 等前端路由使用 SPA 回退。

默认占用主机 80 / 443。调整端口的本地验收示例：

```bash
RAG_HTTP_PORT=8088 bash deploy.sh
```

## 4. 部署顺序与验证范围

1. 校验 Compose 配置并完成镜像构建。
2. 停止当前项目后端，保证嵌入式 Chroma 导入期间只有一个写入进程。
3. 按运行模式初始化演示资料或保留自用知识库。
4. 启动服务并等待后端与网关健康检查。
5. 输出后端健康接口结果。

后端健康接口为 `/api/v1/health`：验证 SQLite 查询；演示模式还要求有处理完成的示例资料。它不调用模型，因此不会把余额、网络或回答质量问题伪装成已经验收。

最终在实际域名手工验证：

- 首页与 `/chat` 可直接访问，页面无模拟状态误标。
- 一次示例提问、多轮追问、刷新后的历史记录正常。
- 来源片段与原文预览可以打开。
- 两个独立浏览器会话无法查看或修改彼此的聊天。
- 演示文档无法通过 API 上传或删除。

## 5. 自动部署

`.github/workflows/ci.yml` 执行前端测试和构建、后端安全隔离的回归测试及部署配置检查。

`.github/workflows/deploy.yml` 沿用原来的 `main`、`master`、`dev`、`feature/**` 推送触发范围，也支持手动执行。部署必须等待 CI 成功，全站发布串行进行。

现有连接配置继续使用 `REMOTE_PASSWORD` Secret；可通过仓库变量 `DEPLOY_HOST`、`DEPLOY_USER` 指定服务器和账号。目标目录仍为 `/root/rag-project`，使用其他目录时同步调整工作流。

CI 发布包排除运行数据、证书与 `.env`，解压后执行 `deploy.sh`。首次部署前需在目标目录准备服务器自己的 `backend/.env`。

本轮修改代码不会自行推送或触发远端部署；向上述分支推送后会触发发布。

## 6. 手动同步

```bash
bash deploy_to_remote.sh
```

默认目标沿用已有服务器。可用 `RAG_REMOTE_HOST`、`RAG_REMOTE_USER`、`RAG_REMOTE_DIRECTORY` 覆盖。脚本检查远端 Docker / Compose 与 `.env`，再同步源码并部署；不会上传本地凭据或覆盖数据和证书，也不执行 `rsync --delete`。

## 7. 日志、备份与故障处理

```bash
docker compose logs --tail=100 backend frontend
docker compose ps
```

使用 HTTPS 时，后续 Compose 操作也应带上相同的两个 `-f` 文件。备份前暂停写入或停止后端，将 SQLite、Chroma、uploads 和演示签名密钥作为同一批次备份；`data` 与 `demo_data` 分开归档。

| 现象 | 检查 |
|---|---|
| 网关 502 | 后端日志、健康接口、容器网络和监听端口 |
| 健康检查提示示例未初始化 | 查看导入错误与模型配置，修复后重新执行部署 |
| HTTPS 校验失败 | 域名、证书有效期、完整证书链与挂载路径 |
| 刷新页面看不到原会话 | Cookie 是否保留、HTTPS 下 Secure 配置是否正确、签名密钥是否持久化 |
| 429 | 演示访客或全站今日额度已用完 |
| 更换嵌入配置后导入被拒绝 | 使用新数据目录重建索引 |

镜像构建或初始化失败时脚本返回非零，不会宣称部署成功。构建阶段会保留旧服务；进入数据初始化后失败可能使后端暂时停止，应修复配置后重跑，或使用已验证版本和一致数据备份恢复。
