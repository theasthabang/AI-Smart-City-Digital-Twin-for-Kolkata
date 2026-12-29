from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..auth import require_staff
from ..simulation import MIN_GREEN_S, PlanResult, compare_plans, recommend_main_green

router = APIRouter(tags=["simulation"])

ESTIMATE_NOTE = (
    "This is an ESTIMATE from a simplified textbook model (Webster, 1958). It is not calibrated against real traffic, "
    "and the arrival rates are assumptions or a count from a demo video, not live counts."
)


class SimulationRequest(BaseModel):
    """Strict: a wrong type, an unknown field or a value out of range is a 422, never a 500."""
    model_config = ConfigDict(strict=True, extra="forbid")

    main_green_s: int = Field(ge=10, le=80)                      # the new plan: green seconds of the main road
    current_main_green_s: int = Field(default=30, ge=10, le=80)  # the plan that is in use now
    cycle_s: int = Field(default=90, ge=40, le=180)
    lost_s: int = Field(default=10, ge=0, le=30)
    main_rate: float = Field(default=0.12, ge=0.01, le=1.0, allow_inf_nan=False)    # vehicles per second (an assumption)
    cross_rate: float = Field(default=0.10, ge=0.01, le=1.0, allow_inf_nan=False)   # vehicles per second (an assumption)
    saturation_flow: float = Field(default=0.5, ge=0.1, le=1.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def both_roads_get_enough_green(self):
        room = self.cycle_s - self.lost_s
        if room < 2 * MIN_GREEN_S:
            raise ValueError(f"cycle_s minus lost_s must be at least {2 * MIN_GREEN_S} s, so that each road gets {MIN_GREEN_S} s of green (it is {room} s)")
        for name in ("main_green_s", "current_main_green_s"):
            cross = room - getattr(self, name)
            if cross < MIN_GREEN_S:
                raise ValueError(f"{name} {getattr(self, name)} leaves {cross} s for the cross road, which needs at least {MIN_GREEN_S} s "
                                 f"(cross green = cycle_s - lost_s - {name})")
        return self


class PlanOut(BaseModel):
    main_green_s: int
    cross_green_s: int
    main_wait_s: float                 # estimated average wait of a vehicle on the main road
    cross_wait_s: float
    weighted_average_wait_s: float
    main_degree_of_saturation: float   # X: 1 means demand equals capacity
    cross_degree_of_saturation: float
    main_oversaturated: bool           # X >= 1: the wait keeps growing, show it as "120+ s"
    cross_oversaturated: bool
    oversaturated: bool


class DifferenceOut(BaseModel):
    """New minus current, in seconds. A negative number is better."""
    main_wait_s: float
    cross_wait_s: float
    weighted_average_wait_s: float


class SimulationOut(BaseModel):
    estimate: Literal[True] = True
    estimate_note: str
    inputs: dict
    current: PlanOut
    new: PlanOut
    difference: DifferenceOut
    recommended_main_green_s: int
    recommended_weighted_average_wait_s: float
    recommended_oversaturated: bool
    assumptions: list[str]


def _plan_out(plan: PlanResult) -> dict:
    return {
        "main_green_s": int(plan.main_green_s),
        "cross_green_s": int(plan.cross_green_s),
        "main_wait_s": round(plan.main.average_wait_s, 2),
        "cross_wait_s": round(plan.cross.average_wait_s, 2),
        "weighted_average_wait_s": round(plan.weighted_average_wait_s, 2),
        "main_degree_of_saturation": round(plan.main.degree_of_saturation, 3),
        "cross_degree_of_saturation": round(plan.cross.degree_of_saturation, 3),
        "main_oversaturated": plan.main.oversaturated,
        "cross_oversaturated": plan.cross.oversaturated,
        "oversaturated": plan.oversaturated,
    }


def _assumptions(r: SimulationRequest, any_oversaturated: bool) -> list[str]:
    items = [
        f"The arrival rates ({r.main_rate:g} and {r.cross_rate:g} vehicles per second) are assumptions entered by the user, or a count from a demo video "
        "that is not from Kolkata. Nothing is counted live.",
        "A simplified textbook model (Webster, 1958): one junction, two phases, fixed signal times, random arrivals. "
        "It is not calibrated against real traffic.",
        f"A saturation flow of {r.saturation_flow:g} vehicles per second of green is a typical textbook value, not measured at this junction.",
        f"One cycle is {r.cycle_s} s, of which {r.lost_s} s is lost time; the rest is shared between the two roads as green.",
        "Turning vehicles, pedestrians, buses, lane changes, queues that block the junction and nearby signals are ignored.",
        "Waits are averages per vehicle: single vehicles wait less or more.",
    ]
    if any_oversaturated:
        items.append("A road is oversaturated (demand at or above capacity): its queue keeps growing, so its wait is longer than any number shown.")
    return items


@router.post("/simulate", response_model=SimulationOut)
def simulate(request: SimulationRequest, user: dict = Depends(require_staff)):
    """What-if for one junction: the estimated waits for the current main green and a new one, and a suggested main green.
    An ESTIMATE from a simplified model with assumed arrival rates (see docs/simulation.md). No database is used."""
    settings = dict(cycle_s=request.cycle_s, lost_s=request.lost_s, main_rate=request.main_rate,
                    cross_rate=request.cross_rate, saturation_flow=request.saturation_flow)
    comparison = compare_plans(request.current_main_green_s, request.main_green_s, **settings)
    best = recommend_main_green(**settings)
    return {
        "estimate": True,
        "estimate_note": ESTIMATE_NOTE,
        "inputs": request.model_dump(),
        "current": _plan_out(comparison.current),
        "new": _plan_out(comparison.new),
        "difference": {
            "main_wait_s": round(comparison.difference.main_wait_s, 2),
            "cross_wait_s": round(comparison.difference.cross_wait_s, 2),
            "weighted_average_wait_s": round(comparison.difference.weighted_average_wait_s, 2),
        },
        "recommended_main_green_s": int(best.main_green_s),
        "recommended_weighted_average_wait_s": round(best.weighted_average_wait_s, 2),
        "recommended_oversaturated": best.oversaturated,
        "assumptions": _assumptions(request, comparison.current.oversaturated or comparison.new.oversaturated or best.oversaturated),
    }