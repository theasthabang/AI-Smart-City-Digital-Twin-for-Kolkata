"""POST /simulate: no database, so these run anywhere. Bad input must be a 422, never a 500."""
import random

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)  # no "with": the Kafka broadcaster is not started


def post(body):
    return client.post("/simulate", json=body)


def test_the_response_has_the_agreed_shape():
    r = post({"main_green_s": 45})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"estimate", "estimate_note", "inputs", "current", "new", "difference", "recommended_main_green_s",
                         "recommended_weighted_average_wait_s", "recommended_oversaturated", "assumptions"}
    plan_keys = {"main_green_s", "cross_green_s", "main_wait_s", "cross_wait_s", "weighted_average_wait_s",
                 "main_degree_of_saturation", "cross_degree_of_saturation", "main_oversaturated", "cross_oversaturated", "oversaturated"}
    assert set(body["current"]) == plan_keys and set(body["new"]) == plan_keys
    assert set(body["difference"]) == {"main_wait_s", "cross_wait_s", "weighted_average_wait_s"}


def test_it_says_estimate_and_that_the_inputs_are_assumptions():
    body = post({"main_green_s": 45}).json()
    assert body["estimate"] is True
    assert "ESTIMATE" in body["estimate_note"] and "assumptions" in body["estimate_note"]
    text = " ".join(body["assumptions"]).lower()
    assert "assumptions entered by the user" in text and "not calibrated" in text and "nothing is counted live" in text
    assert len(body["assumptions"]) >= 5 and all(isinstance(a, str) for a in body["assumptions"])


def test_the_defaults_are_used_and_the_inputs_are_echoed():
    body = post({"main_green_s": 45}).json()
    assert body["inputs"] == {"main_green_s": 45, "current_main_green_s": 30, "cycle_s": 90, "lost_s": 10,
                              "main_rate": 0.12, "cross_rate": 0.1, "saturation_flow": 0.5}
    assert body["current"]["main_green_s"] == 30 and body["current"]["cross_green_s"] == 50
    assert body["new"]["main_green_s"] == 45 and body["new"]["cross_green_s"] == 35


def test_the_numbers_match_the_model():
    body = post({"main_green_s": 45}).json()
    assert body["current"]["weighted_average_wait_s"] == pytest.approx(24.07, abs=0.01)
    assert body["new"]["weighted_average_wait_s"] == pytest.approx(19.87, abs=0.01)
    assert body["current"]["main_degree_of_saturation"] == 0.72
    assert body["recommended_main_green_s"] == 44
    assert body["recommended_weighted_average_wait_s"] == pytest.approx(19.85, abs=0.01)
    assert body["recommended_oversaturated"] is False


def test_the_difference_is_new_minus_current():
    body = post({"main_green_s": 45}).json()
    d = body["difference"]
    assert d["weighted_average_wait_s"] == pytest.approx(body["new"]["weighted_average_wait_s"] - body["current"]["weighted_average_wait_s"], abs=0.011)
    assert d["weighted_average_wait_s"] < 0                                # shorter is negative
    assert d["main_wait_s"] < 0 < d["cross_wait_s"]
    assert post({"main_green_s": 30, "current_main_green_s": 45}).json()["difference"]["weighted_average_wait_s"] > 0


def test_oversaturation_is_flagged_and_explained():
    body = post({"main_green_s": 20}).json()
    assert body["new"]["main_oversaturated"] is True and body["new"]["cross_oversaturated"] is False
    assert body["new"]["oversaturated"] is True and body["current"]["oversaturated"] is False
    assert body["new"]["main_degree_of_saturation"] == 1.08
    assert any("oversaturated" in a for a in body["assumptions"])
    assert not any("oversaturated" in a for a in post({"main_green_s": 45}).json()["assumptions"])


def test_other_settings_change_the_result():
    rush = post({"main_green_s": 30, "main_rate": 0.15, "cross_rate": 0.12}).json()
    quiet = post({"main_green_s": 30, "main_rate": 0.06, "cross_rate": 0.05}).json()
    assert rush["new"]["weighted_average_wait_s"] > quiet["new"]["weighted_average_wait_s"]
    longer = post({"main_green_s": 30, "cycle_s": 120}).json()
    assert longer["new"]["cross_green_s"] == 80


# ---- every 422 ----

@pytest.mark.parametrize("body, part_of_message", [
    ({}, "Field required"),                                                                # main_green_s is required
    ({"main_green_s": 9}, "greater than or equal to 10"),
    ({"main_green_s": 81}, "less than or equal to 80"),
    ({"main_green_s": 30, "current_main_green_s": 9}, "greater than or equal to 10"),
    ({"main_green_s": 30, "current_main_green_s": 81}, "less than or equal to 80"),
    ({"main_green_s": 30, "cycle_s": 39}, "greater than or equal to 40"),
    ({"main_green_s": 30, "cycle_s": 181}, "less than or equal to 180"),
    ({"main_green_s": 30, "lost_s": -1}, "greater than or equal to 0"),
    ({"main_green_s": 30, "lost_s": 31}, "less than or equal to 30"),
    ({"main_green_s": 30, "main_rate": 0.009}, "greater than or equal to 0.01"),
    ({"main_green_s": 30, "main_rate": 1.01}, "less than or equal to 1"),
    ({"main_green_s": 30, "cross_rate": 0.009}, "greater than or equal to 0.01"),
    ({"main_green_s": 30, "cross_rate": 1.5}, "less than or equal to 1"),
    ({"main_green_s": 30, "saturation_flow": 0.09}, "greater than or equal to 0.1"),
    ({"main_green_s": 30, "saturation_flow": 1.01}, "less than or equal to 1"),
    ({"main_green_s": "30"}, "valid integer"),                                             # strict: no numbers as text
    ({"main_green_s": 30.5}, "valid integer"),
    ({"main_green_s": True}, "valid integer"),
    ({"main_green_s": None}, "valid integer"),
    ({"main_green_s": 30, "main_rate": "0.1"}, "valid number"),
    ({"main_green_s": 30, "main_rate": None}, "valid number"),
    ({"main_green_s": 30, "typo_rate": 0.1}, "Extra inputs are not permitted"),            # a misspelt field is not ignored
])
def test_bad_input_is_422_with_a_clear_message(body, part_of_message):
    r = post(body)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list) and set(detail[0]) == {"loc", "msg", "type"}
    assert part_of_message in detail[0]["msg"]


@pytest.mark.parametrize("body, part_of_message", [
    ({"main_green_s": 75}, "main_green_s 75 leaves 5 s for the cross road"),               # both greens need at least 10 s
    ({"main_green_s": 30, "current_main_green_s": 75}, "current_main_green_s 75 leaves 5 s"),
    ({"main_green_s": 30, "cycle_s": 40, "lost_s": 30}, "cycle_s minus lost_s must be at least 20 s"),
    ({"main_green_s": 30, "cycle_s": 50, "lost_s": 15}, "main_green_s 30 leaves 5 s"),
])
def test_both_roads_need_at_least_10_seconds_of_green(body, part_of_message):
    r = post(body)
    assert r.status_code == 422
    assert part_of_message in r.json()["detail"][0]["msg"]


def test_the_edge_that_is_still_allowed_is_allowed():
    assert post({"main_green_s": 70}).status_code == 200                                   # cross road gets exactly 10 s
    assert post({"main_green_s": 10}).status_code == 200
    assert post({"main_green_s": 10, "current_main_green_s": 80, "cycle_s": 100}).status_code == 200


def test_not_a_number_literals_are_422():
    for text in ('{"main_green_s": 30, "main_rate": NaN}', '{"main_green_s": 30, "saturation_flow": Infinity}'):
        r = client.post("/simulate", content=text, headers={"content-type": "application/json"})
        assert r.status_code == 422, text


@pytest.mark.parametrize("content", ["", "not json", "[]", "[1, 2]", "null", "30", '"text"', "{"])
def test_a_body_that_is_not_an_object_is_422(content):
    r = client.post("/simulate", content=content, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_the_422_does_not_echo_the_input():
    r = post({"main_green_s": "SECRET-VALUE"})
    assert r.status_code == 422 and "SECRET-VALUE" not in r.text


def test_only_post_is_allowed():
    assert client.get("/simulate").status_code == 405


def test_random_garbage_never_gives_a_500():
    rng = random.Random(3)
    values = [0, 1, 9, 10, 30, 80, 81, -5, 10**12, 0.5, 1e-9, 1e300, -0.0, "x", "", None, True, [], {}, [1]]
    fields = ["main_green_s", "current_main_green_s", "cycle_s", "lost_s", "main_rate", "cross_rate", "saturation_flow", "other"]
    for _ in range(300):
        body = {f: rng.choice(values) for f in rng.sample(fields, rng.randint(0, len(fields)))}
        assert post(body).status_code in (200, 422), body