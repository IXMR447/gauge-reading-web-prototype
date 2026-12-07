from __future__ import annotations

import argparse
import csv
import json
from math import sqrt
from pathlib import Path

import cv2

from .cli import load_calibration
from .reading import read_gauge
from .roboflow import decode_roboflow_masks, resolve_class_masks
from .visualize import write_evidence_image


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch evaluate gauge readings.")
    parser.add_argument("--images", required=True, help="Directory containing original images")
    parser.add_argument("--predictions", required=True, help="Directory containing one JSON per image")
    parser.add_argument("--readings", required=True, help="CSV with filename,reading_bar")
    parser.add_argument("--config", required=True, help="Gauge calibration JSON")
    parser.add_argument("--output", required=True, help="Output directory")
    args = parser.parse_args()

    images_dir = Path(args.images)
    predictions_dir = Path(args.predictions)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    results_dir = output_dir / "results"
    evidence_dir = output_dir / "evidence"
    results_dir.mkdir(parents=True, exist_ok=True)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    calibration = load_calibration(args.config)

    rows = list(csv.DictReader(Path(args.readings).open(encoding="utf-8-sig", newline="")))
    if not rows:
        raise ValueError("readings CSV is empty")
    if "filename" not in rows[0] or "reading_bar" not in rows[0]:
        raise ValueError("readings CSV must contain filename,reading_bar")

    per_image = []
    abs_errors = []
    squared_errors = []
    confidences = []
    for row in rows:
        filename = row["filename"].strip()
        truth_text = (row.get("reading_bar") or "").strip()
        truth = float(truth_text) if truth_text else None
        image_path = images_dir / filename
        prediction_path = predictions_dir / f"{Path(filename).stem}.json"
        source_id = (row.get("source_id") or "").strip()
        if not prediction_path.exists() and source_id:
            prediction_path = predictions_dir / f"{source_id}.json"
        image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(image_path)
        raw_masks = decode_roboflow_masks(prediction_path)
        masks = resolve_class_masks(raw_masks, calibration.class_aliases)
        result = read_gauge(
            image.shape[:2],
            masks["dial"],
            masks["needle"],
            masks["ticks"],
            calibration,
        )
        stem = Path(filename).stem
        (results_dir / f"{stem}.json").write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        write_evidence_image(
            image,
            result,
            evidence_dir / f"{stem}.png",
            dial_mask=masks["dial"],
            needle_mask=masks["needle"],
            ticks_mask=masks["ticks"],
        )

        error = (
            None
            if truth is None or result.value is None
            else result.value - truth
        )
        abs_error = None if error is None else abs(error)
        if error is not None and abs_error is not None:
            abs_errors.append(abs_error)
            squared_errors.append(error * error)
        confidences.append(result.confidence)
        within_half_tick = None
        if abs_error is not None and calibration.half_tick_tolerance is not None:
            within_half_tick = abs_error <= calibration.half_tick_tolerance
        per_image.append(
            {
                "filename": filename,
                "split": (row.get("split") or "").strip(),
                "notes": (row.get("notes") or "").strip(),
                "truth_bar": truth,
                "pred_value_bar": round(result.value, 4) if result.value is not None else None,
                "display_value_bar": result.display_value,
                "range_status": result.range_status,
                "angle_status": result.geometry["angle_status"],
                "absolute_error_bar": round(abs_error, 4) if abs_error is not None else None,
                "within_half_tick": within_half_tick,
                "confidence": round(result.confidence, 4),
            }
        )

    labeled_count = len(abs_errors)
    summary = {
        "samples": len(per_image),
        "labeled_samples": labeled_count,
        "mae_bar": round(sum(abs_errors) / labeled_count, 4) if labeled_count else None,
        "rmse_bar": round(sqrt(sum(squared_errors) / labeled_count), 4) if labeled_count else None,
        "max_absolute_error_bar": round(max(abs_errors), 4) if labeled_count else None,
        "within_half_tick_rate": (
            round(
                sum(1 for item in per_image if item["within_half_tick"] is True)
                / labeled_count,
                4,
            )
            if labeled_count
            else None
        ),
        "mean_confidence": round(sum(confidences) / len(confidences), 4),
        "half_tick_tolerance_bar": calibration.half_tick_tolerance,
    }

    with (output_dir / "per_image.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(per_image[0].keys()))
        writer.writeheader()
        writer.writerows(per_image)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

