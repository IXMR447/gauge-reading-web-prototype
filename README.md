# 仪表读数闭环本地交互原型

这是一个可运行的仪表视觉识别成果展示网站。系统读取原图和 Roboflow RLE JSON，解码表盘、指针、刻度三类掩膜，计算表盘几何、指针角度和示数，并输出可信度、范围状态与证据图。

## 当前能力

- 选择 20 张同表联调样例，或上传原图和 Roboflow JSON。
- 调用现有 Python 读数模块重新分析。
- 展示原图、三类掩膜、表盘中心、指针线、起止角、读数、可信度和状态。
- 查看证据图，下载 JSON，并导出 20 张逐图 CSV。
- 展示 47 张 Wikimedia Commons 公开场景的分割输出覆盖。
- 支持 100 号近零吸附和 101 号越界拒识案例。

## 本地运行

```powershell
python -m pip install -r requirements-web.txt
python app.py
```

打开 `http://127.0.0.1:8765`。

让同一局域网访问：

```powershell
python app.py --host 0.0.0.0 --port 8765
```

## Docker 运行

```powershell
docker build -t gauge-reading-web .
docker run --rm -p 8765:8765 gauge-reading-web
```

## 云端部署

仓库包含 `Dockerfile` 和 `render.yaml`。在 Render 中连接本 GitHub 仓库后，可直接使用 Docker 部署，服务通过环境变量 `PORT` 指定端口。

GitHub Pages 不能运行本项目的 Python 后端，因此只能用于展示静态页面，不能完成真实上传分析。完整交互演示需要使用 Docker、Render、Railway 或其他支持 Python 后端的云服务。

## 数据口径

- 20 张是同表流程联调集，不是独立泛化验收集。
- 47 张仅表示公开场景中的分割目标覆盖，不代表读数准确率、IoU 或 Dice。
- 当前正常范围未配置，页面状态为 `not_configured`。
- 当前没有接入实时摄像头和 Roboflow 在线推理适配器。

## 目录

- `app.py`：本地 HTTP 服务与 API。
- `static/`：网页界面。
- `engine/src/gauge_reader/`：读数算法模块。
- `engine/config/`：仪表标定配置。
- `engine/samples/`：真实样例、20 张联调集和 47 张公开场景。
- `screenshots/`：完整交互验收截图。
- `ppt-assets/`：中期答辩可用的截图素材。

公开场景图片来自 Wikimedia Commons，作者、许可和来源记录在
`engine/samples/commons_gauge_scenes/selected/manifest.csv`。
