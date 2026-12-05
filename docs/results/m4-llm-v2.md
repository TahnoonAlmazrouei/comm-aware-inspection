### Mission variant `finish_the_job` (deadline 106.6 s, inspect after P: True)

Results: **simulated (fast loop, synthetic observations, robot motion scripted)**. Link values are assumed stress settings (ADR-0006). 200 held-out seeds per cell, 400 route labels per cell. "First choice right": runs where exactly one route was blocked and the rover drove the clear one first.

| Link | Method | Correct | Incorrect | Unresolved | Requests (replied in time) | First choice right | Bytes/run (requests) | Mission time (s) | Reached P | Seeds better/same/worse than compact |
|---|---|---|---|---|---|---|---|---|---|---|
| good | compact_only | 355/400 | 1 | 44 | 0 (0) | 93/105 | 700 (0) | 74.6 | 149/200 | — |
| good | fixed_threshold | 354/400 | 1 | 45 | 78 (78) | 96/105 | 798 (98) | 74.7 | 149/200 | 1/197/2 |
| good | value_of_evidence | 354/400 | 1 | 45 | 81 (81) | 99/105 | 801 (101) | 74.3 | 149/200 | 2/195/3 |
| good | always_request | 354/400 | 2 | 44 | 200 (200) | 102/105 | 950 (250) | 74.2 | 151/200 | 3/193/4 |
| good | llm | 355/400 | 2 | 43 | 191 (191) | 102/105 | 939 (239) | 74.2 | 151/200 | 3/194/3 |
| degraded | compact_only | 352/400 | 1 | 47 | 0 (0) | 90/105 | 618 (0) | 75.3 | 145/200 | — |
| degraded | fixed_threshold | 352/400 | 1 | 47 | 101 (76) | 94/105 | 726 (108) | 75.7 | 145/200 | 1/198/1 |
| degraded | value_of_evidence | 353/400 | 1 | 46 | 45 (36) | 93/105 | 670 (52) | 75.1 | 146/200 | 1/199/0 |
| degraded | always_request | 352/400 | 2 | 46 | 200 (144) | 96/105 | 820 (202) | 76.2 | 146/200 | 1/198/1 |
| degraded | llm | 352/400 | 2 | 46 | 193 (139) | 96/105 | 814 (195) | 76.1 | 146/200 | 1/198/1 |
| blackout | compact_only | 351/400 | 1 | 48 | 0 (0) | 90/105 | 437 (0) | 75.3 | 145/200 | — |
| blackout | fixed_threshold | 349/400 | 1 | 50 | 101 (0) | 90/105 | 437 (0) | 76.7 | 143/200 | 0/198/2 |
| blackout | value_of_evidence | 350/400 | 1 | 49 | 45 (0) | 90/105 | 437 (0) | 75.9 | 144/200 | 0/199/1 |
| blackout | always_request | 349/400 | 1 | 50 | 200 (0) | 90/105 | 437 (0) | 78.1 | 143/200 | 0/198/2 |
| blackout | llm | 349/400 | 1 | 50 | 193 (0) | 90/105 | 437 (0) | 78.1 | 143/200 | 0/198/2 |

#### LLM arm health

Model `tiiuae/Falcon-H1-7B-Instruct-GGUF:Q4_K_M`, prompt `m4-v2`, served by llama-server.

Latency is wall-clock time of one answer on this machine (measured), for answers computed in this run or earlier runs (cache). It is NOT added to mission time.

| Variant | Link | Decisions | LLM answer used | Fallbacks | Median latency (s) | Max latency (s) |
|---|---|---|---|---|---|---|
| finish_the_job | good | 200 | 200 | 0 | 3.016 | 5.336 |
| finish_the_job | degraded | 200 | 200 | 0 | 3.3 | 5.626 |
| finish_the_job | blackout | 200 | 200 | 0 | 3.3 | 5.626 |

### Mission variant `original` (deadline 120.0 s, inspect after P: False)

Results: **simulated (fast loop, synthetic observations, robot motion scripted)**. Link values are assumed stress settings (ADR-0006). 200 held-out seeds per cell, 400 route labels per cell. "First choice right": runs where exactly one route was blocked and the rover drove the clear one first.

| Link | Method | Correct | Incorrect | Unresolved | Requests (replied in time) | First choice right | Bytes/run (requests) | Mission time (s) | Reached P | Seeds better/same/worse than compact |
|---|---|---|---|---|---|---|---|---|---|---|
| good | compact_only | 282/400 | 3 | 115 | 0 (0) | 93/105 | 800 (0) | 74.7 | 154/200 | — |
| good | fixed_threshold | 279/400 | 3 | 118 | 78 (78) | 96/105 | 898 (98) | 74.8 | 154/200 | 1/195/4 |
| good | value_of_evidence | 275/400 | 3 | 122 | 81 (81) | 99/105 | 901 (101) | 74.4 | 154/200 | 2/189/9 |
| good | always_request | 275/400 | 3 | 122 | 200 (200) | 102/105 | 1050 (250) | 74.4 | 153/200 | 6/181/13 |
| good | llm | 275/400 | 3 | 122 | 191 (191) | 102/105 | 1039 (239) | 74.3 | 153/200 | 6/181/13 |
| degraded | compact_only | 285/400 | 3 | 112 | 0 (0) | 90/105 | 709 (0) | 75.6 | 154/200 | — |
| degraded | fixed_threshold | 280/400 | 4 | 116 | 101 (76) | 94/105 | 817 (108) | 76.0 | 153/200 | 0/195/5 |
| degraded | value_of_evidence | 280/400 | 4 | 116 | 45 (36) | 93/105 | 761 (52) | 75.4 | 153/200 | 0/195/5 |
| degraded | always_request | 278/400 | 4 | 118 | 200 (144) | 96/105 | 911 (202) | 76.5 | 153/200 | 1/191/8 |
| degraded | llm | 278/400 | 4 | 118 | 193 (139) | 96/105 | 904 (195) | 76.5 | 153/200 | 1/191/8 |
| blackout | compact_only | 284/400 | 4 | 112 | 0 (0) | 90/105 | 529 (0) | 75.6 | 154/200 | — |
| blackout | fixed_threshold | 283/400 | 5 | 112 | 101 (0) | 90/105 | 529 (0) | 77.1 | 153/200 | 0/199/1 |
| blackout | value_of_evidence | 283/400 | 5 | 112 | 45 (0) | 90/105 | 529 (0) | 76.2 | 153/200 | 0/199/1 |
| blackout | always_request | 283/400 | 5 | 112 | 200 (0) | 90/105 | 529 (0) | 78.6 | 153/200 | 0/199/1 |
| blackout | llm | 283/400 | 5 | 112 | 193 (0) | 90/105 | 529 (0) | 78.5 | 153/200 | 0/199/1 |

#### LLM arm health

Model `tiiuae/Falcon-H1-7B-Instruct-GGUF:Q4_K_M`, prompt `m4-v2`, served by llama-server.

Latency is wall-clock time of one answer on this machine (measured), for answers computed in this run or earlier runs (cache). It is NOT added to mission time.

| Variant | Link | Decisions | LLM answer used | Fallbacks | Median latency (s) | Max latency (s) |
|---|---|---|---|---|---|---|
| original | good | 200 | 200 | 0 | 3.016 | 5.336 |
| original | degraded | 200 | 200 | 0 | 3.3 | 5.626 |
| original | blackout | 200 | 200 | 0 | 3.3 | 5.626 |

