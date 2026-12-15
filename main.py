"""自建 Expo Updates 服务器（协议 v1）+ 多应用共用

客户端（expo-updates）请求：
    GET <updates.url>/manifest
    headers: expo-platform, expo-runtime-version, expo-protocol-version: 1

多应用：一个服务带多个 App 的更新。
    /manifest              → 默认应用（UPDATES_DEFAULT_APP，默认 caixin）
    /<app>/manifest        → 指定应用，如 /recall/manifest
    /static/*              → 默认应用的静态资源
    /<app>/static/*        → 指定应用的静态资源

目录结构（CI 上传）：
    /data/<app>/metadata.json
    /data/<app>/_expo/static/js/android/*.hbc
    /data/<app>/assets/*
默认应用可以放在 /data 根下（兼容早期单应用部署），此时 DEFAULT_APP 目录 = /data 本身。
"""

import hashlib
import json
import logging
import os
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("focus-updates")

PLATFORM = os.environ.get("UPDATES_PLATFORM", "android")
DATA_DIR = os.environ.get("UPDATES_DIR", "/data")
DEFAULT_APP = os.environ.get("UPDATES_DEFAULT_APP", "caixin")
# 配置后 manifest 里的资源 URL 指向 CDN（对象存储布局：<CDN_BASE>/<CDN_OTA_PREFIX>/<app>/...）
# 留空则维持现状：由本服务的 /static 提供（不占 CDN，但也占 ECS 带宽）
CDN_BASE = os.environ.get("CDN_BASE", "").rstrip("/")
CDN_OTA_PREFIX = os.environ.get("CDN_OTA_PREFIX", "ota").strip("/")


def app_dir(app: str) -> str:
    """默认应用若在 /data 根（早期单应用部署）就直接用根，否则用子目录。"""
    if app != DEFAULT_APP:
        return os.path.join(DATA_DIR, app)
    nested = os.path.join(DATA_DIR, app)
    return nested if os.path.isdir(nested) else DATA_DIR


def meta_path(app: str) -> str:
    return os.path.join(app_dir(app), "metadata.json")


app = FastAPI(title="focus-updates", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
def health():
    apps = []
    if os.path.isdir(DATA_DIR):
        for name in os.listdir(DATA_DIR):
            p = os.path.join(DATA_DIR, name)
            if os.path.isdir(p) and os.path.isfile(os.path.join(p, "metadata.json")):
                apps.append(name)
    if os.path.isfile(os.path.join(DATA_DIR, "metadata.json")):
        apps.append(f"{DEFAULT_APP}(root)")
    return {"ok": True, "platform": PLATFORM, "defaultApp": DEFAULT_APP, "apps": sorted(apps), "cdn": CDN_BASE or None}


def _is_expo_client(request: Request) -> bool:
    ua = (request.headers.get("user-agent") or "").lower()
    return bool(
        request.headers.get("expo-platform")
        or request.headers.get("expo-protocol-version")
        or request.headers.get("expo-runtime-version")
        or "multipart/mixed" in (request.headers.get("accept") or "").lower()
        or ua.startswith("okhttp")
    )


def _info_page() -> JSONResponse:
    return JSONResponse(
        {
            "service": "focus-updates",
            "desc": "自建 Expo OTA 更新服务器（协议 v1，多应用）",
            "usage": {
                "default": "/manifest",
                "by_app": "/<app>/manifest（如 /recall/manifest）",
                "note": "客户端请求的是 app.json 里 updates.url 本身，任何路径带 expo-* 头都会返回 manifest",
            },
            "health": "/health",
        }
    )


@app.get("/")
def index(request: Request):
    # expo-updates 客户端不会自动补 /manifest，它的请求就是 updates.url 本身；
    # 当 updates.url 是 https://caixin.focus.beer/updates 时，stripPrefix 后命中这里。
    if _is_expo_client(request):
        return _build_manifest(request, DEFAULT_APP)
    return _info_page()


def _base_url(request: Request) -> str:
    """容器在 Traefik 后面是明文 HTTP，必须按转发头还原对外的 https 地址。"""
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "updates.focus.beer").split(",")[0].strip()
    return f"{proto}://{host}"


def _wants_protocol_1(request: Request) -> bool:
    """expo-updates 新版（protocol 1）要求 multipart/mixed 响应。

    ⚠️ 以前这里一律返回纯 JSON 却带着 `expo-protocol-version: 1` 头，
    客户端按 protocol 1 解析 multipart 失败，于是报
    "Failed to check for update"（源码里就是 checkForUpdateAsync rejected）。
    """
    if (request.headers.get("expo-protocol-version") or "").strip() == "1":
        return True
    return "multipart/mixed" in (request.headers.get("accept") or "").lower()


def _multipart_xpo(body: dict, request: Request) -> Response:
    """构造 protocol 1 的 multipart/mixed 响应。"""
    boundary = uuid.uuid4().hex
    manifest_json = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    parts = [
        f"--{boundary}",
        'Content-Type: application/expo+json; charset="utf-8"',
        'Content-Disposition: form-data; name="manifest"',
        "",
        manifest_json,
        f"--{boundary}--",
        "",
    ]
    payload = "\r\n".join(parts)
    return Response(
        content=payload,
        media_type=f"multipart/mixed; boundary={boundary}",
        headers={
            "expo-protocol-version": "1",
            "expo-sfv-version": "0",
            "cache-control": "no-store",
        },
    )


def _no_update(request: Request) -> Response:
    """没有可用更新：protocol 1 返回 directive noUpdate，protocol 0 返回 204。"""
    if _wants_protocol_1(request):
        boundary = uuid.uuid4().hex
        parts = [
            f"--{boundary}",
            'Content-Type: application/json; charset="utf-8"',
            'Content-Disposition: form-data; name="directive"',
            "",
            '{"type":"noUpdate"}',
            f"--{boundary}--",
            "",
        ]
        return Response(
            content="\r\n".join(parts),
            media_type=f"multipart/mixed; boundary={boundary}",
            headers={
                "expo-protocol-version": "1",
                "expo-sfv-version": "0",
                "cache-control": "no-store",
            },
        )
    return JSONResponse(status_code=204, content=None)


def _build_manifest(request: Request, app_name: str):
    mp = meta_path(app_name)
    if not os.path.isfile(mp):
        return _no_update(request)

    with open(mp, encoding="utf-8") as f:
        meta = json.load(f)
    file_meta = (meta.get("fileMetadata") or {}).get(PLATFORM) or {}
    bundle = (file_meta.get("bundle") or "").replace("\\", "/")
    if not bundle:
        return _no_update(request)

    base = _base_url(request)
    prefix = "" if app_dir(app_name) == DATA_DIR else f"/{app_name}"
    # 资源 URL 前缀：配了 CDN 就走 CDN（2.4MB 的包不再占 ECS 带宽），否则回落到本服务
    if CDN_BASE:
        asset_base = f"{CDN_BASE}/{CDN_OTA_PREFIX}/{app_name}"
    else:
        asset_base = f"{base}{prefix}/static"
    launched_at = int(os.path.getmtime(mp) * 1000)
    runtime = request.headers.get("expo-runtime-version", "1.0.0")
    log.info(
        "manifest app=%s runtime=%s platform=%s ua=%s",
        app_name,
        runtime,
        request.headers.get("expo-platform", "-"),
        (request.headers.get("user-agent") or "-")[:48],
    )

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
                "url": f"{asset_base}/{path}",
                "contentType": f"image/{'jpeg' if ext == 'jpg' else ext}",
                "hash": os.path.basename(path),
            }
        )

    # ⚠️ id 必须是标准 UUID 字符串（8-4-4-4-12）。
    # expo-updates 客户端会执行 UUID.fromString(manifest.getID())，
    # 传 32 位裸 hash 会抛 IllegalArgumentException → 更新被静默丢弃（不报错、不生效）。
    digest = hashlib.sha256((app_name + bundle + str(launched_at)).encode("utf-8")).hexdigest()
    version_fixed = "4" + digest[13:16]
    variant_fixed = "89ab"[int(digest[16], 16) % 4] + digest[17:20]
    manifest_id = f"{digest[0:8]}-{digest[8:12]}-{version_fixed}-{variant_fixed}-{digest[20:32]}"

    body = {
        "id": manifest_id,
        "createdAt": datetime.fromtimestamp(launched_at / 1000, tz=timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
        "runtimeVersion": runtime,
        "launchAsset": {
            "key": bundle,
            "url": f"{asset_base}/{bundle}",
            "contentType": "application/octet-stream",
        },
        "assets": assets,
        "metadata": {},
        "extra": {},
    }
    # protocol 1（expo-updates 29 / SDK 54 起默认）必须 multipart；老客户端仍给纯 JSON
    if _wants_protocol_1(request):
        return _multipart_xpo(body, request)
    return JSONResponse(
        body,
        headers={
            "expo-protocol-version": "0",
            "expo-sfv-version": "0",
            "cache-control": "no-store",
        },
    )


@app.get("/manifest")
def manifest_default(request: Request):
    return _build_manifest(request, DEFAULT_APP)


@app.get("/{app_name}/manifest")
def manifest_app(app_name: str, request: Request):
    return _build_manifest(request, app_name)


# ⚠️ 关键兼容路由：expo-updates 客户端请求的是 **app.json 里的 updates.url 本身**，
#    不会自动补 /manifest（见 expo-updates FileDownloader: .url(configuration.updateUrl)）。
#    所以 App 配了 `https://caixin.focus.beer/updates` 时，请求路径就是 `/updates`（stripPrefix 后是 `/`），
#    以前这里返回信息页 JSON（没有 expo-protocol-version 头）→ 客户端报
#    "Failed to download remote update: Legacy manifests are no longer supported"。
#    现在：只要请求带 expo 客户端标识，任何路径都当 manifest 处理。
@app.get("/{full_path:path}")
def manifest_fallback(full_path: str, request: Request):
    if not _is_expo_client(request):
        return _info_page()
    return _build_manifest(request, DEFAULT_APP)


# 默认应用的静态资源
_default_dir = app_dir(DEFAULT_APP)
if os.path.isdir(_default_dir):
    app.mount("/static", StaticFiles(directory=_default_dir), name="static")


def _mount_app_statics() -> None:
    """为 /data 下每个子应用挂载 /<name>/static。

    注意：**默认应用也必须挂载** /<name>/static。
    因为 manifest 里给客户端的 URL 带 /<app>/ 前缀（见 _build_manifest 的 prefix），
    以前这里把默认应用排除掉，导致默认应用的 bundle URL 404，
    客户端表现为 "Failed to check for update"。
    """
    if not os.path.isdir(DATA_DIR):
        return
    for name in os.listdir(DATA_DIR):
        d = os.path.join(DATA_DIR, name)
        if os.path.isdir(d):
            app.mount(f"/{name}/static", StaticFiles(directory=d), name=f"static-{name}")


_mount_app_statics()
