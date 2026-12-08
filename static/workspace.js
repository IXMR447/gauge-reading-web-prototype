function modelReadiness() {
  const w = state.workspace;
  const selected = w.models.find(m => m.id === w.active_model);
  if (!selected) return '尚未导入分割模型。请先在“模型与推理配置”中导入你们训练的权重。';
  if (!w.runtime_available) return `已选 ${esc(selected.name)}；本地推理依赖尚未安装。`;
  return `当前模型：${esc(selected.name)} · ${selected.status === 'inference_verified' ? '已有成功推理记录' : '已导入，待首次推理验证'}。当前仅支持单仪表图片。`;
}

function field(label, name, value, type='number', attributes='') {
  return `<label class="config-field">${label}<input name="${name}" type="${type}" value="${esc(value ?? '')}" ${attributes}></label>`;
}

function renderModels() {
  const w = state.workspace, params = w.inference;
  return `<section class="config-intro"><h2>分割模型与几何读数分别配置</h2><p>分割权重从图片提取表盘、指针和主要刻度；Python几何算法根据标定换算示数。此处不训练模型。Roboflow Hosted / 其他语义分割架构目前请使用 JSON 复算，不能直接当作 YOLO 权重导入。</p><p class="content-note">${modelReadiness()}</p></section>
  <div class="config-grid"><section class="config-panel"><h3>导入本地分割模型</h3><p>支持 Ultralytics YOLO-seg 的 .pt / .onnx，单文件不超过128 MB。导入仅登记文件，推理成功后才标记已验证。请选择你们自己的分割权重。</p>
  <form id="model-import-form"><div class="config-fields">${field('模型名称 / 版本','name','','text','required maxlength="100"')}
  <label class="config-field">模型权重<input name="weights" type="file" accept=".pt,.onnx" required></label>
  ${field('表盘类别名（与模型一致）','dial','gauge dial','text','required')}${field('指针类别名','needle','needle','text','required')}${field('主要刻度类别名','ticks','ticks','text','required')}</div><button class="button button-primary" type="submit">导入并选择模型</button><p class="form-status" role="status"></p></form>
  <p>本地推理环境：${w.runtime_available ? '已安装 Ultralytics，CPU 推理' : '未安装，可在项目目录执行以下命令并重启服务'}</p>${!w.runtime_available ? '<pre class="install-command">.\\.venv\\Scripts\\python.exe -m pip install -r requirements-model.txt</pre>' : ''}</section>
  <section class="config-panel"><h3>当前模型与推理参数</h3><form id="inference-form"><label class="config-field">模型版本<select name="active_model"><option value="">不选择模型</option>${w.models.map(m=>`<option value="${esc(m.id)}" ${m.id===w.active_model?'selected':''}>${esc(m.name)}</option>`).join('')}</select></label><div class="config-fields">${field('目标置信度阈值','confidence',params.confidence,'number','min="0.001" max="1" step="0.001" required')}${field('NMS IoU 阈值','iou',params.iou,'number','min="0.001" max="1" step="0.001" required')}${field('输入尺寸（32的整数倍）','image_size',params.image_size,'number','min="160" max="2048" step="32" required')}</div><p>这些参数仅作用于新图片的模型推理，不会改变已有分割 JSON 和历史联调指标。ONNX 模型须使用兼容的导出输入尺寸。</p><button class="button button-primary" type="submit">保存模型与参数</button><p class="form-status" role="status"></p></form>
  <h3>已导入版本</h3>${w.models.length ? w.models.map(m=>`<article class="model-entry"><strong>${esc(m.name)}</strong><p>${esc(m.filename)} · ${(m.bytes/1048576).toFixed(1)} MB · ${m.status==='inference_verified'?'推理已验证':'文件已导入，尚未验证'}</p><p>类别：${Object.values(m.classes).map(esc).join(' / ')}</p><small>SHA-256：${esc(m.sha256)}</small></article>`).join('') : '<p class="content-note">当前仓库没有随附模型权重。这里不会预置或虚构一个“已训练模型”。</p>'}</section></div>`;
}

function renderCalibration() {
  const c = state.workspace.active_calibration;
  return `<section class="config-intro"><h2>按仪表量程标定读数</h2><p>角度采用屏幕坐标：向右为0°，向下为90°。从量程最小值对应的起始角，沿选定方向走到最大值对应的结束角。当前是线性刻度几何换算，不支持非线性刻度或透视畸变自动校正。</p></section>
  <section class="config-panel"><form id="calibration-form"><div class="config-fields">
  ${field('单位','unit',c.unit,'text','required maxlength="20"')}${field('量程最小值','min_value',c.min_value,'number','step="any" required')}${field('量程最大值','max_value',c.max_value,'number','step="any" required')}${field('起始角 / °','start_angle_deg',c.start_angle_deg,'number','step="any" required')}${field('结束角 / °','end_angle_deg',c.end_angle_deg,'number','step="any" required')}
  <label class="config-field">刻度增大方向<select name="clockwise"><option value="true" ${c.clockwise?'selected':''}>顺时针</option><option value="false" ${!c.clockwise?'selected':''}>逆时针</option></select></label>
  ${field('最小刻度','min_tick',c.min_tick,'number','min="0.000001" step="any" required')}${field('零位吸附容差 / °','zero_snap_tolerance_deg',c.zero_snap_tolerance_deg,'number','min="0" max="30" step="any" required')}${field('角域容差 / °','angle_tolerance_deg',c.angle_tolerance_deg,'number','min="0" max="30" step="any" required')}
  ${field('正常范围下限（可留空）','normal_low',c.normal_range?.[0],'number','step="any"')}${field('正常范围上限（可留空）','normal_high',c.normal_range?.[1],'number','step="any"')}</div>
  <p>保存后用于新上传图片（模型识别和JSON复算）；联调样例仍使用原始 0–2.5 bar 标定。历史分析保留当时的配置快照，已有批量指标不会被改写。</p><div class="config-actions"><button class="button button-primary" type="submit">保存标定</button><button class="button button-ghost" type="button" id="reset-calibration">恢复默认压力表标定</button></div><p class="form-status" role="status"></p></form></section>`;
}

function bindWorkspaceEvents() {
  document.addEventListener('submit', async event => {
    const form = event.target;
    if (!['model-import-form','inference-form','calibration-form'].includes(form.id)) return;
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]'), status = form.querySelector('.form-status');
    if (button.disabled) return;
    button.disabled = true; status.textContent = '正在处理…';
    try {
      const data = new FormData(form); let endpoint='/api/workspace', payload;
      if (form.id==='model-import-form') {
        const file = data.get('weights');
        if (!file.size || file.size > 128*1048576) throw new Error('请选择不超过128 MB的分割模型文件');
        endpoint='/api/models/import';
        payload={name:data.get('name'),filename:file.name,data:await fileToBase64(file),classes:Object.fromEntries(['dial','needle','ticks'].map(k=>[k,data.get(k)]))};
      } else if (form.id==='inference-form') {
        payload={active_model:data.get('active_model'),inference:Object.fromEntries(['confidence','iou','image_size'].map(k=>[k,Number(data.get(k))]))};
      } else {
        const calibration = {unit:data.get('unit'),clockwise:data.get('clockwise')==='true'};
        for (const key of ['min_value','max_value','start_angle_deg','end_angle_deg','min_tick','zero_snap_tolerance_deg','angle_tolerance_deg']) calibration[key]=Number(data.get(key));
        const low=data.get('normal_low'), high=data.get('normal_high');
        if ((low==='') !== (high==='')) throw new Error('正常范围上下限须同时填写或同时留空');
        calibration.normal_range=low===''?null:[Number(low),Number(high)]; payload={calibration};
      }
      state.workspace=await api(endpoint,{method:'POST',body:JSON.stringify(payload)});
      document.getElementById('model-status').textContent=state.workspace.active_model?(state.workspace.runtime_available?'已选模型':'依赖未安装'):'未导入';
      render(); showToast(form.id==='model-import-form'?'模型已导入，待真实推理验证':'配置已保存，仅影响后续新分析');
    } catch(error) { status.textContent=error.message; showToast(error.message,true); }
    finally {button.disabled=false;}
  });
  document.addEventListener('click',async event=>{
    if (!event.target.closest('#reset-calibration')) return;
    try {state.workspace=await api('/api/workspace',{method:'POST',body:JSON.stringify({calibration:{}})});render();showToast('已恢复默认标定');}
    catch(error){showToast(error.message,true);}
  });
}
