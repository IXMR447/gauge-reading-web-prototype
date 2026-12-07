const state = {
  overview: null,
  samples: [],
  batch: null,
  publicScenes: null,
  history: [],
  currentView: "overview",
  workbench: {
    mode: "saved",
    selectedId: null,
    analysis: null,
    imageFile: null,
    predictionFile: null,
    sampleQuery: "",
    busy: false,
  },
  batchFilter: "all",
  publicFilter: "all",
  publicQuery: "",
  dialogPayload: null,
};

const PAGE_META = {
  overview: ["总览", "仪表读数完整链路"],
  workbench: ["单图读数", "掩膜之后的真实读数流程"],
  batch: ["批量联调", "20 张同表流程联调结果"],
  public: ["公开场景", "47 张外部图片的分割覆盖诊断"],
  history: ["历史记录", "保存在本机的结果与证据"],
};

const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>',
  crosshair: '<circle cx="12" cy="12" r="7"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><circle cx="12" cy="12" r="1.5"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  layers: '<path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 17l9 5 9-5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  refresh: '<path d="M20 6v5h-5"/><path d="M4 18v-5h5"/><path d="M18.2 9a7 7 0 0 0-11.7-3L4 8M5.8 15a7 7 0 0 0 11.7 3L20 16"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  arrow: '<path d="M5 12h14M14 7l5 5-5 5"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="1"/><circle cx="8.5" cy="9" r="1.5"/><path d="m21 15-5-5L5 20"/>',
  download: '<path d="M12 4v12M7 11l5 5 5-5"/><path d="M4 20h16"/>',
  code: '<path d="m8 9-4 3 4 3M16 9l4 3-4 3M14 5l-4 14"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 13v6H5V6h6"/>',
  chevron: '<path d="m9 18 6-6-6-6"/>',
  filter: '<path d="M4 5h16M7 12h10M10 19h4"/>',
};

function icon(name, className = "") {
  return `<svg class="${className}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
}

function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((node) => {
    node.innerHTML = icon(node.dataset.icon);
  });
}

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function fmt(value, digits = 3) {
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits) : "—";
}

function pct(value, digits = 1) {
  const number = Number(value);
  return Number.isFinite(number) ? `${(number * 100).toFixed(digits)}%` : "—";
}

function statusMeta(result) {
  const status = result?.range_status;
  const angle = result?.geometry?.angle_status;
  if (status === "below_range" || status === "above_range" || status === "unreadable") {
    return { label: statusLabel(status), tone: "error" };
  }
  if (angle === "snapped_to_min") {
    return { label: "近零吸附", tone: "warn" };
  }
  if (status === "not_configured") {
    return { label: "范围未配置", tone: "neutral" };
  }
  if (status === "abnormal") {
    return { label: "超出配置范围", tone: "warn" };
  }
  if (status === "normal") {
    return { label: "正常", tone: "good" };
  }
  return { label: status || "待运行", tone: "neutral" };
}

function statusLabel(status) {
  return {
    below_range: "低于有效起始角",
    above_range: "高于有效结束角",
    unreadable: "无法读数",
    not_configured: "范围未配置",
    normal: "正常",
    abnormal: "超出配置范围",
  }[status] || status || "未知";
}

function angleLabel(status) {
  return {
    within_range: "有效角域",
    snapped_to_min: "近零吸附",
    below_range: "低于起始角",
    above_range: "高于结束角",
  }[status] || status || "—";
}

function polar(cx, cy, radius, degrees) {
  const radians = (degrees * Math.PI) / 180;
  return [cx + radius * Math.cos(radians), cy + radius * Math.sin(radians)];
}

function arcPath(cx, cy, radius, startDeg, sweepDeg, clockwise = true) {
  const [x1, y1] = polar(cx, cy, radius, startDeg);
  const [x2, y2] = polar(cx, cy, radius, startDeg + sweepDeg);
  const large = Math.abs(sweepDeg) > 180 ? 1 : 0;
  const sweep = clockwise ? 1 : 0;
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${radius} ${radius} 0 ${large} ${sweep} ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}

function dialSvg(result, compact = false) {
  if (!result) return "";
  const size = 160;
  const c = size / 2;
  const radius = 58;
  const start = Number(result.start_angle_deg ?? 139.26);
  const sweep = Number(result.sweep_deg ?? 268.78);
  const angle = Number(result.needle_angle_deg ?? start);
  const [nx, ny] = polar(c, c, radius - 10, angle);
  const ticks = Array.from({ length: 21 }, (_, index) => {
    const tickAngle = start + (sweep * index) / 20;
    const outer = polar(c, c, radius - 1, tickAngle);
    const inner = polar(c, c, radius - (index % 5 === 0 ? 9 : 5), tickAngle);
    return `<line x1="${outer[0]}" y1="${outer[1]}" x2="${inner[0]}" y2="${inner[1]}" class="${index % 5 === 0 ? "tick-major" : "tick-minor"}"/>`;
  }).join("");
  return `<svg viewBox="0 0 ${size} ${size}" role="img" aria-label="指针角度 ${fmt(angle, 1)} 度">
    <circle cx="${c}" cy="${c}" r="${radius + 9}" class="dial-housing"/>
    <path d="${arcPath(c, c, radius, start, sweep)}" class="dial-track"/>
    ${ticks}
    <line x1="${c}" y1="${c}" x2="${nx}" y2="${ny}" class="dial-needle"/>
    <circle cx="${c}" cy="${c}" r="4.2" class="dial-pin"/>
    ${compact ? "" : `<text x="${c}" y="${c + 31}" text-anchor="middle" class="dial-angle">${fmt(angle, 1)}°</text>`}
  </svg>`;
}

function geometryOverlay(result, width = 512, height = 512, options = {}) {
  if (!result?.geometry) return "";
  const geometry = result.geometry;
  const [cx, cy] = geometry.center_xy || [width / 2, height / 2];
  const radius = Number(geometry.dial_radius_px || 0);
  const [tx, ty] = geometry.needle_tip_xy || [cx, cy];
  const start = Number(result.start_angle_deg);
  const end = Number(result.end_angle_deg);
  const [sx, sy] = polar(cx, cy, radius, start);
  const [ex, ey] = polar(cx, cy, radius, end);
  const showAll = options.all !== false;
  return `<svg class="geometry-overlay" viewBox="0 0 ${width} ${height}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
    ${showAll ? `<circle cx="${cx}" cy="${cy}" r="${radius}" class="annotation-dial"/>` : ""}
    ${showAll ? `<line x1="${cx}" y1="${cy}" x2="${sx}" y2="${sy}" class="annotation-endpoint"/>` : ""}
    ${showAll ? `<line x1="${cx}" y1="${cy}" x2="${ex}" y2="${ey}" class="annotation-endpoint"/>` : ""}
    <line x1="${cx}" y1="${cy}" x2="${tx}" y2="${ty}" class="annotation-needle"/>
    <circle cx="${cx}" cy="${cy}" r="${Math.max(5, radius * 0.018)}" class="annotation-center"/>
  </svg>`;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || `请求失败：${response.status}`);
  }
  return payload;
}

async function loadData() {
  state.overview = await api("/api/overview");
  const [samples, batch, publicScenes, history] = await Promise.all([
    api("/api/samples"),
    api("/api/batch"),
    api("/api/public-scenes"),
    api("/api/history"),
  ]);
  state.samples = samples.samples;
  state.batch = batch;
  state.publicScenes = publicScenes;
  state.history = history.history;
  if (!state.workbench.selectedId) {
    state.workbench.selectedId =
      state.samples.find((sample) => sample.filename.includes("_11.jpg"))?.id ||
      state.samples[0]?.id;
  }
  document.getElementById("history-count").textContent = state.history.length;
  document.getElementById("loading-screen").hidden = true;
}

function setView(view) {
  if (!PAGE_META[view]) return;
  state.currentView = view;
  document.querySelectorAll("[data-nav]").forEach((node) => {
    node.classList.toggle("is-active", node.dataset.nav === view);
  });
  document.getElementById("page-title").textContent = PAGE_META[view][0];
  window.history.replaceState(null, "", `#${view}`);
  render();
  window.scrollTo({ top: 0, behavior: "auto" });
}

function render() {
  const root = document.getElementById("view-root");
  const renderers = {
    overview: renderOverview,
    workbench: renderWorkbench,
    batch: renderBatch,
    public: renderPublic,
    history: renderHistory,
  };
  root.innerHTML = renderers[state.currentView]();
  hydrateIcons(root);
}

function pageConclusion(label, text, tag) {
  return `<div class="page-conclusion">
    <span class="conclusion-tag">${esc(tag)}</span>
    <span><strong>${esc(label)}</strong> ${text}</span>
    <span class="conclusion-tag">${esc(state.overview?.pipeline?.online_inference_label || "本地结果")}</span>
  </div>`;
}

function renderOverview() {
  const overview = state.overview;
  if (!overview) return "";
  const sample = overview.real_sample;
  const result = sample.result;
  const batch = overview.batch.summary;
  const publicStats = overview.public;
  const metricData = [
    ["MAE", fmt(batch.mae_bar, 4), "bar", "19 张有人工读数的同表联调图"],
    ["RMSE", fmt(batch.rmse_bar, 4), "bar", "最大绝对误差 " + fmt(batch.max_absolute_error_bar, 4) + " bar"],
    ["半最小刻度内", pct(batch.within_half_tick_rate), "", "容差 ±" + fmt(batch.half_tick_tolerance_bar, 3) + " bar"],
    ["公开场景三类齐全", `${publicStats.all_three_classes_present}/${publicStats.total}`, "", "仅分割目标覆盖，不是精度"],
  ];

  return `
    ${pageConclusion(
      "链路已跑通。",
      "当前可核验的是“RLE JSON → 三类掩膜 → 几何读数 → 证据图”；在线模型调用与正常范围仍未接入。",
      "真实样例"
    )}
    <section class="hero">
      <div class="hero-copy">
        <div class="hero-kicker">从分割掩膜到可核验示数</div>
        <h2>让每一次读数<br>都留下<span class="accent">证据链</span></h2>
        <p>同一张仪表图，可以回看三类掩膜、表盘中心、指针线、角度、读数与拒识原因。首批原型直接调用现有 Python 读数模块，不把展示数据写成实时推理。</p>
        <div class="hero-claims">
          <div class="hero-claim"><strong>${overview.batch.sample_count} 张</strong>同表联调</div>
          <div class="hero-claim"><strong>${publicStats.total} 张</strong>公开场景</div>
          <div class="hero-claim"><strong>${esc(overview.calibration.unit)}</strong>当前单位</div>
        </div>
        <div class="hero-actions">
          <button class="button button-primary" data-action="open-workbench">
            打开单图工作台 ${icon("arrow")}
          </button>
          <button class="button button-ghost" data-action="open-batch">查看联调证据</button>
        </div>
      </div>
      <div class="hero-instrument">
        <div class="instrument-frame">
          <div class="instrument-image-wrap">
            <img src="${esc(sample.image_url)}" alt="真实压力表样例原图">
            ${geometryOverlay(result)}
            <div class="instrument-readout">
              <span>当前显示值</span>
              <strong>${fmt(result.display_value, 2)}<small> ${esc(result.unit)}</small></strong>
              <small>${fmt(result.needle_angle_deg, 3)}° · 可信度 ${pct(result.confidence)}</small>
            </div>
          </div>
          <div class="instrument-caption">
            <p><strong>真实 Roboflow RLE 样例</strong>推理 ${esc(sample.inference_id.slice(0, 8))} · 表盘中心 ${fmt(result.geometry.center_xy[0], 1)}, ${fmt(result.geometry.center_xy[1], 1)}</p>
            <span class="instrument-stamp">范围未配置</span>
          </div>
        </div>
      </div>
    </section>

    <section class="metric-band" aria-label="核心指标">
      ${metricData.map(([label, value, unit, note]) => `
        <article class="metric-cell">
          <div class="metric-label"><span class="dot"></span>${esc(label)}</div>
          <div class="metric-value">${value}${unit ? `<small>${esc(unit)}</small>` : ""}</div>
          <div class="metric-note">${esc(note)}</div>
        </article>
      `).join("")}
    </section>

    <section>
      <div class="section-heading">
        <div>
          <p class="eyebrow">Measured pipeline</p>
          <h2>一条可回看的读数链</h2>
          <p>每一步都保留可定位的中间量；异常发生在哪一步，就在结果里停止在哪一步。</p>
        </div>
        <span class="heading-note">离线 · 单图 · 可追溯</span>
      </div>
      <div class="process-chain">
        ${[
          ["01", "输入预测", "原图与 Roboflow RLE JSON", "image"],
          ["02", "三类掩膜", "表盘、指针、刻度分别解码", "layers"],
          ["03", "表盘几何", "拟合中心与半径", "crosshair"],
          ["04", "指针角度", "从掩膜方向拟合尖端", "chart"],
          ["05", "量程换算", "按标定起止角计算示数", "grid"],
          ["06", "可信与拒识", "吸附、越界、证据图与 JSON", "code"],
        ].map(([index, title, copy, iconName]) => `
          <article class="process-step">
            <div class="process-index"><span>${index}</span><span class="process-icon">${icon(iconName)}</span></div>
            <h3>${title}</h3>
            <p>${copy}</p>
          </article>
        `).join("")}
      </div>
    </section>

    <section class="overview-lower">
      <article class="evidence-feature">
        <div class="evidence-feature-image">
          <img src="${esc(sample.evidence_url)}" alt="真实样例证据图">
          <span class="image-index">EVIDENCE / 92a6ca36</span>
        </div>
        <div class="evidence-feature-copy">
          <p class="eyebrow">Current evidence</p>
          <h3>不是只有一个数字</h3>
          <p>同一份结果同时固定了指针方向、表盘几何、起止角与置信度，便于复核。</p>
          <dl class="reading-facts">
            <div class="reading-fact"><dt>指针角度</dt><dd>${fmt(result.needle_angle_deg, 3)}°</dd></div>
            <div class="reading-fact"><dt>原始示数</dt><dd>${fmt(result.value, 4)} bar</dd></div>
            <div class="reading-fact"><dt>最小刻度显示</dt><dd>${fmt(result.display_value, 2)} bar</dd></div>
            <div class="reading-fact"><dt>可信度</dt><dd>${pct(result.confidence, 2)}</dd></div>
            <div class="reading-fact"><dt>表盘半径</dt><dd>${fmt(result.geometry.dial_radius_px, 2)} px</dd></div>
          </dl>
        </div>
      </article>
      <aside class="boundary-panel">
        <p class="eyebrow">Accuracy boundaries</p>
        <h3>结论带上，也带上边界</h3>
        <div class="boundary-list">
          <div class="boundary-item"><span>1</span><div><strong>20 张不是独立泛化集</strong><p>含训练、验证、测试切分，只证明同表流程联调。</p></div></div>
          <div class="boundary-item"><span>2</span><div><strong>47 张不计算读数误差</strong><p>不同表型、量程和单位不同，只检查三类目标覆盖。</p></div></div>
          <div class="boundary-item"><span>3</span><div><strong>当前正常范围为空</strong><p>结果标记为 not_configured，不擅自判定超限。</p></div></div>
        </div>
      </aside>
    </section>
  `;
}

function previewForSample(sample) {
  return {
    id: `preview-${sample.id}`,
    created_at: "",
    source: "dataset_v2_20",
    sample_id: sample.id,
    filename: sample.filename,
    config_id: "pressure_gauge_0_2_5",
    result: sample.result,
    status_label: statusMeta(sample.result).label,
    angle_status_label: angleLabel(sample.angle_status),
    detections: [],
    input_url: sample.image_url,
    evidence_url: sample.evidence_url,
    masks: null,
    warnings: [
      "这是已保存结果预览。点击“运行本地读数”会重新调用现有 Python 模块。",
      ...(sample.notes ? [sample.notes] : []),
    ],
    preview: true,
    image_width: 512,
    image_height: 512,
  };
}

function renderWorkbench() {
  const selected = state.samples.find(
    (sample) => sample.id === state.workbench.selectedId
  );
  const analysis =
    state.workbench.analysis ||
    (selected ? previewForSample(selected) : null);
  const filteredSamples = state.samples.filter((sample) =>
    sample.filename.toLowerCase().includes(state.workbench.sampleQuery.toLowerCase()) ||
    sample.split.toLowerCase().includes(state.workbench.sampleQuery.toLowerCase())
  );

  return `
    ${pageConclusion(
      "单图工作台调用现有 Python 读数模块。",
      "选择联调样例，或上传原图与 Roboflow RLE JSON；运行后生成新证据图并写入本地历史。",
      "本地分析"
    )}
    <div class="workbench-layout">
      <aside class="workbench-sidebar">
        <div class="panel-head">
          <h3>输入与配置</h3>
          <span class="panel-step">STEP / 01</span>
        </div>
        <div class="segmented">
          <button class="segment-button ${state.workbench.mode === "saved" ? "is-active" : ""}" data-workbench-mode="saved">已保存样例</button>
          <button class="segment-button ${state.workbench.mode === "upload" ? "is-active" : ""}" data-workbench-mode="upload">上传文件</button>
        </div>
        <div class="sidebar-content">
          ${state.workbench.mode === "saved" ? `
            <div class="search-box">
              ${icon("search")}
              <input id="sample-search" type="search" placeholder="搜索文件名或 split" value="${esc(state.workbench.sampleQuery)}">
            </div>
            <div class="sample-list">
              ${filteredSamples.map((sample) => `
                <button class="sample-item ${sample.id === selected?.id ? "is-selected" : ""}" data-sample-id="${esc(sample.id)}">
                  <img class="sample-thumb" src="${esc(sample.image_url)}" alt="" loading="lazy">
                  <span class="sample-info">
                    <strong>${esc(sample.filename)}</strong>
                    <span><em>${esc(sample.split)}</em><em>${esc(statusMeta(sample.result).label)}</em></span>
                  </span>
                  <span class="sample-value">${sample.display_value == null ? "拒识" : fmt(sample.display_value, 2)}<small>${esc(sample.result.unit || "bar")}</small></span>
                </button>
              `).join("") || `<div class="content-note">没有匹配样例。</div>`}
            </div>
          ` : `
            <div class="upload-pane">
              <label class="drop-zone" data-drop="image">
                <input type="file" id="image-upload" accept="image/png,image/jpeg,image/webp">
                ${icon("image")}
                <strong>选择仪表原图</strong>
                <span>JPG / PNG / WebP</span>
              </label>
              <div class="file-name" id="image-file-name">${esc(state.workbench.imageFile?.name || "尚未选择原图")}</div>
              <label class="drop-zone" data-drop="json">
                <input type="file" id="json-upload" accept="application/json,.json">
                ${icon("code")}
                <strong>选择 Roboflow JSON</strong>
                <span>需包含三类 rle_mask</span>
              </label>
              <div class="file-name" id="json-file-name">${esc(state.workbench.predictionFile?.name || "尚未选择预测 JSON")}</div>
            </div>
          `}
          <div class="field" style="margin-top: 13px">
            <label for="config-select">仪表配置</label>
            <select id="config-select">
              <option value="pressure_gauge_0_2_5">0–2.5 bar · 当前标定</option>
            </select>
          </div>
        </div>
        <div class="sidebar-run">
          <button class="button button-teal" id="run-analysis" ${state.workbench.busy ? "disabled" : ""}>
            ${state.workbench.busy ? "正在运行本地读数…" : `运行本地读数 ${icon("arrow")}`}
          </button>
        </div>
      </aside>
      <div class="workbench-main">
        ${analysis ? renderAnalysis(analysis) : renderResultEmpty()}
      </div>
    </div>
  `;
}

function renderResultEmpty() {
  return `<div class="result-empty">
    <div class="empty-dial"></div>
    <h2>等待一张仪表图</h2>
    <p>左侧选择真实样例或上传原图与预测 JSON。运行后，掩膜、几何和读数会一起出现在这里。</p>
  </div>`;
}

function renderAnalysis(analysis) {
  const result = analysis.result;
  const status = statusMeta(result);
  const sourceLabel =
    analysis.source === "upload"
      ? "用户上传"
      : analysis.source === "dataset_v2_20"
        ? "同表联调集"
        : "真实样例";
  const maskCards = analysis.masks
    ? [
        ["gauge dial", "表盘", analysis.masks["gauge dial"]],
        ["needle", "指针", analysis.masks.needle],
        ["ticks", "刻度", analysis.masks.ticks],
      ].filter(([, , url]) => url)
    : [];
  const geometry = result.geometry;
  const width = analysis.image_width || 512;
  const height = analysis.image_height || 512;

  return `
    <div class="result-topline">
      <div class="result-source">
        <span class="source-tag">${esc(sourceLabel)}</span>
        <strong title="${esc(analysis.filename)}">${esc(analysis.filename)}</strong>
        ${analysis.preview ? `<span class="status-pill compact status-neutral">保存结果预览</span>` : ""}
      </div>
      <div class="result-actions">
        <button class="button button-ghost" data-action="show-json">${icon("code")} 查看 JSON</button>
        <button class="button button-ghost" data-action="download-result" ${analysis.preview ? "disabled" : ""}>${icon("download")} 导出结果</button>
      </div>
    </div>
    <div class="result-grid">
      <div class="viewer-panel">
        <div class="viewer-toolbar">
          <div class="viewer-mode">
            <button class="mode-button is-active" data-viewer-mode="photo">原图 + 几何</button>
            <button class="mode-button" data-viewer-mode="evidence">证据图</button>
          </div>
          <div class="overlay-toggles">
            <label class="toggle"><input type="checkbox" checked data-annotation="needle"> 指针线</label>
            <label class="toggle"><input type="checkbox" checked data-annotation="dial"> 表盘环</label>
            <label class="toggle"><input type="checkbox" checked data-annotation="endpoints"> 起止角</label>
          </div>
        </div>
        <div class="viewer-stage" id="viewer-stage">
          <img id="main-viewer-image" src="${esc(analysis.input_url)}" alt="仪表原图及几何标注">
          <div id="main-annotation">${geometryOverlay(result, width, height)}</div>
        </div>
        <div class="mask-grid">
          <button class="mask-card" data-lightbox="${esc(analysis.input_url)}">
            <img src="${esc(analysis.input_url)}" alt="原图缩略图" loading="lazy">
            <span>原图</span>
          </button>
          ${maskCards.map(([role, label, url]) => `
            <button class="mask-card" data-lightbox="${esc(url)}">
              <img src="${esc(url)}" alt="${esc(label)}掩膜" loading="lazy">
              <span>${esc(label)}掩膜</span>
            </button>
          `).join("")}
          <button class="mask-card" data-lightbox="${esc(analysis.evidence_url)}">
            <img src="${esc(analysis.evidence_url)}" alt="完整证据图" loading="lazy">
            <span>证据图</span>
          </button>
        </div>
        ${!analysis.masks ? `<div class="content-note" style="margin-top: 9px">当前为已保存结果预览；运行后会显示本次解码出的三类掩膜。</div>` : ""}
      </div>
      <aside class="readout-panel">
        <div class="readout-primary">
          <div>
            <div class="readout-value-label">最小刻度显示值</div>
            <div class="readout-value${result.display_value == null ? " is-rejected" : ""}">${result.display_value == null ? "拒识" : fmt(result.display_value, 2)}<small>${esc(result.unit)}</small></div>
          </div>
          <span class="status-pill status-${status.tone}">${esc(status.label)}</span>
        </div>
        <div class="dial-summary">
          <div class="mini-gauge">${dialSvg(result)}</div>
          <div class="dial-facts">
            <div class="dial-fact"><span>指针角度</span><strong>${fmt(result.needle_angle_deg, 3)}°</strong></div>
            <div class="dial-fact"><span>角度状态</span><strong>${esc(angleLabel(geometry.angle_status))}</strong></div>
            <div class="dial-fact"><span>可信度</span><strong>${pct(result.confidence, 2)}</strong></div>
            <div class="dial-fact"><span>原始示数</span><strong>${result.value == null ? "拒识" : fmt(result.value, 4) + " " + result.unit}</strong></div>
          </div>
        </div>
        <div class="readout-section">
          <h4>几何与刻度</h4>
          <div class="geometry-list">
            <div class="geometry-row"><span>表盘中心</span><span>${fmt(geometry.center_xy?.[0], 2)}, ${fmt(geometry.center_xy?.[1], 2)}</span></div>
            <div class="geometry-row"><span>表盘半径</span><span>${fmt(geometry.dial_radius_px, 2)} px</span></div>
            <div class="geometry-row"><span>指针长度</span><span>${fmt(geometry.needle_length_px, 2)} px</span></div>
            <div class="geometry-row"><span>刻度峰值</span><span>${geometry.tick_peak_count ?? 0}</span></div>
            <div class="geometry-row"><span>起止角</span><span>${fmt(result.start_angle_deg, 1)}° → ${fmt(result.end_angle_deg, 1)}°</span></div>
            <div class="geometry-row"><span>最小刻度</span><span>${fmt(result.min_tick, 2)} ${esc(result.unit)}</span></div>
          </div>
        </div>
        ${analysis.detections?.length ? `
          <div class="readout-section">
            <h4>上游目标置信度</h4>
            <div class="detection-list">
              ${analysis.detections.map((detection) => `
                <div class="detection-row"><span>${esc(detection.class)}</span><span>${pct(detection.confidence, 2)}</span></div>
              `).join("")}
            </div>
          </div>
        ` : ""}
        <div class="readout-section">
          <h4>口径提示</h4>
          <div class="warning-list">
            ${(analysis.warnings || []).map((warning) => `<div class="warning-item">${esc(warning)}</div>`).join("") || `<div class="content-note">无附加提示。</div>`}
          </div>
        </div>
      </aside>
    </div>
  `;
}

function renderBatch() {
  const batch = state.batch;
  if (!batch) return "";
  const summary = batch.summary;
  const rows = batch.rows.filter((row) => {
    if (state.batchFilter === "all") return true;
    if (state.batchFilter === "test" || state.batchFilter === "valid" || state.batchFilter === "train") {
      return row.split === state.batchFilter;
    }
    if (state.batchFilter === "exception") {
      return row.range_status !== "not_configured" || row.angle_status === "snapped_to_min";
    }
    return true;
  });
  return `
    ${pageConclusion(
      "20 张同表联调已完成。",
      "这里显示流程误差与边界处理，不把训练/验证/测试混合样本称为独立泛化测试。",
      "联调集"
    )}
    <section class="batch-hero">
      <div class="batch-copy">
        <p class="eyebrow">Same-gauge workflow validation</p>
        <h2>读数链路<br>在统一表型上闭环</h2>
        <p>${esc(batch.scope_note)} 19 张有人工读数，1 张疑似低于零刻度，不参与误差统计。</p>
        <div class="batch-scale">
          <div class="scale-cell"><span>MAE</span><strong>${fmt(summary.mae_bar, 4)}</strong></div>
          <div class="scale-cell"><span>RMSE</span><strong>${fmt(summary.rmse_bar, 4)}</strong></div>
          <div class="scale-cell"><span>半刻度命中</span><strong>${pct(summary.within_half_tick_rate)}</strong></div>
          <div class="scale-cell"><span>平均可信度</span><strong>${pct(summary.mean_confidence)}</strong></div>
        </div>
      </div>
      <div class="batch-dashboard">
        <img src="${esc(batch.dashboard_url)}" alt="批量读数联调评估图">
      </div>
    </section>
    <section class="data-panel">
      <div class="data-panel-head">
        <div>
          <h3>逐图结果</h3>
          <span class="heading-note">${rows.length} / ${batch.rows.length} 条</span>
        </div>
        <div class="data-tools">
          <select class="filter-select" id="batch-filter">
            <option value="all" ${state.batchFilter === "all" ? "selected" : ""}>全部切分</option>
            <option value="test" ${state.batchFilter === "test" ? "selected" : ""}>测试 5 张</option>
            <option value="valid" ${state.batchFilter === "valid" ? "selected" : ""}>验证 10 张</option>
            <option value="train" ${state.batchFilter === "train" ? "selected" : ""}>训练 5 张</option>
            <option value="exception" ${state.batchFilter === "exception" ? "selected" : ""}>边界案例</option>
          </select>
          <button class="button button-ghost" data-lightbox="${esc(batch.contact_sheet_url)}">${icon("image")} 证据联系表</button>
          <a class="button button-ghost" href="${esc(batch.csv_url)}" download>${icon("download")} CSV</a>
        </div>
      </div>
      <div class="data-table-wrap">
        <table class="data-table">
          <thead><tr><th>样本</th><th>切分</th><th>人工读数</th><th>显示值</th><th>绝对误差</th><th>角度状态</th><th>可信度</th><th></th></tr></thead>
          <tbody>
            ${rows.map((row) => {
              const sample = state.samples.find((item) => item.filename === row.filename);
              return `<tr>
                <td><div class="table-file"><button class="table-thumb-button" data-lightbox="${esc(row.evidence_url)}" aria-label="查看 ${esc(row.filename)} 证据图"><img class="table-thumb" src="${esc(row.evidence_url)}" alt="" loading="lazy"></button><div><strong>${esc(row.filename)}</strong><span>${esc(row.notes || "同表 512 × 512")}</span></div></div></td>
                <td>${esc(row.split)}</td>
                <td class="number-cell">${row.truth_bar ? row.truth_bar + " bar" : "未计分"}</td>
                <td class="number-cell">${row.display_value_bar ? row.display_value_bar + " bar" : "拒识"}</td>
                <td class="number-cell">${row.absolute_error_bar || "—"}</td>
                <td><span class="status-pill compact ${row.angle_status === "snapped_to_min" ? "status-warn" : row.range_status === "below_range" ? "status-error" : "status-good"}">${esc(angleLabel(row.angle_status))}</span></td>
                <td class="number-cell">${pct(Number(row.confidence), 1)}</td>
                <td>${sample ? `<button class="link-button" data-open-sample="${esc(sample.id)}">在单图中打开</button>` : ""}</td>
              </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>
    </section>
  `;
}

function renderPublic() {
  const data = state.publicScenes;
  if (!data) return "";
  const summary = data.summary;
  const coverage = [
    ["表盘", summary.dial_present, summary.total],
    ["指针", summary.needle_present, summary.total],
    ["刻度", summary.ticks_present, summary.total],
    ["三类齐全", summary.all_three_classes_present, summary.total],
  ];
  const scenes = data.scenes.filter((scene) => {
    const matchesFilter =
      state.publicFilter === "all" || scene.status === state.publicFilter;
    const needle = state.publicQuery.toLowerCase();
    return (
      matchesFilter &&
      (!needle ||
        scene.filename.toLowerCase().includes(needle) ||
        scene.title.toLowerCase().includes(needle))
    );
  });
  return `
    ${pageConclusion(
      "47 张公开场景完成定性诊断。",
      "统计的是三类目标是否出现；因为没有像素级标注与统一读数真值，这里不计算 IoU、Dice 或读数 MAE。",
      "定性覆盖"
    )}
    <section class="public-overview">
      <div class="coverage-panel">
        <p class="eyebrow">Public scene coverage</p>
        <h2>47 张外部压力表照片</h2>
        <p>${esc(summary.scope_note)}</p>
        ${coverage.map(([label, value, total]) => `
          <div class="coverage-row">
            <span>${label}</span>
            <div class="coverage-track"><div class="coverage-fill" style="width:${(value / total) * 100}%"></div></div>
            <strong>${value}/${total}</strong>
          </div>
        `).join("")}
      </div>
      <button class="public-contact" type="button" data-lightbox="${esc(summary.contact_sheet_url)}" title="查看完整公开场景联系表">
        <img src="${esc(summary.contact_sheet_url)}" alt="47 张公开场景诊断叠加联系表">
      </button>
    </section>
    <section class="data-panel">
      <div class="data-panel-head">
        <div>
          <h3>场景诊断</h3>
          <span class="heading-note">点击图片查看原尺寸叠加</span>
        </div>
        <div class="data-tools">
          <div class="search-box" style="margin:0; min-width:210px">
            ${icon("search")}
            <input id="public-search" type="search" placeholder="搜索文件名或标题" value="${esc(state.publicQuery)}">
          </div>
          <select class="filter-select" id="public-filter">
            <option value="all" ${state.publicFilter === "all" ? "selected" : ""}>全部状态</option>
            <option value="segmentation_complete" ${state.publicFilter === "segmentation_complete" ? "selected" : ""}>三类齐全</option>
            <option value="dial_needle" ${state.publicFilter === "dial_needle" ? "selected" : ""}>表盘 + 指针</option>
            <option value="dial_only" ${state.publicFilter === "dial_only" ? "selected" : ""}>仅表盘</option>
            <option value="geometry_error:ValueError" ${state.publicFilter === "geometry_error:ValueError" ? "selected" : ""}>几何失败</option>
          </select>
        </div>
      </div>
      <div class="scene-grid">
        ${scenes.map((scene) => `
          <button class="scene-card" data-lightbox="${esc(scene.overlay_url)}" title="查看 ${esc(scene.title)}">
            <div class="scene-image">
              <img src="${esc(scene.overlay_url)}" alt="${esc(scene.title)} 诊断叠加" loading="eager">
              <span class="scene-status">${esc(scene.status_label)}</span>
            </div>
            <div class="scene-copy">
              <strong>${esc(scene.title)}</strong>
              <span>${esc(scene.license || "许可未标注")} · 表盘 ${pct(Number(scene.dial_confidence), 1)}</span>
            </div>
          </button>
        `).join("") || `<div class="content-note">没有匹配场景。</div>`}
      </div>
    </section>
  `;
}

function renderHistory() {
  const items = state.history;
  return `
    ${pageConclusion(
      "历史只保存在本机。",
      "每次重新运行都会写入新的分析记录和证据图；JSON 导出包含判定、几何、掩膜与上游置信度。",
      "本机记录"
    )}
    <div class="section-heading">
      <div>
        <p class="eyebrow">Local run history</p>
        <h2>最近分析</h2>
        <p>最多保留 100 条；这里不混入已有的批量结果文件。</p>
      </div>
      ${items.length ? `<button class="button button-ghost" data-action="clear-history">清空记录</button>` : ""}
    </div>
    ${items.length ? `<div class="history-list">
      ${items.map((item) => {
        const status = statusMeta(item.result);
        return `<article class="history-row">
          <img class="history-evidence" src="${esc(item.evidence_url)}" alt="证据图缩略图" loading="lazy">
          <div class="history-file">
            <strong title="${esc(item.filename)}">${esc(item.filename)}</strong>
            <span>${new Date(item.created_at).toLocaleString("zh-CN", { hour12: false })} · ${esc(item.source === "upload" ? "上传" : "联调样例")}</span>
          </div>
          <div class="history-metric display"><span>显示值</span><strong>${item.result.display_value == null ? "拒识" : fmt(item.result.display_value, 2) + " " + item.result.unit}</strong></div>
          <div class="history-metric angle"><span>指针角度</span><strong>${fmt(item.result.needle_angle_deg, 1)}°</strong></div>
          <div class="history-metric confidence"><span>可信度</span><strong>${pct(item.result.confidence, 1)}%</strong></div>
          <span class="status-pill status-${status.tone}">${esc(status.label)}</span>
          <div class="history-actions">
            <button class="link-button" data-open-history="${esc(item.id)}">查看</button>
            <a class="link-button" href="${esc(item.export_url)}" download>JSON</a>
          </div>
        </article>`;
      }).join("")}
    </div>` : `<div class="empty-state">
      <h2>还没有本地分析记录</h2>
      <p>运行任意一个保存样例或上传预测 JSON 后，这里会出现时间、读数、可信度与证据图。</p>
      <button class="button button-primary" data-action="open-workbench">去运行第一张图</button>
    </div>`}
  `;
}

async function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

async function runAnalysis() {
  if (state.workbench.busy) return;
  state.workbench.busy = true;
  render();
  try {
    let payload;
    if (state.workbench.mode === "saved") {
      payload = {
        sample_id: state.workbench.selectedId,
        config_id: "pressure_gauge_0_2_5",
      };
    } else {
      if (!state.workbench.imageFile || !state.workbench.predictionFile) {
        throw new Error("请同时选择原图和 Roboflow JSON");
      }
      payload = {
        image_name: state.workbench.imageFile.name,
        image_base64: await fileToBase64(state.workbench.imageFile),
        prediction_text: await state.workbench.predictionFile.text(),
        config_id: "pressure_gauge_0_2_5",
      };
    }
    const data = await api("/api/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.workbench.analysis = data.analysis;
    const history = await api("/api/history");
    state.history = history.history;
    document.getElementById("history-count").textContent = state.history.length;
    showToast(`本地读数完成：${data.analysis.result.display_value ?? "拒识"} ${data.analysis.result.unit}`);
  } catch (error) {
    showToast(error.message, true);
  } finally {
    state.workbench.busy = false;
    render();
  }
}

function showToast(message, isError = false) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.classList.add("is-visible");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => {
    toast.classList.remove("is-visible");
  }, 3200);
}

function showJson(analysis) {
  state.dialogPayload = analysis;
  const dialog = document.getElementById("json-dialog");
  document.getElementById("json-content").textContent = JSON.stringify(analysis, null, 2);
  dialog.showModal();
}

function showLightbox(url) {
  let lightbox = document.getElementById("lightbox");
  if (!lightbox) {
    lightbox = document.createElement("div");
    lightbox.id = "lightbox";
    lightbox.className = "lightbox";
    lightbox.innerHTML = `<button class="icon-button lightbox-close" aria-label="关闭">${icon("close")}</button><img alt="原尺寸证据图">`;
    document.body.appendChild(lightbox);
    lightbox.addEventListener("click", (event) => {
      if (event.target === lightbox || event.target.closest(".lightbox-close")) {
        lightbox.hidden = true;
      }
    });
  }
  lightbox.querySelector("img").src = url;
  lightbox.hidden = false;
}

function updateOverlayVisibility() {
  const svg = document.querySelector("#main-annotation svg");
  if (!svg) return;
  const dial = document.querySelector('[data-annotation="dial"]')?.checked;
  const endpoints = document.querySelector('[data-annotation="endpoints"]')?.checked;
  const needle = document.querySelector('[data-annotation="needle"]')?.checked;
  svg.querySelector(".annotation-dial")?.toggleAttribute("hidden", !dial);
  svg.querySelectorAll(".annotation-endpoint").forEach((node) => {
    node.toggleAttribute("hidden", !endpoints);
  });
  svg.querySelector(".annotation-needle")?.toggleAttribute("hidden", !needle);
}

function bindEvents() {
  document.addEventListener("click", async (event) => {
    const nav = event.target.closest("[data-nav]");
    if (nav) {
      event.preventDefault();
      setView(nav.dataset.nav);
      return;
    }

    const action = event.target.closest("[data-action]")?.dataset.action;
    if (action === "open-workbench") {
      setView("workbench");
      return;
    }
    if (action === "open-batch") {
      setView("batch");
      return;
    }
    if (action === "show-json") {
      const selected = state.samples.find((sample) => sample.id === state.workbench.selectedId);
      const analysis = state.workbench.analysis || (selected ? previewForSample(selected) : null);
      if (analysis) showJson(analysis);
      return;
    }
    if (action === "download-result") {
      const analysis = state.workbench.analysis;
      if (analysis && !analysis.preview) {
        const link = document.createElement("a");
        link.href = analysis.export_url;
        link.download = "";
        link.click();
      }
      return;
    }
    if (action === "clear-history") {
      if (!window.confirm("清空本机历史索引？已生成的证据图仍保留在 runtime 目录。")) return;
      try {
        await api("/api/history", { method: "DELETE" });
        state.history = [];
        document.getElementById("history-count").textContent = "0";
        render();
        showToast("历史索引已清空");
      } catch (error) {
        showToast(error.message, true);
      }
      return;
    }

    const sampleButton = event.target.closest("[data-sample-id]");
    if (sampleButton) {
      state.workbench.selectedId = sampleButton.dataset.sampleId;
      state.workbench.analysis = null;
      render();
      return;
    }

    const modeButton = event.target.closest("[data-workbench-mode]");
    if (modeButton) {
      state.workbench.mode = modeButton.dataset.workbenchMode;
      state.workbench.analysis = state.workbench.mode === "saved" ? state.workbench.analysis : null;
      render();
      return;
    }

    const viewerMode = event.target.closest("[data-viewer-mode]");
    if (viewerMode) {
      const selected = state.samples.find((sample) => sample.id === state.workbench.selectedId);
      const analysis = state.workbench.analysis || (selected ? previewForSample(selected) : null);
      if (!analysis) return;
      const mode = viewerMode.dataset.viewerMode;
      document.querySelectorAll("[data-viewer-mode]").forEach((node) => {
        node.classList.toggle("is-active", node === viewerMode);
      });
      document.getElementById("main-viewer-image").src =
        mode === "evidence" ? analysis.evidence_url : analysis.input_url;
      document.getElementById("main-annotation").style.display =
        mode === "evidence" ? "none" : "block";
      return;
    }

    if (event.target.closest("#run-analysis")) {
      runAnalysis();
      return;
    }

    const sampleOpen = event.target.closest("[data-open-sample]");
    if (sampleOpen) {
      state.workbench.mode = "saved";
      state.workbench.selectedId = sampleOpen.dataset.openSample;
      state.workbench.analysis = null;
      setView("workbench");
      return;
    }

    const historyOpen = event.target.closest("[data-open-history]");
    if (historyOpen) {
      const item = state.history.find((entry) => entry.id === historyOpen.dataset.openHistory);
      if (item) {
        state.workbench.analysis = item;
        setView("workbench");
      }
      return;
    }

    const lightboxTarget = event.target.closest("[data-lightbox]");
    if (lightboxTarget) {
      showLightbox(lightboxTarget.dataset.lightbox);
      return;
    }
  });

  document.addEventListener("search", (event) => {
    if (event.target.id === "sample-search") {
      state.workbench.sampleQuery = event.target.value;
      render();
      document.getElementById("sample-search")?.focus();
    }
  });

  document.addEventListener("input", (event) => {
    if (event.target.id === "sample-search") {
      state.workbench.sampleQuery = event.target.value;
      const cursor = event.target.selectionStart;
      render();
      const input = document.getElementById("sample-search");
      if (input) {
        input.focus();
        input.setSelectionRange(cursor, cursor);
      }
    }
    if (event.target.id === "public-search") {
      state.publicQuery = event.target.value;
    }
  });

  document.addEventListener("change", (event) => {
    if (event.target.id === "batch-filter") {
      state.batchFilter = event.target.value;
      render();
    }
    if (event.target.id === "public-filter") {
      state.publicFilter = event.target.value;
      render();
    }
    if (event.target.id === "public-search") {
      state.publicQuery = event.target.value;
      render();
    }
    if (event.target.id === "image-upload") {
      state.workbench.imageFile = event.target.files[0] || null;
      render();
    }
    if (event.target.id === "json-upload") {
      state.workbench.predictionFile = event.target.files[0] || null;
      render();
    }
    if (event.target.matches("[data-annotation]")) {
      updateOverlayVisibility();
    }
  });

  document.getElementById("refresh-button").addEventListener("click", async () => {
    try {
      await loadData();
      render();
      showToast("真实数据已刷新");
    } catch (error) {
      showToast(error.message, true);
    }
  });

  document.getElementById("dialog-close").addEventListener("click", () => {
    document.getElementById("json-dialog").close();
  });
  document.getElementById("json-dialog").addEventListener("click", (event) => {
    if (event.target === event.currentTarget) event.currentTarget.close();
  });
  document.getElementById("copy-json").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(
        document.getElementById("json-content").textContent
      );
      showToast("JSON 已复制");
    } catch {
      showToast("浏览器未允许剪贴板访问", true);
    }
  });
  document.getElementById("download-json").addEventListener("click", () => {
    const payload = state.dialogPayload;
    if (payload?.export_url) {
      const link = document.createElement("a");
      link.href = payload.export_url;
      link.download = "";
      link.click();
      return;
    }
    const blob = new Blob(
      [document.getElementById("json-content").textContent],
      { type: "application/json" }
    );
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "gauge-result.json";
    link.click();
    URL.revokeObjectURL(link.href);
  });
}

async function init() {
  hydrateIcons();
  bindEvents();
  try {
    await loadData();
    const hashView = window.location.hash.replace("#", "");
    if (PAGE_META[hashView]) state.currentView = hashView;
    setView(state.currentView);
  } catch (error) {
    document.getElementById("loading-screen").innerHTML = `
      <div class="empty-state">
        <h2>无法连接本地读数引擎</h2>
        <p>${esc(error.message)}</p>
        <button class="button button-primary" onclick="location.reload()">重新连接</button>
      </div>
    `;
  }
}

init();
