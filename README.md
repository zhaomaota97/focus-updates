<p align="center">
  <img src="https://raw.githubusercontent.com/zhaomaota97/focus-infra/main/docs/assets/banner-focus-updates.png" alt="focus-updates" width="100%" />
</p>

# focus-updates · 自建 OTA 更新服务

<p align="center">
  <b>不依赖 Expo 云的热更新服务端，多应用共用一套</b><br/>
  <sub>Python 3.12 · FastAPI · Expo Updates Protocol v1 / v0 · OSS + CDN</sub>
</p>

<p align="center">
  <a href="https://github.com/zhaomaota97/focus-updates/actions/workflows/deploy.yml"><img alt="ci" src="https://github.com/zhaomaota97/focus-updates/actions/workflows/deploy.yml/badge.svg?branch=main" /></a>
  <a href="https://github.com/zhaomaota97/focus-updates/commits/main"><img alt="last commit" src="https://img.shields.io/github/last-commit/zhaomaota97/focus-updates?color=3da639" /></a>
  <img alt="stack" src="https://img.shields.io/badge/stack-FastAPI-1f3a5f" />
  <img alt="license" src="https://img.shields.io/badge/license-MIT-3da639" />
  <img alt="deploy" src="https://img.shields.io/badge/deploy-ACR%20%2B%20Traefik-2496ed" />
  <a href="https://github.com/zhaomaota97/focus-infra/blob/main/docs/ECOSYSTEM.md"><img alt="ecosystem" src="https://img.shields.io/badge/eco-Focus%20Suite-6f42c1" /></a>
  <a href="https://github.com/zhaomaota97/focus-updates/stargazers"><img alt="stars" src="https://img.shields.io/github/stars/zhaomaota97/focus-updates?style=social" /></a>
</p>

> **本仓库是 [Focus 生态](https://github.com/zhaomaota97/focus-infra/blob/main/docs/ECOSYSTEM.md) 的一部分**：
> 统一账号（focus-auth）· 统一部署（focus-infra）· 统一分发（OSS + CDN）· 统一 AI 能力（focus-llm）。
>
> 📚 生态总览 → [ECOSYSTEM.md](https://github.com/zhaomaota97/focus-infra/blob/main/docs/ECOSYSTEM.md)

> **文档约定**：`updates.example.com`、`caixin.example.com` 等均为占位符；文中不出现服务器地址与任何密钥。

---

## ✨ 特性

- **自建 OTA 服务器**：实现 Expo Updates 协议，不依赖 Expo 云，代码约 300 行（单文件 `main.py`）。
- **同时支持 protocol 1 与 protocol 0**：新客户端给 `multipart/mixed`（含 `manifest` part），
  老客户端给纯 JSON——**按请求头协商，同一个进程两套响应**。
- **多应用共用一个服务**：`/manifest` 走默认应用，`/<app>/manifest` 走指定应用（如 `/recall/manifest`）。
- **资源可切到 CDN**：配 `CDN_BASE` 后 manifest 里的 `launchAsset` / `assets` 全部指向 CDN，
  2.4 MB 的 Hermes 包不再占 ECS 带宽。
- **任意路径都能拿到 manifest**：expo-updates 客户端请求的是 `updates.url` **本身**，不是 `/manifest`，
  更不是 `/--manifest`；任何带 `expo-*` 头的路径都按 manifest 处理。
- **manifest id 是标准 UUID**：客户端会 `UUID.fromString(id)`，裸 hash 会让更新被静默丢弃。
- **零数据库**：manifest 由 `metadata.json` 现场生成，资源是静态文件挂载，重启即恢复。
- **只读数据卷**：容器把 `/srv/updates` 只读挂到 `/data`，发布由 CI 写宿主机目录完成。

## 🧭 生态位

整套系统长这样（本仓库用 **粗体** 标出）：

```mermaid
flowchart LR
    C["caixin-app / recall-app<br/>expo-updates 客户端"] --> T["Traefik<br/>focus-infra"]
    T --> S["<b>focus-updates</b><br/>FastAPI :8080"]
    T --> A["focus-auth<br/>统一账号"]
    T --> L["focus-llm<br/>AI 网关"]
    S --> F[("宿主机 /srv/updates<br/>只读挂载 /data")]
    S -. "manifest 里的资源 URL" .-> CDN["OSS + CDN<br/>ota/&lt;app&gt;/*"]
    C -. "下载 bundle / assets" .-> CDN
    CI["App 仓库 CI<br/>expo export"] --> F
    CI -. rsync .-> CDN
```

| 仓库 | 职责 | 与本仓库的关系 |
|---|---|---|
| [focus-auth](https://github.com/zhaomaota97/focus-auth) | 统一账号（Logto + 短信桥） | 无直接依赖：OTA 检查更新不做鉴权（manifest 不含用户数据） |
| [focus-db](https://github.com/zhaomaota97/focus-db) | 共享 PostgreSQL | 无直接依赖：本服务无数据库，状态就是 `metadata.json` 与静态文件 |
| [focus-infra](https://github.com/zhaomaota97/focus-infra) | Traefik 边缘 + 可复用部署流水线 | 本仓库由它的流水线（`type: docker`、`transport: ssh`）部署；另用 file provider 固定路径路由 |
| [focus-updates](https://github.com/zhaomaota97/focus-updates) | 自建 OTA 更新服务 | **本仓库**：产出 manifest，分发 bundle |
| [focus-llm](https://github.com/zhaomaota97/focus-llm) | 统一 LLM 网关 + 积分计费 | 无直接依赖：App 的 AI 请求走它，与热更新无关 |
| [caixin-app](https://github.com/zhaomaota97/caixin-app) | 看财新 App 阅读器 | **本仓库的消费者**：`updates.url` 指向本服务，发布产物由 CI 送进 `/srv/updates/caixin` |
| [caixin-web](https://github.com/zhaomaota97/caixin-web) | 看财新 Web 阅读器 + API | 无直接依赖：Web 端不做 OTA；仅按路径路由复用同一域名（`/updates/*`） |
| [recall-api](https://github.com/zhaomaota97/recall-api) | Recall 后端 | 无直接依赖 |
| [recall-web](https://github.com/zhaomaota97/recall-web) | Recall 网页端 | 无直接依赖 |
| [recall-app](https://github.com/zhaomaota97/recall-app) | Recall App | **可接入**：同一服务加 `/data/recall` 目录即得 `/recall/manifest` |
| [voucherledger](https://github.com/zhaomaota97/voucherledger) | 账账包（代账工作台） | 无直接依赖（Web 应用） |
| [focus-website](https://github.com/zhaomaota97/focus-website) | 官网 / 导航 / 下载页 | 无直接依赖：官网只放 APK 下载，不参与热更新 |

> 完整架构图、四条主线（账号 / 部署 / 分发 / AI）见 [ECOSYSTEM.md](https://github.com/zhaomaota97/focus-infra/blob/main/docs/ECOSYSTEM.md)。

## 🏗 架构

```mermaid
flowchart TB
    subgraph Client["客户端"]
        E["expo-updates<br/>expo-platform: android<br/>expo-protocol-version: 1"]
    end

    subgraph Edge["Traefik"]
        H1["Host updates.example.com"]
        H2["Path caixin.example.com/updates/*<br/>（file provider 固定路由）"]
    end

    subgraph Svc["focus-updates（mem 128m，uvicorn 单进程）"]
        M["_build_manifest()<br/>协议协商 / URL 生成"]
        I["_info_page()<br/>普通浏览器"]
        ST["StaticFiles<br/>/static、/&lt;app&gt;/static"]
    end

    subgraph Data["只读数据卷 /data"]
        MD["&lt;app&gt;/metadata.json"]
        JS["_expo/static/js/android/*.hbc"]
        AS["assets/*"]
    end

    E --> H1 --> M
    E --> H2 --> M
    E --> ST
    M --> MD
    M -- "CDN_BASE 配置时" --> CDN["CDN<br/>ota/&lt;app&gt;/*"]
    ST --> JS
    ST --> AS
    B["普通浏览器"] --> H1 --> I
```

请求 → 响应的分派逻辑（全部在 `main.py` 里，没有隐藏路由）：

| 优先级 | 路由 | 命中后行为 |
|---|---|---|
| 1 | `GET /health` | 返回平台、默认应用、已发现应用列表、CDN 配置 |
| 2 | `GET /manifest` | 默认应用的 manifest |
| 3 | `GET /{app}/manifest` | 指定应用的 manifest |
| 4 | `GET /static/*` | 默认应用目录的静态文件 |
| 5 | `GET /{app}/static/*` | 每个子应用的静态文件（含默认应用） |
| 6 | `GET /` | expo 客户端 → manifest；浏览器 → 信息页 |
| 7 | `GET /{full_path:path}` | expo 客户端 → manifest；浏览器 → 信息页 |

## 📡 协议：protocol 1 与 protocol 0

expo-updates 从 SDK 52/54 起默认 **protocol 1**，要求响应是 `multipart/mixed`；
更老的运行时只认 **protocol 0** 的纯 JSON。本服务两种都发，判定条件写在 `_wants_protocol_1()`：

```python
if (request.headers.get("expo-protocol-version") or "").strip() == "1":
    return True
return "multipart/mixed" in (request.headers.get("accept") or "").lower()
```

| 维度 | protocol 1（新） | protocol 0（旧） |
|---|---|---|
| 响应 Content-Type | `multipart/mixed; boundary=<hex>` | `application/json` |
| 响应体 | 至少一个 part：`Content-Disposition: form-data; name="manifest"`，part 的 `Content-Type: application/expo+json` | 直接是 manifest JSON |
| 响应头 | `expo-protocol-version: 1`、`expo-sfv-version: 0`、`cache-control: no-store` | `expo-protocol-version: 0` |
| 无更新时 | multipart，`name="directive"` 的 part 内容 `{"type":"noUpdate"}` | HTTP **204**，空 body |
| 客户端行为（格式不符） | 解析 multipart 失败 → `Failed to check for update` | 拿到非 JSON → 同样失败 |

protocol 1 响应体长这样（`boundary` 每次随机，`uuid4().hex`）：

```http
Content-Type: multipart/mixed; boundary=8f3c...

--8f3c...
Content-Type: application/expo+json; charset="utf-8"
Content-Disposition: form-data; name="manifest"

{"id":"3f2a...-...","createdAt":"2026-12-15T10:00:00Z","runtimeVersion":"1.0.0",
 "launchAsset":{"key":"_expo/static/js/android/index-abc.hbc","url":"https://cdn.example.com/ota/caixin/_expo/static/js/android/index-abc.hbc","contentType":"application/octet-stream"},
 "assets":[],"metadata":{},"extra":{}}
--8f3c...--
```

> 历史 bug（已修）：以前无论请求头是什么都返回纯 JSON，却仍然带 `expo-protocol-version: 1`。
> 客户端按 protocol 1 解析 multipart，失败后抛 `checkForUpdateAsync` rejected——表现为
> 「明明发布了新包，客户端永远提示检查更新失败」。

## 🧾 manifest 内容

生成逻辑在 `_build_manifest()`，字段来源清晰可查：

| 字段 | 来源 | 说明 |
|---|---|---|
| `id` | `sha256(app + bundle + metadata.json 的 mtime)` 派生的 **UUID 形状**字符串 | 客户端会 `UUID.fromString()`，必须是 `8-4-4-4-12` |
| `createdAt` | `metadata.json` 的 mtime（UTC，`...Z`） | 用文件时间当发布时间，无需额外元数据 |
| `runtimeVersion` | 透传请求头 `expo-runtime-version`（缺省 `1.0.0`） | 必须与 App 的 `runtimeVersion` 一致，否则不匹配 |
| `launchAsset.url` | `CDN_BASE/CDN_OTA_PREFIX/<app>/<bundle>` 或 `<base>/<prefix>/static/<bundle>` | bundle 路径来自 `fileMetadata.android.bundle` |
| `assets[]` | `fileMetadata.android.assets[]` | `key`/`url`/`contentType`/`hash`（hash 取文件名） |
| `metadata` / `extra` | 空对象 | 保留字段，客户端会合并 |

`id` 的构造（保证确定性 + 合法 UUID，`version`/`variant` 位按 RFC 4122 修正）：

```python
digest = hashlib.sha256((app_name + bundle + str(launched_at)).encode()).hexdigest()
version_fixed = "4" + digest[13:16]          # version = 4
variant_fixed = "89ab"[int(digest[16], 16) % 4] + digest[17:20]   # variant = 8/9/a/b
manifest_id = f"{digest[0:8]}-{digest[8:12]}-{version_fixed}-{variant_fixed}-{digest[20:32]}"
```

**为什么必须这么做**：expo-updates 客户端把 `id` 当 UUID 解析。传 32 位裸 hash 会抛
`IllegalArgumentException`，被上层吞掉——**不报错、不生效**，最难查的一类问题。

## 📂 数据布局

CI 上传 `expo export` 的产物，目录约定（`UPDATES_DIR` 默认 `/data`）：

```text
/data/                       # 默认应用也可以直接放在根（早期单应用部署兼容）
├─ metadata.json             # expo export 产出
├─ _expo/static/js/android/index-<hash>.hbc
├─ assets/<hash>             # 图片 / 字体等
└─ caixin/                   # 多应用时每个 app 一个子目录
   ├─ metadata.json
   ├─ _expo/static/js/android/index-<hash>.hbc
   └─ assets/<hash>
```

`app_dir()` 的兼容规则：默认应用若在 `/data/<app>` 存在子目录就用子目录，否则退回 `/data` 根。

## 🧱 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| Web 框架 | `fastapi==0.115.6` + `uvicorn[standard]==0.34.0` | 关闭 `/docs`、`/redoc`、`openapi.json`，不暴露内部结构 |
| 运行时 | `python:3.12-slim`，单进程 uvicorn | `--proxy-headers` 让 `X-Forwarded-*` 生效 |
| 静态资源 | `StaticFiles` 挂载只读目录 | 未配 CDN 时兜底 |
| 分发 | OSS + CDN | manifest 与资源 URL 全部指向 CDN 时最省源站 |
| 部署 | `transport: ssh` | 镜像约 55 MB，没必要走 ACR |

## 📁 目录结构

```text
focus-updates/
├─ main.py                      # 全部逻辑：路由、协议协商、manifest 生成、静态挂载
├─ Dockerfile                   # python:3.12-slim + uvicorn :8080
├─ requirements.txt             # fastapi / uvicorn 两个依赖
└─ .github/workflows/deploy.yml # 使用 focus-infra 流水线（ssh 传输）
```

## 🚀 快速开始

### 1. 本地跑（不依赖 CI）

```bash
git clone https://github.com/zhaomaota97/focus-updates.git && cd focus-updates
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 造假数据：一个 metadata.json + 一个假 bundle
mkdir -p /tmp/updates/_expo/static/js/android
echo 'fake bundle' > /tmp/updates/_expo/static/js/android/index-abc.hbc
cat > /tmp/updates/metadata.json <<'EOF'
{"fileMetadata":{"android":{"bundle":"_expo/static/js/android/index-abc.hbc",
 "assets":[{"path":"assets/logo.png","ext":"png"}]}}}
EOF

UPDATES_DIR=/tmp/updates CDN_BASE= uvicorn main:app --port 8080 --proxy-headers
```

### 2. 模拟客户端请求

```bash
# protocol 1：应当返回 multipart/mixed
curl -s -D- http://127.0.0.1:8080/manifest \
  -H 'expo-platform: android' \
  -H 'expo-runtime-version: 1.0.0' \
  -H 'expo-protocol-version: 1' \
  -H 'accept: multipart/mixed' | head -20

# protocol 0：应当返回纯 JSON + expo-protocol-version: 0
curl -s -D- http://127.0.0.1:8080/manifest \
  -H 'expo-platform: android' -H 'expo-runtime-version: 1.0.0' | head -20

# 关键兼容点：客户端请求的是 updates.url 本身（这里是 /updates，不是 /manifest）
curl -s -D- http://127.0.0.1:8080/updates \
  -H 'expo-platform: android' -H 'expo-protocol-version: 1' | head -8

# 健康检查
curl -s http://127.0.0.1:8080/health
```

### 3. 发布一次更新

发布在 **App 仓库**里做（本仓库只管服）：

```bash
# caixin-app 仓库推送 main 后，CI 会：
# 1) npx expo export -p android   → dist/
# 2) rsync dist/ 到服务器 /srv/updates/caixin/.tmp-<ts>/
# 3) 原子改名替换（先写临时目录再 mv），避免客户端下到半截文件
# 4) 客户端下次启动检查到新 manifest（createdAt/id 变化）即下载
```

## ⚙️ 环境变量

| 变量 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `UPDATES_DIR` | ⬜ | `/data` | 内容根目录（容器内），生产只读挂载宿主机 `/srv/updates` |
| `UPDATES_PLATFORM` | ⬜ | `android` | 从 `metadata.json` 的 `fileMetadata[platform]` 取 bundle |
| `UPDATES_DEFAULT_APP` | ⬜ | `caixin` | 默认应用名；`/manifest` 与 `/static` 都指向它 |
| `CDN_BASE` | ⬜ | 空 | **决定 manifest 里资源 URL**：`<CDN_BASE>/<CDN_OTA_PREFIX>/<app>/...`；留空则回落到本服务 `/static` |
| `CDN_OTA_PREFIX` | ⬜ | `ota` | CDN 上的对象前缀 |

> **`CDN_BASE` 丢了会怎样**：manifest 里的 URL 变成站内地址，客户端从错误路径下载到 404 占位内容，
> 表现为**冷启动白屏**。所以 `deploy.yml` 必须带 `use_env_file: true`，让服务器 `.env` 里的
> `CDN_BASE` 每次都注入。

## 🚢 部署

```yaml
jobs:
  deploy:
    uses: zhaomaota97/focus-infra/.github/workflows/deploy-app.yml@v2
    with:
      app: focus-updates
      domain: updates.example.com
      type: docker
      use_env_file: true        # 必须：CDN_BASE 决定 manifest 里的资源地址
      transport: ssh            # 镜像约 55 MB，不值得配 ACR
      port: 8080
      health_path: /health
      volumes: /srv/updates:/data:ro
      memory_limit: 128m
    secrets: inherit
```

几个必须对齐的点：

| 点 | 说明 |
|---|---|
| `health_path: /health` | 流水线用它判断部署成功，失败自动回滚 |
| `volumes: /srv/updates:/data:ro` | 只读挂载；容器内不写任何文件 |
| Traefik 路径路由 | `caixin.example.com/updates/*` 由 focus-infra 的 file provider（`dynamic/*.yml`）固定，本仓库只写 host 路由 |
| 升级顺序 | 先发新包到 `/srv/updates`，再刷新服务；服务本身无状态，随时可重建 |

## 🧯 排障 FAQ

<details>
<summary><b>客户端一直提示 “Failed to check for update”，但 manifest 用 curl 能拿到</b></summary>

九成是 **protocol 不匹配**：请求头 `expo-protocol-version: 1`（或 `accept: multipart/mixed`）时
必须返回 multipart，否则客户端解析失败。用完整请求头复现：

```bash
curl -s -D- http://127.0.0.1:8080/manifest \
  -H 'expo-platform: android' -H 'expo-protocol-version: 1' \
  -H 'accept: multipart/mixed' -H 'expo-runtime-version: 1.0.0'
```

响应 `Content-Type` 必须是 `multipart/mixed; boundary=...`，且第一段带
`Content-Disposition: form-data; name="manifest"`。
</details>

<details>
<summary><b>提示 “Legacy manifests are no longer supported”</b></summary>

客户端请求的是 `app.json` 里 `updates.url` **本身**（例如 `https://caixin.example.com/updates`），
它**不会**自动补 `/manifest`，也不会请求 `/--manifest`。以前这里只匹配 `/manifest`，
其他路径落到信息页 JSON（没有 `expo-protocol-version` 头）→ 客户端判定为 legacy manifest。

现在用 catch-all 路由兜住：只要请求带 `expo-*` 头（或 UA 以 `okhttp` 开头），任何路径都返回 manifest。
</details>

<details>
<summary><b>更新下载了但没生效，客户端也没有报错</b></summary>

检查 manifest 的 `id` 是否是 **8-4-4-4-12 的 UUID**。客户端执行 `UUID.fromString(id)`，
传裸 32 位 hash 会抛 `IllegalArgumentException`，异常被静默吞掉：包下载了，但不会切换。

```bash
curl -s http://127.0.0.1:8080/manifest -H 'expo-platform: android' -H 'expo-runtime-version: 1.0.0' | jq .id
# 期望形如 "3f2a1b4c-9d8e-4a1b-89cd-0f1e2d3c4b5a"
```
</details>

<details>
<summary><b>更新后白屏 / 图片全裂</b></summary>

三类原因，按顺序查：

1. `.env` 里没配 `CDN_BASE`（或部署时 `use_env_file` 没开）→ manifest 里是站内地址；
2. CDN 上没有对象：确认 `ota/<app>/_expo/...` 与 `ota/<app>/assets/...` 已上传；
3. 默认应用的 `/<app>/static` 没挂载：manifest 给的 URL 带 `/<app>` 前缀，
   挂载时必须**把默认应用也算进去**，否则 bundle 404。
</details>

<details>
<summary><b>发版后客户端拿到的仍是旧包</b></summary>

`createdAt` 取自 `metadata.json` 的 **mtime**，`id` 也把 mtime 算进 hash。用 `rsync -a`（保留时间戳）
或原子 `mv` 覆盖时，若 mtime 没变，manifest 看起来就是同一个更新。发布脚本应保证
`metadata.json` 的 mtime 等于本次发布时间（`touch` 一下也行）。
</details>

## 🚧 边界与路线图

- 只有 `android` 一个平台（`UPDATES_PLATFORM` 可改，但 iOS 未验证）。
- 不做按用户/渠道灰度：所有客户端拿同一份 manifest。
- 不做鉴权与签名校验（未配 `expo-code-signing` 证书），依赖 CDN 私有读 + 客户端完整性自检。
- manifest 不做缓存（`cache-control: no-store`），每次请求都读 `metadata.json`；
  量再大应加进程内缓存或 CDN 边缘缓存。
- 回滚靠「重新发布旧包」，没有一键 rollback 接口。

## 📄 许可

本仓库代码遵循 MIT。FastAPI / uvicorn / expo-updates 各自遵循其上游许可。
仓库内不含任何真实凭据；示例 URL 均为占位符。

---

## 🔗 生态导航

<table>
  <tr>
    <td align="center" width="25%"><b>账号</b><br/><a href="https://github.com/zhaomaota97/focus-auth">focus-auth</a></td>
    <td align="center" width="25%"><b>数据</b><br/><a href="https://github.com/zhaomaota97/focus-db">focus-db</a></td>
    <td align="center" width="25%"><b>部署</b><br/><a href="https://github.com/zhaomaota97/focus-infra">focus-infra</a></td>
    <td align="center" width="25%"><b>OTA</b><br/><a href="https://github.com/zhaomaota97/focus-updates">focus-updates</a></td>
  </tr>
  <tr>
    <td align="center"><b>AI 网关</b><br/><a href="https://github.com/zhaomaota97/focus-llm">focus-llm</a></td>
    <td align="center"><b>阅读器 App</b><br/><a href="https://github.com/zhaomaota97/caixin-app">caixin-app</a></td>
    <td align="center"><b>阅读器 Web</b><br/><a href="https://github.com/zhaomaota97/caixin-web">caixin-web</a></td>
    <td align="center"><b>官网</b><br/><a href="https://github.com/zhaomaota97/focus-website">focus-website</a></td>
  </tr>
  <tr>
    <td align="center"><b>Recall API</b><br/><a href="https://github.com/zhaomaota97/recall-api">recall-api</a></td>
    <td align="center"><b>Recall Web</b><br/><a href="https://github.com/zhaomaota97/recall-web">recall-web</a></td>
    <td align="center"><b>Recall App</b><br/><a href="https://github.com/zhaomaota97/recall-app">recall-app</a></td>
    <td align="center"><b>账账包</b><br/><a href="https://github.com/zhaomaota97/voucherledger">voucherledger</a></td>
  </tr>
</table>

<p align="center"><sub>Focus Suite · 自托管 · 统一账号 · 统一部署</sub></p>
