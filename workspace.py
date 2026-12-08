"""Persistent model registry and validated calibration for the local workbench."""
import base64
import hashlib
import importlib.util
import json
import math
import os
import threading
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from dataclasses import asdict, replace
from pathlib import Path

import cv2
import numpy as np
from pycocotools import mask as coco_mask

ROOT = Path(os.environ.get('GAUGE_DATA_DIR') or (Path(__file__).resolve().parent / 'runtime')).resolve()
LOCK = threading.Lock()
INFER_LOCK = threading.Lock()
DEFAULT_INFERENCE = {'confidence': 0.25, 'iou': 0.7, 'image_size': 640}
CLIENT_TZ = ZoneInfo('Asia/Shanghai')


def read_settings():
    path = ROOT / 'workspace.json'
    changed = not path.exists()
    data = json.loads(path.read_text('utf-8')) if path.exists() else {
        'models': [], 'active_model': '', 'inference': DEFAULT_INFERENCE.copy(),
        'calibration': {},
    }
    if not data.get('reading_workspaces'):
        data['reading_workspaces'] = [{
            'id': 'default', 'name': '默认读表工作空间',
            'description': '未单独分组的仪表读取记录',
            'created_at': datetime.now(CLIENT_TZ).isoformat(timespec='seconds'),
        }]
        changed = True
    if 'active_reading_workspace' not in data:
        data['active_reading_workspace'] = data['reading_workspaces'][0]['id']
        changed = True
    if changed:
        save_settings(data)
    return data


def save_settings(data):
    ROOT.mkdir(parents=True, exist_ok=True)
    temporary = ROOT / f'workspace.{uuid.uuid4().hex}.tmp'
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), 'utf-8')
    temporary.replace(ROOT / 'workspace.json')


def runtime_status():
    data = read_settings()
    data['runtime_available'] = importlib.util.find_spec('ultralytics') is not None
    data['adapter'] = 'Ultralytics YOLO segmentation (.pt / .onnx)'
    return data


def validate_inference(value):
    result = {}
    for key in ('confidence', 'iou'):
        number = float(value.get(key, DEFAULT_INFERENCE[key]))
        if not math.isfinite(number) or not 0 < number <= 1:
            raise ValueError(f'{key} 必须在 (0, 1] 内')
        result[key] = number
    size = float(value.get('image_size', 640))
    if not math.isfinite(size) or not size.is_integer() or not 160 <= size <= 2048 or size % 32:
        raise ValueError('输入尺寸须为 160–2048 内的 32 整数倍')
    result['image_size'] = int(size)
    return result


def calibrated(base, overrides):
    allowed = {'unit', 'min_value', 'max_value', 'start_angle_deg', 'end_angle_deg',
               'clockwise', 'min_tick', 'normal_range', 'zero_snap_tolerance_deg',
               'angle_tolerance_deg'}
    if set(overrides) - allowed:
        raise ValueError('包含不支持的标定字段')
    values = asdict(base)
    values.update(overrides)
    for key in ('min_value', 'max_value', 'start_angle_deg', 'end_angle_deg',
                'min_tick', 'zero_snap_tolerance_deg', 'angle_tolerance_deg'):
        values[key] = float(values[key])
        if not math.isfinite(values[key]):
            raise ValueError(f'{key} 必须为有限数值')
    if values['max_value'] <= values['min_value'] or values['min_tick'] <= 0:
        raise ValueError('最大量程须大于最小量程，最小刻度须为正数')
    sweep = (values['end_angle_deg'] - values['start_angle_deg']) % 360
    if sweep < 0.01:
        raise ValueError('起止角不能重合（不支持整圆量程）')
    for key in ('zero_snap_tolerance_deg', 'angle_tolerance_deg'):
        if not 0 <= values[key] <= 30:
            raise ValueError('角度容差须在 0–30° 内')
    if not isinstance(values['clockwise'], bool):
        raise ValueError('clockwise 必须为布尔值')
    values['unit'] = str(values['unit']).strip()
    if not values['unit'] or len(values['unit']) > 20:
        raise ValueError('请填写有效单位（不超过20字符）')
    normal = values['normal_range']
    if normal is not None:
        if not isinstance(normal, (list, tuple)) or len(normal) != 2:
            raise ValueError('正常范围须填写上下限')
        low, high = map(float, normal)
        if not all(math.isfinite(x) for x in (low, high)) or not values['min_value'] <= low <= high <= values['max_value']:
            raise ValueError('正常范围须位于仪表量程内，且下限不大于上限')
        values['normal_range'] = (low, high)
    values['half_tick_tolerance'] = values['min_tick'] / 2
    return replace(base, **values)


def update_settings(payload, base):
    with LOCK:
        data = read_settings()
        if 'inference' in payload:
            data['inference'] = validate_inference(payload['inference'])
        if 'calibration' in payload:
            cal = calibrated(base, payload['calibration'])
            data['calibration'] = {key: asdict(cal)[key] for key in payload['calibration']}
        if 'active_model' in payload:
            model_id = payload['active_model']
            if model_id and not any(m['id'] == model_id for m in data['models']):
                raise ValueError('所选模型不存在')
            data['active_model'] = model_id
        save_settings(data)
    return runtime_status()


def create_reading_workspace(payload):
    name = str(payload.get('name', '')).strip()
    description = str(payload.get('description', '')).strip()
    if not 1 <= len(name) <= 60:
        raise ValueError('工作空间名称须为 1–60 个字符')
    if len(description) > 200:
        raise ValueError('工作空间说明不能超过 200 个字符')
    entry = {'id': uuid.uuid4().hex[:12], 'name': name, 'description': description,
             'created_at': datetime.now(CLIENT_TZ).isoformat(timespec='seconds')}
    with LOCK:
        data = read_settings()
        data['reading_workspaces'].append(entry)
        data['active_reading_workspace'] = entry['id']
        save_settings(data)
    return runtime_status()


def select_reading_workspace(workspace_id):
    with LOCK:
        data = read_settings()
        if not any(item['id'] == workspace_id for item in data['reading_workspaces']):
            raise ValueError('读表工作空间不存在')
        data['active_reading_workspace'] = workspace_id
        save_settings(data)
    return runtime_status()


def import_model(payload):
    filename = Path(str(payload.get('filename', '')).replace('\\', '/')).name
    extension = Path(filename).suffix.lower()
    if extension not in ('.pt', '.onnx'):
        raise ValueError('当前适配器仅支持 Ultralytics 分割 .pt / .onnx，其他框架请使用 JSON 复算')
    mappings = payload.get('classes', {})
    if set(mappings) != {'dial', 'needle', 'ticks'}:
        raise ValueError('请配置表盘、指针、主要刻度的模型类别名')
    mappings = {key: str(value).strip() for key, value in mappings.items()}
    if any(not name or len(name) > 80 for name in mappings.values()) or len(set(mappings.values())) != 3:
        raise ValueError('三个类别名须非空且互不重复')
    raw = base64.b64decode(payload.get('data', '').split(',')[-1], validate=True)
    if not raw or len(raw) > 128 * 1024 * 1024:
        raise ValueError('模型文件须为 1 字节至 128 MB')
    model_id = uuid.uuid4().hex
    target = ROOT / 'models' / (model_id + extension)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    entry = {'id': model_id, 'filename': filename, 'name': str(payload.get('name') or filename)[:100],
             'classes': mappings, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw),
             'status': 'imported_unverified'}
    with LOCK:
        data = read_settings()
        data['models'].append(entry)
        data['active_model'] = model_id
        save_settings(data)
    return runtime_status()


def predict(image, model_id, inference, output_path):
    data = read_settings()
    entry = next((m for m in data['models'] if m['id'] == model_id), None)
    if entry is None:
        raise ValueError('请先导入并选择分割模型')
    if importlib.util.find_spec('ultralytics') is None:
        raise ValueError('本地推理依赖未安装，请按模型管理页说明安装 requirements-model.txt 并重启服务')
    from ultralytics import YOLO
    model_path = ROOT / 'models' / (entry['id'] + Path(entry['filename']).suffix.lower())
    options = validate_inference(inference)
    with INFER_LOCK:
        model = YOLO(str(model_path), task='segment')
        result = model.predict(source=image, conf=options['confidence'], iou=options['iou'],
                               imgsz=options['image_size'], retina_masks=True, device='cpu', verbose=False)[0]
    if result.masks is None or result.boxes is None:
        raise ValueError('模型未输出分割掩膜，请确认使用分割权重并检查阈值')
    names = {int(key): str(value) for key, value in result.names.items()}
    missing = set(entry['classes'].values()) - set(names.values())
    if missing:
        raise ValueError(f'模型缺少配置的类别：{sorted(missing)}；实际类别：{list(names.values())}')
    masks = result.masks.data.cpu().numpy()
    ids = result.boxes.cls.cpu().numpy().astype(int)
    scores = result.boxes.conf.cpu().numpy()
    predictions = []
    # The geometry reader handles one gauge only; refuse ambiguous multi-gauge scenes.
    dial_indices = [i for i, cls in enumerate(ids) if names[cls] == entry['classes']['dial']]
    if len(dial_indices) != 1:
        raise ValueError('须检测到唯一表盘，请裁剪为单个仪表后重试')
    for role, name in entry['classes'].items():
        indices = [i for i, cls in enumerate(ids) if names[cls] == name]
        if not indices:
            raise ValueError(f'未检出 {role}，无法进行可靠几何读数')
        binary = np.any(masks[indices] > 0.5, axis=0).astype(np.uint8)
        binary = cv2.resize(binary, (image.shape[1], image.shape[0]), interpolation=cv2.INTER_NEAREST)
        rle = coco_mask.encode(np.asfortranarray(binary))
        rle['counts'] = rle['counts'].decode('ascii')
        predictions.append({'class': {'dial': 'gauge dial', 'needle': 'needle', 'ticks': 'ticks'}[role],
                            'confidence': float(max(scores[indices])), 'rle_mask': rle})
    Path(output_path).write_text(json.dumps({'predictions': predictions}), 'utf-8')
    with LOCK:
        current = read_settings()
        for model in current['models']:
            if model['id'] == model_id:
                model['status'] = 'inference_verified'
                model['detected_classes'] = list(names.values())
        save_settings(current)
    return {'model_id': entry['id'], 'model_name': entry['name'], 'sha256': entry['sha256'],
            'adapter': 'ultralytics-segment', 'parameters': options}
