"""自建 Expo Updates 服务器（协议 v1）。

客户端（expo-updates）请求：
    GET <updates.url>/manifest
    headers: expo-platform, expo-runtime-version, expo-protocol-version: 1

返回 JSON manifest + 静态资源。目录结构（由 CI 上传）：
    /data/android/metadata.json      ← expo export 产物
    /data/android/_expo/static/js/android/*.hbc
    /data/android/assets/*
"""

import hashlib
import json
import os
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

PLATFORM = os.environ.get("UPDATES_PLATFORM", "android")
DATA_DIR = os.environ.get("UPDATES_DIR", "/data")
META_PATH = os.path.join(DATA_DIR, "metadata.json")

app = FastAPI(title="focus-updates", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
def health():
    return {"ok": True, "platform": PLATFORM, "hasBundle": os.path.isfile(META_PATH)}


@app.get("/")
def index():
    """访问根路径时给个可读说明，避免看起来像挂了。"""
    return {
        "service": "focus-updates",
        "desc": "自建 Expo OTA 更新服务器（协议 v1）",
        "endpoints": ["/manifest", "/static/*", "/health"],
        "hasBundle": os.path.isfile(META_PATH),
    }


def _read_meta():
    with open(META_PATH, encoding="utf-8") as f:
        return json.load(f)


def _base_url(request: Request) -> str:
    """容器在 Traefik 后面是明文 HTTP，必须按转发头还原对外的 https 地址。"""
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "updates.focus.beer").split(",")[0].strip()
    return f"{proto}://{host}"


@app.get("/manifest")
def manifest(request: Request):
    runtime = request.headers.get("expo-runtime-version", "1.0.0")
    if not os.path.isfile(META_PATH):
        # 204 = 没有可用更新，客户端继续用内置包
        return JSONResponse(status_code=204, content=None)

    meta = _read_meta()
    file_meta = (meta.get("fileMetadata") or {}).get(PLATFORM) or {}
    bundle = (file_meta.get("bundle") or "").replace("\\", "/")
    if not bundle:
        return JSONResponse(status_code=204, content=None)

    base = _base_url(request)
    launched_at = int(os.path.getmtime(META_PATH) * 1000)

    assets = []
    seen = set()
    for item in file_meta.get("assets", []):
        path = (item.get("path") or "").replace("\\", "/")
        if not path or path in seen:
            continue
        seen.add(path)
        ext = (item.get("ext") or "png").lower()
        assets.append(
            {
                "key": path,
                "url": f"{base}/static/{path}",
                "contentType": f"image/{'jpeg' if ext == 'jpg' else ext}",
                "hash": os.path.basename(path),
            }
        )

    # ⚠️ id 必须是标准 UUID 字符串（8-4-4-4-12）。
    # expo-updates 客户端会执行 UUID.fromString(manifest.getID())，
    # 传 32 位裸 hash 会抛 IllegalArgumentException → 更新被静默丢弃（不报错、不生效）。
    digest = hashlib.sha256((bundle + str(launched_at)).encode("utf-8")).hexdigest()
    # 按 RFC 4122 摆好 version(4)/variant(8-b) 位，避免过于严格的解析器挑刺
    version_fixed = "4" + digest[13:16]
    variant_fixed = "89ab"[int(digest[16], 16) % 4] + digest[17:20]
    manifest_id = (
        f"{digest[0:8]}-{digest[8:12]}-{version_fixed}-{variant_fixed}-{digest[20:32]}"
    )

    body = {
        "id": manifest_id,
        "createdAt": datetime.fromtimestamp(launched_at / 1000, tz=timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
        "runtimeVersion": runtime,
        "launchAsset": {
            "key": bundle,
            "url": f"{base}/static/{bundle}",
            "contentType": "application/octet-stream",
        },
        "assets": assets,
        "metadata": {},
        "extra": {},
    }

    return JSONResponse(
        body,
        headers={
            "expo-protocol-version": "1",
            "expo-sfv-version": "0",
            "cache-control": "no-store",
        },
    )


if not os.path.isdir(DATA_DIR):
    os.makedirs(DATA_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=DATA_DIR), name="static")
