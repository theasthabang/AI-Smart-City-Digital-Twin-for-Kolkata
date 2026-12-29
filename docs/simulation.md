# What-if simulation: one junction, signal timing

> **Everything on this page and on the Simulation screen is an ESTIMATE.** It comes from a simplified textbook model,
> it is **not calibrated against real traffic**, and the arrival rates are **assumptions** typed in by a person.
> The arrival rates are assumptions. The one exception is the optional **video count** below.

## Vehicle count from a demo video

`ml/vehicle_counting.ipynb` (run in Google Colab) uses a pre-trained YOLOv8s model with ByteTrack to count vehicles that cross a line. The result is in `frontend/src/data/vehicle_counts.json`: 27 vehicles (24 cars, 2 trucks, 1 bus) in 44.2 s. **Fill from video count** divides it by the number of lanes (3), because the model's road is one lane, giving 0.20 vehicles per second for the main road.

Limits: the clip is from [Pexels](https://www.pexels.com/video/a-city-street-with-cars-and-buses-on-it-18437773/) (video by Enrique B), not Kolkata. It was filmed at a signal, so it measures the flow through the line while queued vehicles start, not true arrivals. 44 seconds is a very small sample. Auto-rickshaws are not a class in the pre-trained model. The cross road rate is still an assumption. Ultralytics YOLO is licensed under AGPL-3.0.

## What it answers

"If the main road gets more (or less) green time at one junction, how long do vehicles wait on average, on each road and in total?"
Open the **Simulation** tab, move the slider **Main road green time**, and compare the **Current plan** with **With your change**.
The code is in `backend/app/simulation.py` (pure arithmetic, no database) and the endpoint `POST /simulate`.

## The model in plain words

Two roads, the **main road** and the **cross road**, share one signal. Their greens take turns, and one full round of the lights is the **cycle**.
Part of every cycle is **lost time**: nobody really moves while the lights change and the junction clears.
The rest is green, and it is split between the two roads. This is the classic model of F. V. Webster (1958, "Traffic Signal Settings").

| Name | Default | Meaning |
|---|---|---|
| `cycle_s` | 90 s | one full round of the lights |
| `lost_s` | 10 s | seconds of every cycle in which nobody moves |
| `main_green_s` | (you choose) | green seconds of the main road |
| `cross_green_s` | cycle - lost - main green | green seconds of the cross road |
| `main_rate`, `cross_rate` | 0.12 and 0.10 vehicles per second | how many vehicles arrive on each road. **Assumptions.** |
| `saturation_flow` | 0.5 vehicles per second | how many vehicles leave per second of green while a queue is moving (about one every 2 seconds). A textbook value, **not measured here** |

For each road, with green `g` and arrival rate `q`:

| Term | Formula | In one line |
|---|---|---|
| lambda | `g / cycle_s` | the share of the cycle that is green for this road |
| capacity | `saturation_flow × lambda` | how many vehicles per second this road can pass, on average |
| X (degree of saturation) | `q / capacity` | demand compared with capacity: 1 means they are equal |
| X_used | `min(X, 0.97)` | X, but never above 0.97, so the formulas never divide by zero |
| d1 (uniform delay) | `cycle_s × (1 − lambda)² / (2 × (1 − lambda × X_used))` | the wait if vehicles came at perfectly even spacing: mostly standing through the red |
| d2 (random delay) | `X_used² / (2 × q × (1 − X_used))` | the extra wait because real vehicles arrive in bunches; it grows steeply as X nears 1 |
| average wait | `d1 + d2` | the average wait of a vehicle on this road, in seconds |
| oversaturated | `X ≥ 1` | more vehicles come than can leave: the queue keeps growing |

The **weighted average** counts each road by its vehicles: `(main_rate × wait_main + cross_rate × wait_cross) / (main_rate + cross_rate)`.

## Worked example with the defaults (main green 30 s)

Cycle 90 s, lost time 10 s, main green 30 s, so the cross road gets `90 − 10 − 30 = 50 s`.

**Main road** (q = 0.12): lambda = 30 / 90 = 0.333. Capacity = 0.5 × 0.333 = 0.167 vehicles per second. X = 0.12 / 0.167 = 0.72.
d1 = 90 × (1 − 0.333)² / (2 × (1 − 0.333 × 0.72)) = 40 / 1.52 = 26.3 s. d2 = 0.72² / (2 × 0.12 × 0.28) = 7.7 s. Average wait = **34.0 s**.

**Cross road** (q = 0.10): lambda = 50 / 90 = 0.556. Capacity = 0.278. X = 0.36. d1 = 11.1 s, d2 = 1.0 s. Average wait = **12.1 s**.

**Weighted average** = (0.12 × 34.0 + 0.10 × 12.1) / 0.22 = **24.1 s**.

The same inputs with other main greens (all values are estimates):

| Main green | Main road | Cross road | Weighted average | Note |
|---|---|---|---|---|
| 20 s | oversaturated (X = 1.08) | 6.9 s | shown as 120+ s | demand is above capacity on the main road |
| 30 s (the current plan) | 34.0 s | 12.1 s | 24.1 s | |
| 44 s (the suggestion) | 17.4 s | 22.8 s | 19.9 s | lowest weighted average |
| 45 s | 16.7 s | 23.7 s | 19.9 s | 4.2 s shorter than the current plan |
| 60 s | 7.4 s | 74.5 s (X = 0.90) | 37.9 s | the cross road pays for it |

The main road gains and the cross road loses, and the best balance is in the middle. That is the whole point of the screen.

## Reading the screen

- **Current plan** is the plan in use now (main green 30 s). **With your change** is the slider's value. **Difference** is new minus current, written as "4.2 s shorter" or "6.0 s longer".
- The **bars** show the same numbers for the main road, the cross road and the weighted average. They stop at 120 s, and the value is also written beside each bar. A road with X of 1 or more is written **"120+ s"**, because its wait keeps growing and the number is only a floor.
- **Suggested main green** tries every whole-second main green (the cross road keeps at least 10 s) and takes the lowest weighted average. The button moves the slider.
  A plan with an oversaturated road is chosen only if every plan has one. Otherwise a road with very few vehicles could be starved, because it hardly counts in the weighted average.
  The suggestion minimises the average wait. It does not look at fairness, safety, pedestrians or the length of the red.
- **Advanced** holds the arrival rates, the cycle and the lost time, and three presets (Off-peak 0.06 and 0.05, Normal 0.12 and 0.10, Rush hour 0.15 and 0.12 vehicles per second).
  The presets only set the two arrival rates, and they are **assumptions for trying things out, not counts**.

## Why it is only an estimate

- The arrival rates are typed in or taken from a preset. Nothing was measured.
- The saturation flow (0.5) is a textbook value, not measured at any junction in Kolkata.
- The model has one junction with two phases and fixed signal times, and vehicles arrive at random at a steady rate.
  It leaves out turning vehicles, pedestrians, buses and trucks, lane changes, queues that block the junction, nearby signals and any change in traffic during the hour.
- The model has never been compared with real waiting times, so how close it is to reality is **unknown**.
- When a road is oversaturated, the formulas are used outside the range they were made for. The number is only a floor.
- Waits are averages. A single vehicle waits less or more.

## The endpoint

`POST /simulate` needs no database. Example:

```
Invoke-RestMethod -Method Post -Uri http://localhost:8000/simulate -ContentType 'application/json' -Body '{"main_green_s": 45}'
```

Only `main_green_s` is required (10 to 80). The others have defaults: `current_main_green_s` 30 (10 to 80), `cycle_s` 90 (40 to 180), `lost_s` 10 (0 to 30),
`main_rate` 0.12 and `cross_rate` 0.10 (0.01 to 1.0 vehicles per second), `saturation_flow` 0.5 (0.1 to 1.0). Both roads must keep at least 10 s of green.
The check is strict: numbers must be numbers (not text), seconds are whole numbers, unknown fields are refused, and anything wrong is a **422** that says which input, never a 500.

The answer has `estimate: true`, an `estimate_note`, the `inputs` as they were used, `current` and `new` (for each: `main_wait_s`, `cross_wait_s`, `weighted_average_wait_s`,
`main_degree_of_saturation`, `cross_degree_of_saturation`, the oversaturated flags), `difference` (new minus current, negative is better),
`recommended_main_green_s` with its `recommended_weighted_average_wait_s`, and an `assumptions` list.
The code has a TODO: once login exists, only operators and admins may run simulations. Today anyone who can reach the API can.

## How real counts and calibration could come later

1. **Counts instead of typed rates.** A vehicle-counting module (for example from camera images) would count vehicles per road in short periods.
   Those counts, divided by the time, would replace the typed arrival rates, so the simulation could start from the traffic of the last quarter of an hour.
2. **Measure the saturation flow and the lost time** at the junction (how fast a queue really discharges during green, and how much time is lost at each change) instead of using textbook values.
3. **Compare with reality.** Measure real waiting times (travel-time surveys or signal logs) for a few plans and compare them with the model's estimates.
   Only after that can anyone say how close the model is, and adjust it.
4. **Then widen it:** more phases, turning lanes, pedestrians, several junctions, and a model of arrivals that changes over the day.

Until step 3 is done, every result must stay labelled as an estimate with assumed inputs.