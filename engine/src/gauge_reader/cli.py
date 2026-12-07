from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2

from .mask_utils import load_binary_mask
from .models import Calibration
from .reading import read_gauge
from .visualize import write_evidence_image


def load_calibration(path: str | Path) -> Calibration:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    normal_range = data.get("normal_range")
    return Calibration(
        gauge_id=data["gauge_id"],
        unit=data["unit"],
        min_value=float(data["min_value"]),
        max_value=float(data["max_value"]),
        start_angle_deg=float(data["start_angle_deg"]),
        end_angle_deg=float(data["end_angle_deg"]),
        clockwise=bool(data.get("clockwise", True)),
        normal_range=tuple(float(v) for v in normal_range) if normal_range else None,
        min_tick=float(data["min_tick"]) if data.get("min_tick") is not None else None,
        major_tick=float(data["major_tick"]) if data.get("major_tick") is not None else None,
        half_tick_tolerance=(
            float(data["half_tick_tolerance"])
            if data.get("half_tick_tolerance") is not None
            else None
        ),
        angle_tolerance_deg=float(data.get("angle_tolerance_deg", 3.0)),
        zero_snap_tolerance_deg=float(data.get("zero_snap_tolerance_deg", 3.0)),
        class_aliases=data.get("class_aliases", {}),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Read a gauge from three semantic masks.")
    parser.add_argument("--image", required=True)
    parser.add_argument("--dial-mask", required=True)
    parser.add_argument("--needle-mask", required=True)
    parser.add_argument("--ticks-mask", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    image = cv2.imread(args.image, cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(args.image)
    shape = image.shape[:2]
    calibration = load_calibration(args.config)
    dial = load_binary_mask(args.dial_mask, shape)
    needle = load_binary_mask(args.needle_mask, shape)
    ticks = load_binary_mask(args.ticks_mask, shape)

    result = read_gauge(shape, dial, needle, ticks, calibration)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "result.json").write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_evidence_image(
        image,
        result,
        output_dir / "evidence.png",
        dial_mask=dial,
        needle_mask=needle,
        ticks_mask=ticks,
    )
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

