# focus-updates

自建 Expo OTA 更新服务器（Expo Updates 协议 v1，MIT 依赖，不依赖 Expo 云）。

- 域名：<https://updates.focus.beer>
- 数据目录：/srv/updates/caixin（挂到容器 /data，只读）
- 客户端配置：pp.json 里 updates.url = "https://updates.focus.beer"

## 目录约定

CI 上传 expo export 的产物到 /srv/updates/caixin/：

``
/srv/updates/caixin/metadata.json
/srv/updates/caixin/_expo/static/js/android/index-<hash>.hbc
/srv/updates/caixin/assets/<hash>
``

## 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /health | 健康检查（也用于部署流水线） |
| GET | /manifest | 返回当前更新清单；没有包时返回 204（客户端用内置包） |
| GET | /static/* | bundle 与资源下载 |

## 发布一次更新

``bash
# 在 caixin-app 仓库推送 main，CI 会：
# 1) expo export 生成 dist
# 2) rsync 到 /srv/updates/caixin（先写临时目录再原子替换）
# 3) 客户端下次启动检查到新 manifest 即下载
``
