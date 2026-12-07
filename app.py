from __future__ import annotations

import argparse
import base64
import binascii
import csv
import io
import json
import mimetypes
import os
import re
import shutil
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import cv2
import numpy as np


APP_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = APP_ROOT / "static"
RUNTIME_ROOT = APP_ROOT / "runtime"
ARTIFACT_ROOT = RUNTIME_ROOT / "artifacts"
HISTORY_PATH = RUNTIME_ROOT / "history.json"
DEFAULT_PROJECT_ROOT = (
    APP_ROOT.parents[3]
    / "2026-12-06"
    / "new-chat"
    / "outputs"
    / "gauge-reader-v0.1"
)


def resolve_project_root(value: str | None) -> Path:
    candidates = []
    if value:
        candidates.append(Path(value))
    if os.environ.get("GAUGE_READER_ROOT"):
        candidates.append(Path(os.environ["GAUGE_READER_ROOT"]))
    candidates.append(APP_ROOT / "engine")
    candidates.append(DEFAULT_PROJECT_ROOT)

    for candidate in candidates:
        resolved = candidate.expanduser().resolve()
        if (resolved / "src" / "gauge_reader").is_dir():
            return resolved
    tried = "\n".join(f"- {path}" for path in candidates)
    raise FileNotFoundError(
        "找不到 gauge-reader-v0.1 项目。请使用 --project-root 指定路径。\n"
        f"已尝试：\n{tried}"
    )


def project_root_from_argv() -> str | None:
    try:
        index = sys.argv.index("--project-root")
    except ValueError:
        return None
    return sys.argv[index + 1] if index + 1 < len(sys.argv) else None


PROJECT_ROOT = resolve_project_root(project_root_from_argv())
DATA_ROOT = PROJECT_ROOT / "samples" / "dataset_v2_20"
PUBLIC_ROOT = PROJECT_ROOT / "samples" / "commons_gauge_scenes" / "selected"
ROBOFLOW_ROOT = PROJECT_ROOT / "samples" / "roboflow_92a6ca36"
CONFIG_ROOT = PROJECT_ROOT / "config"

sys.path.insert(0, str(PROJECT_ROOT / "src"))

from gauge_reader.cli import load_calibration  # noqa: E402
from gauge_reader.reading import read_gauge  # noqa: E402
from gauge_reader.roboflow import (  # noqa: E402
    decode_roboflow_masks,
    resolve_class_masks,
    write_mask_pngs,
)
from gauge_reader.visualize import write_evidence_image  # noqa: E402


STATUS_LABELS = {
    "not_configured": "范围未配置",
    "below_range": "低于有效起始角",
    "above_range": "高于有效结束角",
    "unreadable": "无法读数",
    "normal": "正常",
    "abnormal": "超出配置范围",
}

ANGLE_STATUS_LABELS = {
    "within_range": "有效角域",
    "snapped_to_min": "近零吸附",
    "below_range": "低于起始角",
    "above_range": "高于结束角",
}

PUBLIC_STATUS_LABELS = {
    "segmentation_complete": "三类齐全",
    "dial_needle": "表盘 + 指针",
    "dial_only": "仅表盘",
    "no_dial": "未检出表盘",
    "geometry_error:ValueError": "几何失败",
}


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def media_url(route: str, relative: str | Path) -> str:
    return f"/media/{route}/{quote(Path(relative).as_posix(), safe='')}"


def safe_join(root: Path, user_path: str) -> Path:
    target = (root / unquote(user_path).replace("\\", "/")).resolve()
    root_resolved = root.resolve()
    if target != root_resolved and root_resolved not in target.parents:
        raise PermissionError("Path escapes allowed media root")
    return target


def get_config_path(config_id: str = "pressure_gauge_0_2_5") -> Path:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", config_id):
        raise ValueError("无效的仪表配置 ID")
    path = CONFIG_ROOT / f"{config_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"配置不存在：{config_id}")
    return path


def calibration_summary(config_id: str = "pressure_gauge_0_2_5") -> dict:
    path = get_config_path(config_id)
    data = read_json(path, {})
    return {
        "id": config_id,
        "path": str(path),
        "gauge_id": data.get("gauge_id"),
        "unit": data.get("unit"),
        "min_value": data.get("min_value"),
        "max_value": data.get("max_value"),
        "start_angle_deg": data.get("start_angle_deg"),
        "end_angle_deg": data.get("end_angle_deg"),
        "clockwise": data.get("clockwise"),
        "normal_range": data.get("normal_range"),
        "min_tick": data.get("min_tick"),
        "major_tick": data.get("major_tick"),
        "half_tick_tolerance": data.get("half_tick_tolerance"),
        "zero_snap_tolerance_deg": data.get("zero_snap_tolerance_deg"),
        "calibration_note": data.get("calibration_note"),
    }


def sample_records() -> list[dict]:
    readings = read_csv(DATA_ROOT / "readings.csv")
    results = read_csv(DATA_ROOT / "results" / "per_image.csv")
    results_by_name = {row["filename"]: row for row in results}
    records = []
    for row in readings:
        filename = row["filename"]
        stem = Path(filename).stem
        result = read_json(DATA_ROOT / "results" / "results" / f"{stem}.json", {})
        metrics = results_by_name.get(filename, {})
        source_id = row["source_id"]
        records.append(
            {
                "id": stem,
                "filename": filename,
                "split": row["split"],
                "truth_bar": float(row["reading_bar"]) if row["reading_bar"] else None,
                "notes": row["notes"],
                "source_id": source_id,
                "result": result,
                "display_value": result.get("display_value"),
                "range_status": result.get("range_status"),
                "angle_status": result.get("geometry", {}).get("angle_status"),
                "confidence": result.get("confidence"),
                "angle": result.get("needle_angle_deg"),
                "absolute_error": (
                    float(metrics["absolute_error_bar"])
                    if metrics.get("absolute_error_bar")
                    else None
                ),
                "within_half_tick": (
                    metrics.get("within_half_tick") == "True"
                    if metrics.get("within_half_tick")
                    else None
                ),
                "image_url": media_url("dataset-image", filename),
                "prediction_url": f"/api/samples/{quote(stem, safe='')}/prediction",
                "evidence_url": media_url("dataset-evidence", f"{stem}.png"),
            }
        )
    return records


def public_records() -> list[dict]:
    manifest = {
        row["filename"]: row
        for row in read_csv(PUBLIC_ROOT / "manifest.csv")
    }
    records = []
    for row in read_csv(PUBLIC_ROOT / "diagnostics" / "public_scene_diagnostics.csv"):
        filename = row["filename"]
        source = manifest.get(filename, {})
        overlay = row.get("overlay", "").replace("\\", "/")
        records.append(
            {
                **row,
                "id": filename.rsplit(".", 1)[0],
                "title": source.get("commons_title", filename),
                "artist": source.get("artist", ""),
                "license": source.get("license", ""),
                "license_url": source.get("license_url", ""),
                "source_page": source.get("source_page", ""),
                "status_label": PUBLIC_STATUS_LABELS.get(
                    row.get("status", ""), row.get("status", "未知")
                ),
                "image_url": media_url("public-image", filename),
                "overlay_url": media_url("public-overlay", overlay),
            }
        )
    return records


def batch_record() -> dict:
    rows = read_csv(DATA_ROOT / "results" / "per_image.csv")
    for row in rows:
        stem = Path(row["filename"]).stem
        row["image_url"] = media_url("dataset-image", row["filename"])
        row["evidence_url"] = media_url("dataset-evidence", f"{stem}.png")
    return {
        "dataset_label": "20 张同表流程联调集",
        "scope_note": "含训练、验证、测试切分；不是独立泛化验收。",
        "summary": read_json(DATA_ROOT / "results" / "summary.json", {}),
        "rows": rows,
        "dashboard_url": media_url("batch", "evaluation-dashboard.png"),
        "contact_sheet_url": media_url("batch", "evidence-contact-sheet.png"),
        "csv_url": "/api/batch/export.csv",
    }


def public_summary() -> dict:
    summary = read_json(PUBLIC_ROOT / "diagnostics" / "public_scene_summary.json", {})
    summary["scope_note"] = (
        "47 张公开图片仅用于三类分割输出覆盖的定性检查；"
        "不是 IoU/Dice，也不是读数 MAE。"
    )
    summary["contact_sheet_url"] = media_url(
        "public-contact", "overlay-contact-sheet.jpg"
    )
    return summary


def overview_payload() -> dict:
    sample = read_json(ROBOFLOW_ROOT / "result" / "result.json", {})
    return {
        "pipeline": {
            "name": "gauge-reader",
            "version": "0.1.0",
            "segmentation_source": "Roboflow RLE JSON",
            "online_inference": False,
            "online_inference_label": "在线推理适配器未接入",
        },
        "calibration": calibration_summary(),
        "batch": {
            "summary": read_json(DATA_ROOT / "results" / "summary.json", {}),
            "sample_count": len(sample_records()),
            "scope_note": "同表流程联调集，不是独立泛化验收。",
            "dashboard_url": media_url("batch", "evaluation-dashboard.png"),
        },
        "public": public_summary(),
        "real_sample": {
            "id": "roboflow_92a6ca36",
            "filename": "image.jpg",
            "result": sample,
            "image_url": media_url("roboflow", "image.jpg"),
            "evidence_url": media_url("roboflow", "result/evidence.png"),
            "inference_id": "92a6ca36-c4ea-4eae-9136-9499f2dc2043",
        },
    }


def detection_metadata(prediction_path: Path) -> list[dict]:
    data = read_json(prediction_path, {})
    record = data[0] if isinstance(data, list) else data
    block = record.get("predictions", {})
    predictions = block.get("predictions", []) if isinstance(block, dict) else block
    metadata = []
    for prediction in predictions:
        metadata.append(
            {
                "class": prediction.get("class"),
                "confidence": round(float(prediction.get("confidence", 0.0)), 4),
                "box": {
                    "x": prediction.get("x"),
                    "y": prediction.get("y"),
                    "width": prediction.get("width"),
                    "height": prediction.get("height"),
                },
            }
        )
    return metadata


def save_history(items: list[dict]) -> None:
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_history() -> list[dict]:
    return read_json(HISTORY_PATH, []) or []


def upsert_history(item: dict) -> None:
    items = [existing for existing in load_history() if existing["id"] != item["id"]]
    items.insert(0, item)
    save_history(items[:100])


def get_history_item(analysis_id: str) -> dict | None:
    return next((item for item in load_history() if item["id"] == analysis_id), None)


def run_analysis(
    *,
    image: np.ndarray,
    prediction_path: Path,
    config_id: str,
    source: str,
    filename: str,
    sample_id: str | None = None,
) -> dict:
    analysis_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    artifact_dir = ARTIFACT_ROOT / analysis_id
    artifact_dir.mkdir(parents=True, exist_ok=True)

    raw_masks = decode_roboflow_masks(prediction_path)
    calibration = load_calibration(get_config_path(config_id))
    masks = resolve_class_masks(raw_masks, calibration.class_aliases)
    mask_paths = write_mask_pngs(raw_masks, artifact_dir / "masks")

    result = read_gauge(
        image.shape[:2],
        masks["dial"],
        masks["needle"],
        masks["ticks"],
        calibration,
    )
    result_dict = result.to_dict()
    result_path = artifact_dir / "result.json"
    result_path.write_text(
        json.dumps(result_dict, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_evidence_image(
        image,
        result,
        artifact_dir / "evidence.png",
        dial_mask=masks["dial"],
        needle_mask=masks["needle"],
        ticks_mask=masks["ticks"],
    )
    cv2.imwrite(str(artifact_dir / "input.png"), image)
    shutil.copy2(prediction_path, artifact_dir / "prediction.json")

    detections = detection_metadata(prediction_path)
    item = {
        "id": analysis_id,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": source,
        "sample_id": sample_id,
        "filename": filename,
        "config_id": config_id,
        "result": result_dict,
        "status_label": STATUS_LABELS.get(
            result_dict.get("range_status"), result_dict.get("range_status")
        ),
        "angle_status_label": ANGLE_STATUS_LABELS.get(
            result_dict.get("geometry", {}).get("angle_status"),
            result_dict.get("geometry", {}).get("angle_status"),
        ),
        "detections": detections,
        "image_width": int(image.shape[1]),
        "image_height": int(image.shape[0]),
        "input_url": f"/media/runtime/{analysis_id}/input.png",
        "evidence_url": f"/media/runtime/{analysis_id}/evidence.png",
        "masks": {
            role: f"/media/runtime/{analysis_id}/masks/{path.name}"
            for role, path in mask_paths.items()
        },
        "result_url": f"/api/results/{analysis_id}",
        "export_url": f"/api/export/{analysis_id}.json",
        "warnings": analysis_warnings(result_dict, source),
    }
    upsert_history(item)
    return item


def analysis_warnings(result: dict, source: str) -> list[str]:
    warnings = []
    if result.get("normal_range") is None:
        warnings.append("正常范围未配置：当前只输出读数与角度状态，不判定超限。")
    if result.get("range_status") == "below_range":
        warnings.append("指针越过有效起始角，系统拒绝输出数值。")
    if result.get("geometry", {}).get("angle_status") == "snapped_to_min":
        warnings.append("指针位于近零容差内，已吸附至最小刻度。")
    if source == "dataset_v2_20":
        warnings.append("该图片来自同表流程联调集，不是独立泛化测试。")
    return warnings


class GaugeRequestHandler(BaseHTTPRequestHandler):
    server_version = "GaugeWorkbench/0.1"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def send_json(self, payload, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, message: str, status: HTTPStatus) -> None:
        self.send_json({"error": message}, status)

    def send_file(self, path: Path, cache_seconds: int = 3600) -> None:
        if not path.is_file():
            self.send_error_json("文件不存在", HTTPStatus.NOT_FOUND)
            return
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", f"public, max-age={cache_seconds}")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/":
                self.send_file(STATIC_ROOT / "index.html", cache_seconds=0)
                return
            if path.startswith("/static/"):
                self.send_file(safe_join(STATIC_ROOT, path.removeprefix("/static/")))
                return
            if path == "/api/overview":
                self.send_json(overview_payload())
                return
            if path == "/api/health":
                self.send_json(
                    {
                        "ok": True,
                        "project_root": str(PROJECT_ROOT),
                        "python": sys.version,
                    }
                )
                return
            if path == "/api/samples":
                self.send_json({"samples": sample_records()})
                return
            if path == "/api/batch":
                self.send_json(batch_record())
                return
            if path == "/api/batch/export.csv":
                self.send_file(
                    DATA_ROOT / "results" / "per_image.csv", cache_seconds=0
                )
                return
            if path == "/api/public-scenes":
                self.send_json(
                    {"summary": public_summary(), "scenes": public_records()}
                )
                return
            if path == "/api/history":
                self.send_json({"history": load_history()})
                return

            match = re.fullmatch(r"/api/samples/([^/]+)/prediction", path)
            if match:
                sample_id = unquote(match.group(1))
                sample = next(
                    (row for row in sample_records() if row["id"] == sample_id), None
                )
                if not sample:
                    raise FileNotFoundError("样例不存在")
                self.send_file(DATA_ROOT / "predictions" / f"{sample['source_id']}.json")
                return

            match = re.fullmatch(r"/api/results/([^/]+)", path)
            if match:
                item = get_history_item(unquote(match.group(1)))
                if not item:
                    raise FileNotFoundError("分析结果不存在")
                self.send_json(item["result"])
                return

            match = re.fullmatch(r"/api/export/([^/]+)\.json", path)
            if match:
                analysis_id = unquote(match.group(1))
                item = get_history_item(analysis_id)
                if not item:
                    raise FileNotFoundError("分析结果不存在")
                body = json.dumps(item, ensure_ascii=False, indent=2).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="gauge-result-{analysis_id}.json"',
                )
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path.startswith("/media/"):
                self.handle_media(path.removeprefix("/media/"))
                return

            self.send_error_json("接口不存在", HTTPStatus.NOT_FOUND)
        except FileNotFoundError as exc:
            self.send_error_json(str(exc), HTTPStatus.NOT_FOUND)
        except PermissionError as exc:
            self.send_error_json(str(exc), HTTPStatus.FORBIDDEN)
        except Exception as exc:  # Keep the local prototype diagnosable.
            self.send_error_json(f"{type(exc).__name__}: {exc}", HTTPStatus.BAD_REQUEST)

    def handle_media(self, media_path: str) -> None:
        parts = media_path.split("/", 1)
        if len(parts) != 2:
            raise FileNotFoundError("无效媒体路径")
        kind, relative = parts
        roots = {
            "dataset-image": DATA_ROOT,
            "dataset-evidence": DATA_ROOT / "results" / "evidence",
            "public-image": PUBLIC_ROOT / "images",
            "public-overlay": PUBLIC_ROOT / "diagnostics",
            "public-contact": PUBLIC_ROOT / "diagnostics",
            "batch": DATA_ROOT / "results",
            "roboflow": ROBOFLOW_ROOT,
            "runtime": RUNTIME_ROOT / "artifacts",
        }
        root = roots.get(kind)
        if not root:
            raise FileNotFoundError("未知媒体类型")
        self.send_file(safe_join(root, relative))

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/analyze":
            self.handle_analyze()
            return
        self.send_error_json("接口不存在", HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/history":
            save_history([])
            self.send_json({"ok": True})
            return
        self.send_error_json("接口不存在", HTTPStatus.NOT_FOUND)

    def handle_analyze(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 30 * 1024 * 1024:
                raise ValueError("请求为空或超过 30 MB")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            config_id = payload.get("config_id") or "pressure_gauge_0_2_5"
            sample_id = payload.get("sample_id")

            if sample_id:
                sample = next(
                    (
                        row
                        for row in sample_records()
                        if row["id"] == str(sample_id)
                    ),
                    None,
                )
                if not sample:
                    raise FileNotFoundError("所选样例不存在")
                image_path = DATA_ROOT / sample["filename"]
                prediction_path = (
                    DATA_ROOT / "predictions" / f"{sample['source_id']}.json"
                )
                image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
                if image is None:
                    raise FileNotFoundError("样例原图无法读取")
                item = run_analysis(
                    image=image,
                    prediction_path=prediction_path,
                    config_id=config_id,
                    source="dataset_v2_20",
                    filename=sample["filename"],
                    sample_id=sample["id"],
                )
            else:
                image_name = str(payload.get("image_name") or "upload.jpg")
                image_b64 = str(payload.get("image_base64") or "")
                prediction_text = str(payload.get("prediction_text") or "")
                if not image_b64 or not prediction_text:
                    raise ValueError("请同时上传原图和 Roboflow JSON")
                image_b64 = image_b64.split(",", 1)[-1]
                try:
                    image_bytes = base64.b64decode(image_b64, validate=True)
                except binascii.Error as exc:
                    raise ValueError("原图 Base64 无效") from exc
                image = cv2.imdecode(
                    np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                if image is None:
                    raise ValueError("原图无法解码，请上传 JPG/PNG")
                body = json.loads(prediction_text)
                if not body:
                    raise ValueError("预测 JSON 为空")

                temp_id = f"upload-{uuid.uuid4().hex}"
                temp_dir = ARTIFACT_ROOT / temp_id
                temp_dir.mkdir(parents=True, exist_ok=True)
                prediction_path = temp_dir / "prediction.json"
                prediction_path.write_text(
                    json.dumps(body, ensure_ascii=False), encoding="utf-8"
                )
                item = run_analysis(
                    image=image,
                    prediction_path=prediction_path,
                    config_id=config_id,
                    source="upload",
                    filename=Path(image_name).name,
                )
                item["input_url"] = f"/media/runtime/{temp_id}/input.png"
                # The temporary upload id is not a valid analysis id. Copy the
                # assets into the final artifact folder and correct URLs.
                final_dir = ARTIFACT_ROOT / item["id"]
                cv2.imwrite(str(final_dir / "input.png"), image)
                item["input_url"] = f"/media/runtime/{item['id']}/input.png"
                upsert_history(item)
                try:
                    (temp_dir / "prediction.json").unlink()
                    temp_dir.rmdir()
                except OSError:
                    pass

            self.send_json({"analysis": item})
        except FileNotFoundError as exc:
            self.send_error_json(str(exc), HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self.send_error_json(f"{type(exc).__name__}: {exc}", HTTPStatus.BAD_REQUEST)


def create_server(host: str, port: int) -> ThreadingHTTPServer:
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    if not HISTORY_PATH.exists():
        save_history([])
    return ThreadingHTTPServer((host, port), GaugeRequestHandler)


def main() -> None:
    global PROJECT_ROOT, DATA_ROOT, PUBLIC_ROOT, ROBOFLOW_ROOT, CONFIG_ROOT
    parser = argparse.ArgumentParser(description="仪表读数本地工作台")
    parser.add_argument("--project-root", help="gauge-reader-v0.1 项目路径")
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "127.0.0.1"),
        help="监听地址；局域网或云端使用 0.0.0.0",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8765")),
    )
    args = parser.parse_args()

    if args.project_root:
        PROJECT_ROOT = resolve_project_root(args.project_root)
        DATA_ROOT = PROJECT_ROOT / "samples" / "dataset_v2_20"
        PUBLIC_ROOT = PROJECT_ROOT / "samples" / "commons_gauge_scenes" / "selected"
        ROBOFLOW_ROOT = PROJECT_ROOT / "samples" / "roboflow_92a6ca36"
        CONFIG_ROOT = PROJECT_ROOT / "config"
        sys.path.insert(0, str(PROJECT_ROOT / "src"))

    server = create_server(args.host, args.port)
    print(f"Gauge Reader web server: http://{args.host}:{args.port}")
    print(f"Project root: {PROJECT_ROOT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
