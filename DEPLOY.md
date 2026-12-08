# 云端部署（当前工作空间版本）

用户提供的压缩包包含聊天索引和难例图片，没有云端部署教程。索引说明此项目依赖 Python 后端，GitHub Pages 不能运行读表接口。本版本沿用仓库已有 Docker / Render 路线。

## 已准备的内容与实际部署状态

已配置容器启动、PORT 监听、健康检查、可外置数据目录、网页/API/图片统一访问密码、免费演示与付费持久盘两种 Blueprint。

本次实际上线时间：2026-12-08（Asia/Shanghai）。

- 公开网址：https://gauge-vision-workspace.onrender.com
- Render 服务：https://dashboard.render.com/web/srv-dcc0rb3m8hqs73bgrgpg
- 部署代码：https://github.com/IXMR447/gauge-reading-web-prototype/tree/codex/cloud-deployment
- 已上线应用提交：`48e0579`。
- 实例：Singapore / Free，不含持久盘。
- 登录用户名：`gauge`。密码仅保存在 Render 的 `GAUGE_ACCESS_PASSWORD` 环境变量中。
- 采用 Public Git Repository 连接；后续推送不要假定自动上线，请在 Render 的 Manual Deploy 中选择 Deploy latest commit，并确认实际提交与状态。

Linux 容器内 8 项自动检查通过。公网验收完成：健康检查 200；未授权历史接口 401；创建验收空间；联调图片 11 读数 0.30 bar；证据图 PNG 可访问；人工复核保存；单条 CSV 导出正确。验收记录保留在“云端部署验收”工作空间，已恢复默认工作空间为当前空间。

本地原有 `runtime/` 未迁移。默认云端镜像不含 PyTorch 推理环境或训练权重。

## Render 部署

1. 将本项目当前代码上传至自己有权限的 GitHub 仓库。当前本地 origin 是 `ggg666-gif/gauge-reading-web-prototype`；如果没有写权限，在自己的账号建立仓库再上传。部署未同步的原仓库不会包含本次工作空间、模型管理和CSV改动。
2. 登录 [Render 控制台](https://dashboard.render.com/)，选择 **New → Blueprint**，连接该仓库和所需分支。
3. 临时答辩演示使用默认 `render.yaml`。免费实例没有持久盘，重启或重新部署时运行数据可能丢失，不适合长期保存图片和台账。
4. 长期保存使用 `render-persistent.yaml`，它明确选择付费服务和 1 GB 持久盘。先在 Render 页面核对费用，再创建服务。若创建页面不能指定 Blueprint 文件，将选中的版本复制为仓库根目录的 `render.yaml` 后部署。
5. 等待构建和健康检查通过，在服务页面复制实际的 `https://...onrender.com` 地址。
6. 浏览器首次访问会提示用户名和密码。用户名为 `gauge`；密码由 Render 环境变量 `GAUGE_ACCESS_PASSWORD` 自动生成，在该服务的 Environment 页面查看。不要将密码写入 README、仓库或分享链接。

免费实例可能休眠，冷启动需要等待。费用、区域和资源上限以控制台当时显示为准。

## 模型推理可选项

默认容器安装几何读数、JSON复算、工作空间和 CSV 所需依赖，不安装 PyTorch，也没有仪表模型权重。

若需要云端“只传图片”识别，在 Docker 构建参数中设置 `INCLUDE_MODELS=true`，并选择足够内存的实例；`requirements-cloud-model.txt` 添加 CPU 推理依赖。构建时下载体积和运行内存会明显增加。导入你们真实训练的兼容 Ultralytics 分割权重后再验证推理；安装运行环境不等于已经训练或验证模型精度。

## 数据存储与迁移

- `GAUGE_DATA_DIR` 统一指定工作空间设置、模型文件、历史索引、图片和证据图的目录；Render 配置为 `/var/lib/gauge`。
- 持久盘必须挂载到同一路径。只设置环境变量不会使临时磁盘变成持久存储。
- 本地原有 `runtime/` 不会打入镜像或部署包，防止意外公开本机记录。云端默认以新工作空间开始。
- 如需迁移，先停止写入，将整个本地 `runtime/` 目录内容复制到云端持久盘根目录，再重启。只复制 CSV 不会迁移原图或模型。
- 访问密码是整个研究工作空间的共享访问控制；此版本没有为每位访问者隔离账户和数据。

## 服务器或本机 Docker

```powershell
docker build -t gauge-reading-web .
docker volume create gauge-data
docker run -d --name gauge-reading-web --restart unless-stopped -p 8765:8765 --mount source=gauge-data,target=/var/lib/gauge -e GAUGE_REQUIRE_AUTH=true -e GAUGE_ACCESS_PASSWORD gauge-reading-web
```

运行前在当前终端设置 `GAUGE_ACCESS_PASSWORD`（由你选择密码，不提交仓库）。外部访问通过 HTTPS 反向代理。仅设置端口映射不等于已配置公网域名和 TLS。

## 上线验收

1. 未登录访问首页和导出接口应要求密码；`/api/health` 应返回 `{"ok":true}`。
2. 登录后创建工作空间，选择一张联调样例运行，打开结果和证据图。
3. 保存设备编号和复核备注，勾选记录导出 CSV。
4. 对持久盘版本重启服务，确认工作空间、记录、证据图片仍存在。
5. 如启用模型依赖，导入实际权重并单独验收新图片推理。

本地自动检查：`.\.venv\Scripts\python.exe -m unittest test_workspace -v`。
