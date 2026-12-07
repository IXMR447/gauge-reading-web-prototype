# 中期成果 PPT 截图素材

素材来自本地运行中的仪表读数工作台：

`http://127.0.0.1:8765`

页面级截图统一采用 `1600 × 900` 浏览器视口、2 倍像素密度导出；元素特写保留原始比例。

## 建议用于 4 页中期成果

### 第 1 页：项目总览与目标

- `01_overview_16x9.png`：首页整体视觉效果和真实仪表案例。
- `02_real_gauge_evidence.png`：表盘、指针、起止角和显示值特写。
- `03_core_metrics.png`：MAE、RMSE、半格命中率和公开场景覆盖指标条。

### 第 2 页：可解释视觉读数链路

- `04_workbench_closed_loop_16x9.png`：原图输入、读数输出和配置工作台。
- `05_masks_and_geometry.png`：原图、三类掩膜、几何标注和证据图。
- `06_readout_and_calibration.png`：读数、角度、可信度、量程与几何参数。

### 第 3 页：同表流程联调

- `07_batch_validation_16x9.png`：20 张同表联调总览。
- `08_evaluation_dashboard.png`：预测散点、逐图误差和核心统计。

### 第 4 页：场景覆盖、边界处理与系统落地

- `09_public_scenes_16x9.png`：47 张公开场景定性覆盖。
- `10_public_contact_sheet.png`：公开场景分割诊断联系表。
- `11_case100_snapped_16x9.png`：100 号近零吸附为 `0.00 bar`。
- `13_case101_below_range_16x9.png`：101 号低于有效起始角并拒识。

需要单独特写时：

- `12_case100_readout.png`
- `14_case101_readout.png`

`00_contact_sheet.jpg` 是全部素材的总览联系表。

## 数据口径

- 20 张是同表流程联调集，不是独立泛化验收集。
- 47 张仅表示公开场景中的分割目标覆盖，不代表读数准确率、IoU 或 Dice。
- 当前没有配置正常范围，页面状态为 `not_configured`。
- 当前没有接入实时摄像头或 Roboflow 在线推理。
