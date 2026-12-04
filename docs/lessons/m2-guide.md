# M2 guide: the unreliable link and the rover's notebook

Read this once before coding. It explains what M2 is for, the tools, and every file you touch.

## 1. What M2 is for (the big picture)

The research question is "does asking for evidence at the right moment help when the radio is bad?"
To answer it we need two things:

1. **A bad radio we control.** Real radios lose, delay, repeat and reorder messages. We fake this with
   a "post office" node (the **relay**) that sits between drone and rover and mistreats messages on
   purpose, the same way every time for the same seed. That way every method faces identical bad luck.
2. **A notebook for the rover.** Because the radio repeats and reorders messages, the rover must not
   believe everything it hears. The **evidence store** keeps one trusted line per route and has rules
   for which message wins.

```
drone ──RouteReport──► [ relay: delay / drop / duplicate / blackout ] ──► rover ──► evidence store
                         (FaultModel decides each message's fate)               (one line per route)
```

## 2. Tools

| Term | What it is | Everyday comparison |
|---|---|---|
| **colcon** | The ROS 2 build tool. It finds every package under `src/`, builds them in the right order, and puts the results in `build/` (temporary work) and `install/` (finished, runnable) | A kitchen manager who cooks all recipes in the right order |
| `colcon build --packages-select X` | Build only package X (faster) | Cook only one dish |
| `colcon test --packages-select X` | Run X's tests | Taste that dish |
| `colcon test-result --verbose` | Print which tests passed or failed | Read the tasting notes |
| `source install/setup.bash` | Tells this terminal where the built packages are, so `ros2 run` finds them. Needed once per new terminal after a build | Putting the menu on the table |
| **CMakeLists.txt** | Build recipe for a package: what to compile, what to install, which tests exist | The recipe card |
| **package.xml** | The package's ID card: name, dependencies | The ingredient list |
| **gtest** | Google's C++ test framework. `TEST(Group, Name) { ... }` is one test; `EXPECT_EQ(a, b)` checks a == b | An exam with marked answers |
| **pytest** | The same idea for Python | — |
| **DISABLED_** | A gtest prefix that skips a test. We use it to park tests you have not reached yet | Exam questions you have not unlocked |

## 3. C++ in 10 lines (Python next to it)

| Python | C++ | Note |
|---|---|---|
| indentation makes a block | `{ ... }` makes a block | spaces do not matter in C++ |
| line ends | `;` ends a statement | forgetting it is the #1 compile error |
| `x += 1` | `++x;` | same meaning |
| `return []` | `return {};` | empty list (here: `std::vector<double>`) |
| `self.stats.dropped` | `stats_.messages_dropped` | trailing `_` = "belongs to this object" (our style) |
| `def f(t: float) -> list:` | `std::vector<double> f(double t)` | type comes first |
| `random.Random(seed)` | `std::mt19937_64 rng_(seed)` | a seeded random generator |
| `random.random() < p` | `std::bernoulli_distribution(p)(rng_)` | "true with probability p" |
| `random.uniform(0, j)` | `std::uniform_real_distribution<double>(0.0, j)(rng_)` | a number in [0, j] |

## 4. Files in `src/cai_link_relay/` (the relay)

### `include/cai_link_relay/fault_model.hpp` (the header: the "menu")
- **What it is:** declares what exists, without the code. Other files `#include` it to use FaultModel.
- **What it has:**
  - `Blackout {start_s, end_s}`: a time window where the link is dead.
  - `LinkProfile`: the knobs of one link (delay, jitter, drop chance, duplicate chance, bandwidth,
    blackouts, seed).
  - `LinkStats`: counters (sent, dropped, duplicated, bytes) for the bytes metric.
  - `class FaultModel`: one function that matters, `schedule(send_time_s, bytes)`, which returns the
    list of times the message will arrive. Empty = lost, one = normal, two = duplicated.
- **You do not change this file** (unless you need a helper).

### `src/fault_model.cpp` (the code: **your piece**)
- **What it is:** the body of `schedule()`.
- **The logic, in order** (one test per step):

| Step | Rule | Why this order |
|---|---|---|
| 1 Blackout | sent inside `[start, end)` → lost | Checked first: nothing else matters if the radio is dead |
| 2 Drop | lost with probability `drop_prob` | Random loss; must use `rng_` so the same seed gives the same losses |
| 3 Bandwidth | sending takes `bytes * 8 / bandwidth_bps` seconds, and the link sends one message at a time, so a message starts at the later of "now" and `link_free_at_s_` | Like one checkout lane: you wait for the person in front |
| 4 Jitter | each delivered copy gets an extra random delay in `[0, jitter_s]` | Makes messages arrive out of order, the case the evidence store must survive |
| 5 Duplicate | with probability `duplicate_prob`, add a second arrival time | Retries on real radios cause repeats |
| 6 Stats | count every case | These counts become the "bytes" column in the results table |

- **The one rule:** same profile + same seed + same inputs → same output. Never use `rand()` or the clock.

### `test/test_fault_model.cpp` (the spec)
- 3 tests pass already (ideal link, base delay, invalid profiles).
- 6 tests start with `DISABLED_`. Each one describes one step in the table above. Workflow for each:
  remove `DISABLED_` → build → see it fail → write the rule → see it pass → commit.
- Never change a test to make it pass.

### `src/relay_node.cpp` (the post office; I maintain it)
- **What it is:** the ROS 2 node. It listens on `in_topic`, asks FaultModel when to deliver, keeps
  messages in a queue sorted by delivery time, and every 5 ms (sim time) publishes those that are due.
- **Why it is generic:** it relays raw bytes, so one program carries RouteReport, EvidenceRequest and
  EvidenceReply, and it measures the exact size of each message.
- **Why sim time:** if Gazebo pauses, sim time stops, so queued messages wait too. Results do not depend
  on how fast your laptop is.

### `config/link_good.yaml`, `link_degraded.yaml`, `link_blackout.yaml`
- Parameter files: the knob values for each link condition. Placeholders now; I will give each value a
  source next and add `link:=good|degraded|blackout` to the launch.

### `CMakeLists.txt`
- Builds `fault_model` as a small library (no ROS), the `link_relay_node` program, and the test program
  `test_fault_model`. The test binary lands in `build/cai_link_relay/test_fault_model`.

## 5. Files in `src/cai_rover/` (the notebook; I wrote it)

### `cai_rover/evidence_store.py`
- **What it is:** plain Python, no ROS, so the M3 fast loop and the ROS node use the same code.
- **What it has:** `Evidence` (one report as received), `EvidenceStore` with `offer()` (try to add a
  report) and `current(route)` (what do I believe now?).
- **The logic of `offer()`** (ADR-0004, in this order):
  1. Seen this `report_id` before? → ignore (`DUPLICATE`). Stops "inspect twice because of a repeat".
  2. Note a sequence gap (e.g. got 1 then 4) → logged only.
  3. Already too old when it arrived? → ignore (`STALE`).
  4. Is there fresh evidence for this route that was captured later (or same time, more confident)?
     → keep the old one (`NOT_NEWER`). Stops "an old reply overwrites newer evidence".
  5. Otherwise → it becomes the route's evidence (`STORED`). A reply after its deadline is flagged
     `late` but still stored if fresh.
- **`current(route)`:** returns the evidence, or `None` if missing or expired. `None` means the route is
  **unresolved** in the final report.
- **Validity window:** how long each observation type stays believable (e.g. "clear" for 60 s). Set in
  M3 as configuration.

### `test/test_evidence_store.py` (14 tests, one per rule) and `test/test_no_ground_truth_access.py`
- The second test fails if rover code ever mentions ground truth, because robots must learn about
  debris only from messages and sensors.

### `CMakeLists.txt`, `package.xml`
- Same pattern as `cai_bringup`: installs the Python package and registers the pytest tests.

## 6. Also in the M2 bundle
- `docs/decisions/0004-...md`: ADR-0004 now **Accepted**, with your choice (late fresh replies kept).
- `docs/decisions/README.md`: table updated.
- `.github/workflows/ci.yml`: CI also builds and tests `cai_rover`.
- `src/cai_interfaces/msg/RouteReport.msg`: comment changed from "Proposed" to "Accepted" only.
