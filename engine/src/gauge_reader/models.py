from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Calibration:
    gauge_id: str
    unit: str
    min_value: float
    max_value: float
    start_angle_deg: float
    end_angle_deg: float
    clockwise: bool = True
    normal_range: tuple[float, float] | None = None
    min_tick: float | None = None
    major_tick: float | None = None
    half_tick_tolerance: float | None = None
    angle_tolerance_deg: float = 3.0
    zero_snap_tolerance_deg: float = 3.0
    class_aliases: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class ReadingResult:
    gauge_id: str
    value: float | None
    display_value: float | None
    unit: str
    needle_angle_deg: float
    start_angle_deg: float
    end_angle_deg: float
    sweep_deg: float
    normal_range: list[float] | None
    range_status: str
    min_tick: float | None
    half_tick_tolerance: float | None
    confidence: float
    geometry: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "gauge_id": self.gauge_id,
            "value": round(self.value, 4) if self.value is not None else None,
            "display_value": self.display_value,
            "unit": self.unit,
            "needle_angle_deg": round(self.needle_angle_deg, 3),
            "start_angle_deg": round(self.start_angle_deg, 3),
            "end_angle_deg": round(self.end_angle_deg, 3),
            "sweep_deg": round(self.sweep_deg, 3),
            "normal_range": self.normal_range,
            "range_status": self.range_status,
            "min_tick": self.min_tick,
            "half_tick_tolerance": self.half_tick_tolerance,
            "confidence": round(self.confidence, 4),
            "geometry": self.geometry,
        }

