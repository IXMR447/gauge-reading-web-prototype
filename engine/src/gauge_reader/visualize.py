from __future__ import annotations

from math import cos, radians, sin
from pathlib import Path

import cv2
import numpy as np

from .models import ReadingResult


def write_evidence_image(
    image: np.ndarray,
    result: ReadingResult,
    output_path: str | Path,
    dial_mask: np.ndarray | None = None,
    needle_mask: np.ndarray | None = None,
    ticks_mask: np.ndarray | None = None,
) -> None:
    canvas = image.copy()
    if canvas.ndim == 2:
        canvas = cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGR)

    for mask, color, alpha in (
        (dial_mask, (170, 94, 46), 0.14),
        (ticks_mask, (134, 124, 12), 0.42),
        (needle_mask, (58, 111, 217), 0.48),
    ):
        if mask is None:
            continue
        color_layer = np.zeros_like(canvas)
        color_layer[mask.astype(bool)] = color
        selected = mask.astype(bool)
        canvas[selected] = (
            canvas[selected].astype(np.float32) * (1.0 - alpha)
            + color_layer[selected].astype(np.float32) * alpha
        ).astype(np.uint8)

    cx, cy = result.geometry["center_xy"]
    radius = float(result.geometry["dial_radius_px"])
    tip_x, tip_y = result.geometry["needle_tip_xy"]
    cx_i, cy_i = int(round(cx)), int(round(cy))

    cv2.circle(canvas, (cx_i, cy_i), int(round(radius)), (170, 92, 31), 3)
    cv2.circle(canvas, (cx_i, cy_i), 7, (66, 39, 15), -1)
    cv2.line(
        canvas,
        (cx_i, cy_i),
        (int(round(tip_x)), int(round(tip_y))),
        (58, 111, 217),
        5,
    )

    for angle in (result.start_angle_deg, result.end_angle_deg):
        x = cx + radius * cos(radians(angle))
        y = cy + radius * sin(radians(angle))
        cv2.line(canvas, (cx_i, cy_i), (int(x), int(y)), (134, 124, 12), 2)

    if result.value is None:
        text = f"{result.range_status.upper()} | angle {result.needle_angle_deg:.1f} deg"
    else:
        text = f"{result.value:.3f} {result.unit} | angle {result.needle_angle_deg:.1f} deg"
    cv2.rectangle(canvas, (18, 18), (740, 78), (255, 255, 255), -1)
    cv2.putText(canvas, text, (30, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (66, 39, 15), 2, cv2.LINE_AA)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(output_path.suffix or ".png", canvas)
    if not ok:
        raise ValueError(f"Unable to encode evidence image: {output_path.name}")
    encoded.tofile(output_path)

