from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import numpy as np

from .geometry import (
    detect_tick_angles,
    fit_dial,
    needle_direction,
    screen_angle_between,
    screen_angle_progress,
)
from .mask_utils import clean_mask
from .models import Calibration, ReadingResult


def _confidence(
    dial_mask: np.ndarray,
    needle_mask: np.ndarray,
    tick_count: int,
    needle_length: float,
    dial_radius: float,
    progress: float,
    sweep: float,
) -> float:
    image_area = float(dial_mask.size)
    dial_coverage = float(np.count_nonzero(dial_mask)) / image_area
    needle_ratio = needle_length / max(dial_radius, 1.0)
    dial_score = np.clip(dial_coverage / 0.08, 0.0, 1.0)
    needle_score = np.clip((needle_ratio - 0.25) / 0.45, 0.0, 1.0)
    tick_score = np.clip(tick_count / 20.0, 0.0, 1.0)
    angle_margin = min(progress, max(sweep - progress, 0.0)) / max(sweep, 1.0)
    margin_score = np.clip(angle_margin / 0.06, 0.0, 1.0)
    return float(
        np.clip(
            0.35 * dial_score
            + 0.25 * needle_score
            + 0.20 * tick_score
            + 0.20 * margin_score,
            0.0,
            1.0,
        )
    )


def read_gauge(
    image_shape: tuple[int, int],
    dial_mask: np.ndarray,
    needle_mask: np.ndarray,
    ticks_mask: np.ndarray,
    calibration: Calibration,
) -> ReadingResult:
    expected = image_shape
    dial = clean_mask(dial_mask)
    needle = clean_mask(needle_mask, min_area=10)
    ticks = ticks_mask[: expected[0], : expected[1]].astype(bool)

    dial_geometry = fit_dial(dial)
    needle_geometry = needle_direction(
        needle,
        dial_geometry.center_x,
        dial_geometry.center_y,
        dial_geometry.radius,
    )
    tick_angles = detect_tick_angles(
        ticks,
        dial_geometry.center_x,
        dial_geometry.center_y,
        dial_geometry.radius,
    )
    sweep = screen_angle_between(
        calibration.start_angle_deg,
        calibration.end_angle_deg,
        calibration.clockwise,
    )
    angle_progress = screen_angle_progress(
        needle_geometry.angle_deg,
        calibration.start_angle_deg,
        sweep,
        calibration.clockwise,
        calibration.angle_tolerance_deg,
        calibration.zero_snap_tolerance_deg,
    )
    progress = angle_progress.progress_deg
    value: float | None = None
    display_value = None
    if progress is not None:
        ratio = progress / sweep
        value = calibration.min_value + ratio * (calibration.max_value - calibration.min_value)
        if calibration.min_tick and calibration.min_tick > 0:
            display_value = float(
                (Decimal(str(value)) / Decimal(str(calibration.min_tick))).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
                * Decimal(str(calibration.min_tick))
            )
            display_value = float(
                Decimal(str(display_value)).quantize(
                    Decimal(str(calibration.min_tick)), rounding=ROUND_HALF_UP
                )
            )

    if angle_progress.status in ("below_range", "above_range"):
        range_status = angle_progress.status
    elif value is None:
        range_status = "unreadable"
    elif calibration.normal_range is None:
        range_status = "not_configured"
    else:
        low, high = calibration.normal_range
        range_status = "normal" if low <= value <= high else "abnormal"

    confidence = _confidence(
        dial,
        needle,
        len(tick_angles),
        needle_geometry.length,
        dial_geometry.radius,
        progress
        if progress is not None
        else (0.0 if angle_progress.status == "below_range" else sweep),
        sweep,
    )
    geometry: dict[str, Any] = {
        "center_xy": [round(dial_geometry.center_x, 2), round(dial_geometry.center_y, 2)],
        "dial_radius_px": round(dial_geometry.radius, 2),
        "needle_tip_xy": [round(needle_geometry.tip_x, 2), round(needle_geometry.tip_y, 2)],
        "needle_length_px": round(needle_geometry.length, 2),
        "tick_peak_count": len(tick_angles),
        "tick_angles_deg": [round(angle, 2) for angle in tick_angles],
        "angular_progress_deg": round(progress, 2) if progress is not None else None,
        "angle_status": angle_progress.status,
        "endpoint_delta_deg": round(angle_progress.endpoint_delta_deg, 2),
    }
    return ReadingResult(
        gauge_id=calibration.gauge_id,
        value=value,
        display_value=display_value,
        unit=calibration.unit,
        needle_angle_deg=needle_geometry.angle_deg,
        start_angle_deg=calibration.start_angle_deg,
        end_angle_deg=calibration.end_angle_deg,
        sweep_deg=sweep,
        normal_range=list(calibration.normal_range) if calibration.normal_range else None,
        range_status=range_status,
        min_tick=calibration.min_tick,
        half_tick_tolerance=calibration.half_tick_tolerance,
        confidence=confidence,
        geometry=geometry,
    )

