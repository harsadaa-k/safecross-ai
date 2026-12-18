"""Simplified stopping-distance model (FR-08, Section 6.2).

d_stop = v * t_reaction + v^2 / (2 * a_effective),  a_effective = a * road_factor
margin = distance_to_crossing - d_stop - safety_buffer - uncertainty_fraction * distance

These are prototype assumptions. A positive margin is NOT proof that stopping is
guaranteed; a negative/small margin means comfortable stopping may be difficult
under the stated assumptions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class StoppingModel:
    reaction_time_s: float = 1.5
    deceleration_mps2: float = 4.5
    road_condition_factor: float = 1.0
    safety_buffer_m: float = 3.0
    uncertainty_fraction: float = 0.10

    @classmethod
    def from_config(cls, cfg: Dict) -> "StoppingModel":
        return cls(
            reaction_time_s=float(cfg.get("reaction_time_s", 1.5)),
            deceleration_mps2=float(cfg.get("deceleration_mps2", 4.5)),
            road_condition_factor=float(cfg.get("road_condition_factor", 1.0)),
            safety_buffer_m=float(cfg.get("safety_buffer_m", 3.0)),
            uncertainty_fraction=float(cfg.get("uncertainty_fraction", 0.10)),
        )

    @property
    def effective_deceleration(self) -> float:
        return self.deceleration_mps2 * self.road_condition_factor

    def stopping_distance(self, speed_mps: float) -> float:
        return stopping_distance(speed_mps, self.reaction_time_s, self.effective_deceleration)

    def margin(self, distance_m: float, speed_mps: float) -> float:
        return stopping_margin(distance_m, self.stopping_distance(speed_mps), self.safety_buffer_m,
                               self.uncertainty_fraction)

    def describe(self) -> str:
        return (f"t_reaction={self.reaction_time_s:.1f}s, a_eff={self.effective_deceleration:.1f}m/s^2 "
                f"(a={self.deceleration_mps2:.1f} x road {self.road_condition_factor:.2f}), "
                f"buffer={self.safety_buffer_m:.1f}m, uncertainty={self.uncertainty_fraction:.0%} of distance")


def stopping_distance(speed_mps: float, reaction_time_s: float, deceleration_mps2: float) -> float:
    if speed_mps < 0:
        raise ValueError("speed must be non-negative")
    if deceleration_mps2 <= 0:
        raise ValueError("deceleration must be positive")
    return speed_mps * reaction_time_s + speed_mps ** 2 / (2.0 * deceleration_mps2)


def stopping_margin(distance_m: float, stopping_distance_m: float, safety_buffer_m: float = 0.0,
                    uncertainty_fraction: float = 0.0) -> float:
    return distance_m - stopping_distance_m - safety_buffer_m - uncertainty_fraction * max(distance_m, 0.0)
