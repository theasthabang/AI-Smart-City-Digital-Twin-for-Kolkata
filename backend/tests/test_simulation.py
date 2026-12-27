"""simulation.py: the junction model. Pure functions, no database and no web framework.

How the expected numbers were derived (by hand, with the formulas of the module docstring, then checked against the code):
defaults: cycle 90 s, lost 10 s, main rate 0.12, cross rate 0.10 vehicles per second, saturation flow 0.5.

main green 30 s, cross green 50 s
  main:  lambda = 30/90 = 0.3333, capacity = 0.5 * 0.3333 = 0.1667, X = 0.12 / 0.1667 = 0.72
         d1 = 90 * (1 - 0.3333)^2 / (2 * (1 - 0.3333 * 0.72)) = 40 / 1.52 = 26.32
         d2 = 0.72^2 / (2 * 0.12 * (1 - 0.72)) = 0.5184 / 0.0672 = 7.71          wait = 34.03 s
  cross: lambda = 0.5556, capacity = 0.2778, X = 0.36, d1 = 11.11, d2 = 1.01     wait = 12.12 s
  weighted = (0.12 * 34.03 + 0.10 * 12.12) / 0.22 = 24.07 s
main green 45 s: main wait 16.65 s, cross wait 23.73 s, weighted 19.87 s
main green 60 s: main wait  7.42 s, cross wait 74.53 s (cross X = 0.90), weighted 37.93 s
main green 20 s: main X = 0.12 / (0.5 * 20/90) = 1.08, so the main road is oversaturated
The tolerance is 0.5 s for the weighted averages (the brief says "about 24, 20 and 38") and 0.01 s for the road numbers.
"""
import itertools
import math

import pytest

from app.simulation import (
    X_CAP, compare_plans, evaluate_plan, recommend_main_green, road_delay,
)


# ---- the defaults ----

@pytest.mark.parametrize("main_green, weighted", [(30, 24.07), (45, 19.87), (60, 37.93)])
def test_weighted_average_wait_with_the_default_inputs(main_green, weighted):
    assert evaluate_plan(main_green).weighted_average_wait_s == pytest.approx(weighted, abs=0.5)


def test_every_number_of_the_main_green_30_example():
    plan = evaluate_plan(30)
    assert plan.cross_green_s == 50                                      # 90 - 10 - 30
    assert plan.main.green_ratio == pytest.approx(0.3333, abs=1e-4)
    assert plan.main.capacity == pytest.approx(0.1667, abs=1e-4)
    assert plan.main.degree_of_saturation == pytest.approx(0.72)
    assert plan.main.uniform_delay_s == pytest.approx(26.32, abs=0.01)
    assert plan.main.random_delay_s == pytest.approx(7.71, abs=0.01)
    assert plan.main.average_wait_s == pytest.approx(34.03, abs=0.01)
    assert plan.cross.degree_of_saturation == pytest.approx(0.36)
    assert plan.cross.average_wait_s == pytest.approx(12.12, abs=0.01)
    assert not plan.oversaturated


def test_the_weighted_average_counts_each_road_by_its_vehicles():
    plan = evaluate_plan(30, main_rate=0.30, cross_rate=0.10)
    expected = (0.30 * plan.main.average_wait_s + 0.10 * plan.cross.average_wait_s) / 0.40
    assert plan.weighted_average_wait_s == pytest.approx(expected)


# ---- behaviour ----

def test_a_longer_main_green_means_a_shorter_main_wait_and_a_longer_cross_wait():
    plans = [evaluate_plan(g) for g in range(22, 61)]                    # no road is oversaturated in this range
    assert not any(p.oversaturated for p in plans)
    main_waits = [p.main.average_wait_s for p in plans]
    cross_waits = [p.cross.average_wait_s for p in plans]
    assert main_waits == sorted(main_waits, reverse=True) and len(set(main_waits)) == len(main_waits)
    assert cross_waits == sorted(cross_waits) and len(set(cross_waits)) == len(cross_waits)


def test_more_vehicles_mean_a_longer_wait():
    waits = [evaluate_plan(30, main_rate=q).main.average_wait_s for q in (0.04, 0.06, 0.08, 0.10, 0.12, 0.14)]
    assert waits == sorted(waits) and len(set(waits)) == len(waits)


def test_a_slower_discharge_means_a_longer_wait():
    waits = [evaluate_plan(30, saturation_flow=s).weighted_average_wait_s for s in (0.8, 0.6, 0.5, 0.4)]
    assert waits == sorted(waits)


def test_the_weighted_average_is_lowest_in_the_middle():
    averages = {g: evaluate_plan(g).weighted_average_wait_s for g in range(22, 67)}
    best = min(averages, key=averages.get)
    assert 22 < best < 66 and averages[best] < averages[22] and averages[best] < averages[66]


# ---- oversaturation and the cap ----

def test_main_green_20_oversaturates_the_main_road_only():
    plan = evaluate_plan(20)
    assert plan.main.degree_of_saturation == pytest.approx(1.08)
    assert plan.main.oversaturated and not plan.cross.oversaturated and plan.oversaturated
    assert evaluate_plan(30).oversaturated is False


def test_oversaturated_means_X_of_1_or_more():
    # cycle 100, green 50, saturation flow 0.5: capacity is exactly 0.25 vehicles per second
    assert road_delay(50, 100, 0.25, 0.5).oversaturated is True          # X = 1.0
    assert road_delay(50, 100, 0.24, 0.5).oversaturated is False         # X = 0.96


def test_X_is_capped_at_0_97_inside_the_delay_formulas_but_reported_as_it_is():
    road = road_delay(50, 100, 0.375, 0.5)                               # X = 1.5
    assert road.degree_of_saturation == pytest.approx(1.5)
    assert X_CAP == 0.97
    d1 = 100 * (1 - 0.5) ** 2 / (2 * (1 - 0.5 * 0.97))
    d2 = 0.97 ** 2 / (2 * 0.375 * (1 - 0.97))
    assert road.uniform_delay_s == pytest.approx(d1) and road.random_delay_s == pytest.approx(d2)
    assert math.isfinite(road.average_wait_s)                            # no division by zero, however big X gets
    assert math.isfinite(road_delay(10, 180, 1.0, 0.1).average_wait_s)


# ---- compare_plans ----

def test_compare_plans_gives_new_minus_current_so_negative_is_better():
    result = compare_plans(30, 45)
    assert result.current.main_green_s == 30 and result.new.main_green_s == 45
    d = result.difference
    assert d.weighted_average_wait_s == pytest.approx(result.new.weighted_average_wait_s - result.current.weighted_average_wait_s)
    assert d.weighted_average_wait_s == pytest.approx(19.87 - 24.07, abs=0.05) and d.weighted_average_wait_s < 0
    assert d.main_wait_s < 0 < d.cross_wait_s                            # the main road gains, the cross road loses
    assert compare_plans(45, 30).difference.weighted_average_wait_s > 0
    assert compare_plans(30, 30).difference.weighted_average_wait_s == 0


# ---- recommend_main_green ----

def test_the_recommendation_is_the_lowest_weighted_average_of_every_whole_second():
    best = recommend_main_green()
    plans = [evaluate_plan(g) for g in range(10, 71)]                    # cross green stays at least 10 s: main is at most 70
    assert best.weighted_average_wait_s == min(p.weighted_average_wait_s for p in plans if not p.oversaturated)
    assert best.main_green_s == 44 and best.weighted_average_wait_s == pytest.approx(19.85, abs=0.05)
    assert best.main_green_s == int(best.main_green_s)
    assert best.weighted_average_wait_s <= evaluate_plan(30).weighted_average_wait_s


def test_the_scan_includes_both_ends_of_the_range():
    # almost all vehicles on the main road: the best plan is the longest main green the 10 s rule allows (90 - 10 - 10 = 70)
    assert recommend_main_green(main_rate=0.30, cross_rate=0.01).main_green_s == 70
    # almost all vehicles on the cross road: the best plan is the shortest main green, 10 s
    assert recommend_main_green(main_rate=0.01, cross_rate=0.30).main_green_s == 10


def test_the_recommendation_leaves_the_cross_road_at_least_10_seconds():
    best = recommend_main_green(main_rate=0.05, cross_rate=0.01)
    assert best.cross_green_s >= 10 and best.main_green_s >= 10


def test_the_recommendation_does_not_pick_a_plan_with_an_oversaturated_road_when_there_is_another_choice():
    settings = dict(cycle_s=60, lost_s=10, main_rate=0.2, cross_rate=0.2)
    plans = [evaluate_plan(g, **settings) for g in range(10, 41)]
    raw_best = min(plans, key=lambda p: p.weighted_average_wait_s)
    assert raw_best.oversaturated                                        # the lowest number alone would starve a road ...
    best = recommend_main_green(**settings)
    assert not best.oversaturated and best.main_green_s == 25            # ... so a plan without one is chosen


def test_if_every_plan_is_oversaturated_the_lowest_weighted_average_is_chosen():
    settings = dict(main_rate=1.0, cross_rate=1.0)
    plans = [evaluate_plan(g, **settings) for g in range(10, 71)]
    assert all(p.oversaturated for p in plans)
    assert recommend_main_green(**settings).weighted_average_wait_s == min(p.weighted_average_wait_s for p in plans)


# ---- bad input ----

@pytest.mark.parametrize("call", [
    lambda: evaluate_plan(9),                                            # main green under 10 s
    lambda: evaluate_plan(71),                                           # leaves 9 s for the cross road
    lambda: evaluate_plan(30, cycle_s=0),
    lambda: evaluate_plan(30, main_rate=0),
    lambda: evaluate_plan(30, main_rate=-0.1),
    lambda: evaluate_plan(30, saturation_flow=0),
    lambda: evaluate_plan(30, cross_rate=float("nan")),
    lambda: evaluate_plan(30, cycle_s=float("inf")),
    lambda: road_delay(100, 90, 0.1, 0.5),                               # green longer than the cycle
    lambda: road_delay(0, 90, 0.1, 0.5),
    lambda: recommend_main_green(cycle_s=40, lost_s=30),                 # no room for two 10 s greens
    lambda: compare_plans(30, 75),
])
def test_bad_input_is_a_ValueError(call):
    with pytest.raises(ValueError):
        call()


def test_a_grid_of_plausible_inputs_never_raises_and_never_gives_a_bad_number():
    for cycle, lost, qm, qc, s in itertools.product((40, 90, 180), (0, 10, 30), (0.01, 0.12, 1.0), (0.01, 0.1, 1.0), (0.1, 0.5, 1.0)):
        if cycle - lost < 20:
            continue
        best = recommend_main_green(cycle, lost, qm, qc, s)
        for g in (10, int((cycle - lost) / 2), cycle - lost - 10):
            plan = evaluate_plan(g, cycle, lost, qm, qc, s)
            assert all(math.isfinite(v) and v >= 0 for v in (plan.main.average_wait_s, plan.cross.average_wait_s, plan.weighted_average_wait_s))
        assert 10 <= best.main_green_s <= cycle - lost - 10