from __future__ import annotations

from dataclasses import dataclass
from math import atan2, degrees

import cv2
import numpy as np

from .mask_utils import largest_component


@dataclass(frozen=True)
class DialGeometry:
    center_x: float
    center_y: float
    radius: float


@dataclass(frozen=True)
class NeedleGeometry:
    angle_deg: float
    tip_x: float
    tip_y: float
    length: float


@dataclass(frozen=True)
class AngleProgress:
    progress_deg: float | None
    status: str
    endpoint_delta_deg: float


def fit_dial(dial_mask: np.ndarray) -> DialGeometry:
    mask = largest_component(dial_mask, min_area=100).astype(np.uint8) * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise ValueError("Dial contour was not found")
    contour = max(contours, key=cv2.contourArea)
    (cx, cy), radius = cv2.minEnclosingCircle(contour)
    if radius <= 0:
        raise ValueError("Dial radius is invalid")
    return DialGeometry(float(cx), float(cy), float(radius))


def needle_direction(
    needle_mask: np.ndarray,
    center_x: float,
    center_y: float,
    dial_radius: float,
    min_radius_ratio: float = 0.28,
) -> NeedleGeometry:
    ys, xs = np.nonzero(needle_mask)
    if xs.size < 10:
        raise ValueError("Needle mask has too few foreground pixels")
    dx = xs.astype(np.float64) - center_x
    dy = ys.astype(np.float64) - center_y
    distance = np.hypot(dx, dy)
    keep = distance >= dial_radius * min_radius_ratio
    dx, dy, distance = dx[keep], dy[keep], distance[keep]
    if dx.size < 10:
        raise ValueError("Needle pixels outside the dial hub are insufficient")

    coords = np.column_stack((dx, dy))
    covariance = np.cov(coords, rowvar=False)
    eigenvalues, eigenvectors = np.linalg.eigh(covariance)
    axis = eigenvectors[:, int(np.argmax(eigenvalues))]
    projection = coords @ axis
    positive = float(np.sum(np.maximum(projection, 0)))
    negative = float(np.sum(np.maximum(-projection, 0)))
    if negative > positive:
        axis = -axis

    tip = coords[np.argmax(coords @ axis)]
    tip_dx, tip_dy = float(tip[0]), float(tip[1])
    angle = degrees(atan2(tip_dy, tip_dx)) % 360.0
    return NeedleGeometry(
        angle_deg=angle,
        tip_x=center_x + tip_dx,
        tip_y=center_y + tip_dy,
        length=float(np.hypot(tip_dx, tip_dy)),
    )


def detect_tick_angles(
    tick_mask: np.ndarray,
    center_x: float,
    center_y: float,
    dial_radius: float,
    angle_bins: int = 720,
    inner_ratio: float = 0.68,
    outer_ratio: float = 0.98,
) -> list[float]:
    ys, xs = np.nonzero(tick_mask)
    if xs.size < 20:
        return []
    dx = xs.astype(np.float64) - center_x
    dy = ys.astype(np.float64) - center_y
    radius = np.hypot(dx, dy)
    keep = (radius >= dial_radius * inner_ratio) & (radius <= dial_radius * outer_ratio)
    dx, dy = dx[keep], dy[keep]
    if dx.size < 20:
        return []

    angles = np.degrees(np.arctan2(dy, dx)) % 360.0
    bins = np.histogram(angles, bins=angle_bins, range=(0.0, 360.0))[0].astype(np.float64)
    kernel = np.ones(5, dtype=np.float64) / 5.0
    smooth = np.convolve(np.r_[bins[-5:], bins, bins[:5]], kernel, mode="same")[5:-5]
    threshold = max(3.0, float(np.percentile(smooth, 72)))
    peak_indices = []
    for index in range(angle_bins):
        left = smooth[(index - 1) % angle_bins]
        right = smooth[(index + 1) % angle_bins]
        if smooth[index] >= threshold and smooth[index] >= left and smooth[index] >= right:
            peak_indices.append(index)

    peaks = sorted((index + 0.5) * 360.0 / angle_bins for index in peak_indices)
    merged: list[float] = []
    for angle in peaks:
        if not merged or min((angle - merged[-1]) % 360.0, (merged[-1] - angle) % 360.0) > 1.8:
            merged.append(angle)
    return merged


def screen_angle_between(start_angle: float, end_angle: float, clockwise: bool) -> float:
    if clockwise:
        return (end_angle - start_angle) % 360.0
    return (start_angle - end_angle) % 360.0


def screen_angle_progress(
    angle: float,
    start_angle: float,
    sample_sweep: float,
    clockwise: bool,
    tolerance_deg: float = 3.0,
    zero_snap_tolerance_deg: float = 3.0,
) -> AngleProgress:
    if clockwise:
        progress = (angle - start_angle) % 360.0
    else:
        progress = (start_angle - angle) % 360.0
    if progress <= sample_sweep:
        return AngleProgress(float(progress), "within_range", 0.0)
    if progress >= 360.0 - zero_snap_tolerance_deg:
        return AngleProgress(0.0, "snapped_to_min", 360.0 - progress)
    if progress >= 360.0 - tolerance_deg:
        return AngleProgress(None, "below_range", 360.0 - progress)
    if progress <= sample_sweep + zero_snap_tolerance_deg:
        return AngleProgress(sample_sweep, "snapped_to_max", progress - sample_sweep)
    if progress <= sample_sweep + tolerance_deg:
        return AngleProgress(None, "above_range", progress - sample_sweep)
    raise ValueError(
        f"Needle angle {angle:.2f} lies outside calibrated sweep "
        f"({start_angle:.2f} to {sample_sweep:.2f} degrees from start)"
    )

