"""What-if simulation for ONE junction: how long do vehicles wait if the signal timing changes?

THIS IS AN ESTIMATE. It is a simplified textbook model (Webster, 1958), not calibrated against real traffic, and the
arrival rates are ASSUMPTIONS typed in by a person: the vehicle-counting module is not built, so nothing here is measured.
Pure functions: no database, no web framework, only arithmetic.

The junction: two roads, the main road and the cross road, take turns. One full round of the lights is the CYCLE.

  cycle_s          length of one full round of the lights (default 90 s)
  lost_s           seconds of every cycle in which nobody really moves (start-up and clearing the junction), default 10 s
  main_green_s     green seconds of the main road. The cross road gets the rest:
                   cross_green_s = cycle_s - lost_s - main_green_s
  main_rate, cross_rate    vehicles arriving per second on each road (defaults 0.12 and 0.10)
  saturation_flow  vehicles per second that can leave while the light is green and a queue is moving (default 0.5,
                   about one vehicle every 2 seconds)

For each road with green g and arrival rate q, in plain words:

  lambda  = g / cycle_s                       the share of the cycle that is green for this road
  capacity = saturation_flow * lambda         the vehicles per second this road can pass on average
  X       = q / capacity                      the degree of saturation: 1 means demand equals capacity
  d1 (uniform delay)  = cycle_s * (1 - lambda)^2 / (2 * (1 - lambda * X_used))
                        the wait if vehicles arrived at perfectly even spacing: mostly standing through the red
  d2 (random delay)   = X_used^2 / (2 * q * (1 - X_used))
                        the extra wait because real arrivals come in bunches, so queues sometimes build up.
                        It grows steeply as X gets close to 1
  average_wait_s = d1 + d2                    the average wait of a vehicle on this road, in seconds

X_used is X, but never more than 0.97, so that the formulas do not divide by zero. A road with X >= 1 is OVERSATURATED:
more vehicles come than can leave, the queue grows for as long as the pattern lasts, and the wait keeps growing. For such a
road the number returned is only a floor (it is not even a steady estimate), and callers should show it as "120+ s".

The weighted average wait of the junction counts each road by how many vehicles use it:
  (main_rate * wait_main + cross_rate * wait_cross) / (main_rate + cross_rate)

What the model leaves out: turning movements, pedestrians, buses and trucks, lane changes, queues that block the
junction, neighbouring signals, and any change in arrivals over the hour.
"""
import math
from dataclasses import dataclass

DEFAULT_CYCLE_S = 90
DEFAULT_LOST_S = 10
DEFAULT_MAIN_RATE = 0.12      # vehicles per second: an assumption
DEFAULT_CROSS_RATE = 0.10     # vehicles per second: an assumption
DEFAULT_SATURATION_FLOW = 0.5  # vehicles per second of green: a textbook value, not measured here
X_CAP = 0.97                  # X is never taken above this inside d1 and d2
MIN_GREEN_S = 10              # both roads get at least this much green


@dataclass(frozen=True)
class RoadDelay:
    green_s: float
    arrival_rate: float
    green_ratio: float           # lambda
    capacity: float              # vehicles per second
    degree_of_saturation: float  # X, the real one (it can be above 1)
    uniform_delay_s: float       # d1
    random_delay_s: float        # d2
    average_wait_s: float        # d1 + d2
    oversaturated: bool          # X >= 1


@dataclass(frozen=True)
class PlanResult:
    main_green_s: float
    cross_green_s: float
    main: RoadDelay
    cross: RoadDelay
    weighted_average_wait_s: float

    @property
    def oversaturated(self) -> bool:
        return self.main.oversaturated or self.cross.oversaturated


@dataclass(frozen=True)
class Difference:
    """New minus current, in seconds. A negative number is better (a shorter wait)."""
    main_wait_s: float
    cross_wait_s: float
    weighted_average_wait_s: float


@dataclass(frozen=True)
class Comparison:
    current: PlanResult
    new: PlanResult
    difference: Difference


def _check_positive(**values):
    for name, value in values.items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a number above 0, got {value!r}")


def road_delay(green_s: float, cycle_s: float, arrival_rate: float, saturation_flow: float) -> RoadDelay:
    """The average wait on one road, with the formulas in the module docstring."""
    _check_positive(green_s=green_s, cycle_s=cycle_s, arrival_rate=arrival_rate, saturation_flow=saturation_flow)
    if green_s > cycle_s:
        raise ValueError("green_s cannot be longer than cycle_s")
    green_ratio = green_s / cycle_s
    capacity = saturation_flow * green_ratio
    x = arrival_rate / capacity
    x_used = min(x, X_CAP)
    d1 = cycle_s * (1 - green_ratio) ** 2 / (2 * (1 - green_ratio * x_used))
    d2 = x_used ** 2 / (2 * arrival_rate * (1 - x_used))
    return RoadDelay(green_s, arrival_rate, green_ratio, capacity, x, d1, d2, d1 + d2, x >= 1)


def evaluate_plan(
    main_green_s: float,
    cycle_s: float = DEFAULT_CYCLE_S,
    lost_s: float = DEFAULT_LOST_S,
    main_rate: float = DEFAULT_MAIN_RATE,
    cross_rate: float = DEFAULT_CROSS_RATE,
    saturation_flow: float = DEFAULT_SATURATION_FLOW,
) -> PlanResult:
    """One signal plan: the wait on each road and the weighted average. Both roads need at least 10 s of green."""
    cross_green_s = cycle_s - lost_s - main_green_s
    if main_green_s < MIN_GREEN_S or cross_green_s < MIN_GREEN_S:
        raise ValueError(
            f"both roads need at least {MIN_GREEN_S} s of green: main {main_green_s} s, cross {cross_green_s} s "
            f"(cross = cycle {cycle_s} - lost {lost_s} - main)"
        )
    main = road_delay(main_green_s, cycle_s, main_rate, saturation_flow)
    cross = road_delay(cross_green_s, cycle_s, cross_rate, saturation_flow)
    weighted = (main_rate * main.average_wait_s + cross_rate * cross.average_wait_s) / (main_rate + cross_rate)
    return PlanResult(main_green_s, cross_green_s, main, cross, weighted)


def compare_plans(
    current_main_green_s: float,
    new_main_green_s: float,
    cycle_s: float = DEFAULT_CYCLE_S,
    lost_s: float = DEFAULT_LOST_S,
    main_rate: float = DEFAULT_MAIN_RATE,
    cross_rate: float = DEFAULT_CROSS_RATE,
    saturation_flow: float = DEFAULT_SATURATION_FLOW,
) -> Comparison:
    """The current plan against a new one, with the difference (new minus current: negative is better)."""
    settings = dict(cycle_s=cycle_s, lost_s=lost_s, main_rate=main_rate, cross_rate=cross_rate, saturation_flow=saturation_flow)
    current = evaluate_plan(current_main_green_s, **settings)
    new = evaluate_plan(new_main_green_s, **settings)
    return Comparison(current, new, Difference(
        main_wait_s=new.main.average_wait_s - current.main.average_wait_s,
        cross_wait_s=new.cross.average_wait_s - current.cross.average_wait_s,
        weighted_average_wait_s=new.weighted_average_wait_s - current.weighted_average_wait_s,
    ))


def recommend_main_green(
    cycle_s: float = DEFAULT_CYCLE_S,
    lost_s: float = DEFAULT_LOST_S,
    main_rate: float = DEFAULT_MAIN_RATE,
    cross_rate: float = DEFAULT_CROSS_RATE,
    saturation_flow: float = DEFAULT_SATURATION_FLOW,
) -> PlanResult:
    """Tries every whole-second main green (the cross road keeps at least 10 s) and returns the plan with the lowest
    weighted average wait. On a tie the shorter main green wins.

    One safeguard: a plan in which a road is oversaturated is only chosen when EVERY plan has one. Otherwise a road
    with very few vehicles could be starved (its wait is huge, but it hardly counts in the weighted average)."""
    settings = dict(cycle_s=cycle_s, lost_s=lost_s, main_rate=main_rate, cross_rate=cross_rate, saturation_flow=saturation_flow)
    last_main_green = int(cycle_s - lost_s - MIN_GREEN_S)
    if last_main_green < MIN_GREEN_S:
        raise ValueError("cycle_s minus lost_s must leave at least 10 s of green for each road")
    plans = [evaluate_plan(g, **settings) for g in range(MIN_GREEN_S, last_main_green + 1)]
    candidates = [p for p in plans if not p.oversaturated] or plans
    return min(candidates, key=lambda p: p.weighted_average_wait_s)