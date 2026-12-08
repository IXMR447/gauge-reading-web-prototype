# 仪表读数闭环本地交互原型

这是一个可运行的仪表视觉识别成果展示网站。系统读取原图和 Roboflow RLE JSON，解码表盘、指针、刻度三类掩膜，计算表盘几何、指针角度和示数，并输出可信度、范围状态与证据图。

## 当前能力

- 默认上传新图片；导入你们训练的兼容分割权重后，可执行本地 CPU 推理并换算读数。
- 支持上传原图和 Roboflow RLE JSON 复算，或选择 20 张同表联调样例。
- 模型管理支持版本选择、三类类别映射、置信度阈值、NMS IoU 和输入尺寸。
- 仪表标定支持量程、单位、起止角、方向、最小刻度、容差与正常范围。
- 可按设备、现场或采集批次创建“读表工作空间”，每次新分析自动归档到当前空间。
- “历史记录”提供读数台账：同时整理原始示数、刻度显示值、指针角度、状态、几何分数、模型参数、标定快照、设备编号和人工复核备注。
- 支持导出当前工作空间或勾选记录的 UTF-8 CSV，可直接用 Excel 等表格软件打开。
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

## 新图片读数与模型导入

1. 安装可选本地推理环境：`.\.venv\Scripts\python.exe -m pip install -r requirements-model.txt`，然后重启服务。
2. 在“模型与推理配置”导入你们训练的 **Ultralytics YOLO 分割** `.pt` 或兼容 `.onnx`（不超过128 MB），配置表盘、指针、主要刻度对应的真实类别名，选择模型并保存参数。
3. 在“仪表标定”设置对应线性仪表的量程、角域和刻度；角度为屏幕坐标，向右0°、向下90°。
4. 在“读数工作台 → 图片识别”上传单个仪表图像，运行分析并核对掩膜、指针线和读数。

仓库不包含训练权重，也不提供网站内训练。导入仅登记文件和 SHA-256，成功输出分割结果后才标记“推理已验证”；这不代表读数精度已经验收。不兼容的 Roboflow 或其他架构权重不能直接套用此适配器，可继续使用“JSON复算”。ONNX 须使用与导出模型兼容的输入尺寸。

配置保存在 `runtime/workspace.json`，权重保存在 `runtime/models/`，均不提交 Git。每次分析记录模型、参数和标定快照；之后修改配置不改变历史结果。自定义标定用于新上传图片，联调样例固定使用原始标定，批量指标仍展示历史成果。该服务面向可信的本机操作，不应将模型文件上传接口直接暴露到不可信网络；只导入可信来源的 `.pt` 文件。

推荐操作流程：

1. 在“读表工作空间”按设备、现场或巡检批次创建空间并切换为当前空间。
2. 在模型和标定页确认本次读取配置，在工作台上传图片并分析。
3. 在“历史记录”筛选空间，核对原始示数、刻度显示值、角度、状态和证据图。
4. 填写设备/点位编号、复核备注并标记“已复核”。
5. 勾选需要交付的记录导出 CSV，或一次导出当前工作空间。

CSV 同时包含图片与证据路径、模型版本和 SHA-256、推理阈值、几何结果、完整标定参数、状态以及人工复核字段。字段名保持英文，文件带 UTF-8 BOM，便于后续脚本处理和 Excel 中文显示。

Windows 推荐在仓库内使用独立环境：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
.\.venv\Scripts\python.exe app.py
```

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

完整步骤见 [DEPLOY.md](DEPLOY.md)。仓库包含 Docker 与两种 Render Blueprint：`render.yaml` 用于免费临时演示，`render-persistent.yaml` 用于付费持久保存图片、模型和台账。服务通过 `PORT` 指定端口，通过 `GAUGE_DATA_DIR` 统一指定运行数据目录。

Render 配置会自动生成 `GAUGE_ACCESS_PASSWORD`，用户名默认为 `gauge`。免费实例无持久盘，重启后不能保证运行记录保留；长期工作空间请选持久盘版本。默认镜像支持 JSON 复算和现有样例；模型 CPU 推理为单独的可选构建参数 `INCLUDE_MODELS=true`，不包含实际训练权重。

GitHub Pages 不能运行本项目的 Python 后端，因此只能用于展示静态页面，不能完成真实上传分析。完整交互演示需要使用 Docker、Render、Railway 或其他支持 Python 后端的云服务。

## 数据口径

- 20 张是同表流程联调集，不是独立泛化验收集。
- 其中 train 5 张、valid 10 张、test 5 张，是原数据集划分标签；工作台读取已有预测检查流程，不会使用这些图片训练模型。19 张有人工参考读数，1 张越界拒识。
- 47 张仅表示公开场景中的分割目标覆盖，不代表读数准确率、IoU 或 Dice。
- 默认正常范围未配置，可在标定页设置；几何可信度是启发式质量分数，不是准确率。
- 当前没有接入实时摄像头和 Roboflow 在线推理适配器。

## 界面说明

界面采用深色研究工作空间布局，包括项目总览、读数工作台、模型与推理配置、仪表标定、批量评估、场景验证和结果追溯。布局语言参考 `IXMR447/particle-flame-diagnostics`，仪表项目的数据与读数流程保持独立。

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
