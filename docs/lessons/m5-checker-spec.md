# M5 spec: your piece, the checker (`cai_operator/report_check.py`)

## Why this piece matters
An LLM writes fluent text whether it is true or not. In a report an operator will act on, one
invented sentence ("route_b clear, confirmed by the drone") can send a crew down a blocked road.
Teams that ship LLM agents spend their care on the **guard**: code that checks every claim
against the record before a person sees it. The model can be swapped; the guard stays.

Everyday comparison: a supervisor signing a junior inspector's write-up. They don't rewrite it;
they check that every claim points at a photo in the folder, and that the photo shows what the
sentence says.

Two layers, like M4:
1. **Grammar** (`report_schema.py`, done): status is fixed to the rules' label, cited ids can
   only be events about that road, clear/blocked must cite something. The model cannot type
   these mistakes.
2. **Checker** (yours): the things grammar cannot express, because they depend on what an
   event *means* or on numbers in free text. Also re-checks layer 1 (answers may come from a
   cache, another server, or the template).

## The function
```python
check_report(report: dict, facts: dict) -> list[str]      # [] = passes
```
Each problem is one string: `'<rule> <where>: <what>'`, where is a road name or `summary`.
Report **every** problem, not the first (the repair prompt sends them all back to the LLM).
Do not modify `report` or `facts`.

## The rules
| Rule | Check | Example problem |
|---|---|---|
| R1 | every road in `facts['routes']` is in `report['routes']`, and no other road | `R1 route_b: missing` |
| R2 | `status` equals `facts['labels'][road]['label']` | `R2 route_b: status unresolved, rules decided clear` |
| R3 | every cited id is in `facts['events']` and its `route_id` is this road | `R3 route_a: cites e3, which is not an event about route_a` |
| R4 | clear/blocked: at least one cited (valid) event **supports** it (below) | `R4 route_a: blocked but no cited event supports it` |
| R5 | every number in the road's `why` appears in the text of a cited event or in `facts['mission']['text']` | `R5 route_a: number 3.2 is not in the cited events` |
| R6 | every number in `summary` appears in the mission text or in any event's text | `R6 summary: number 12 is not in the facts` |

**Supports** (R4), using the event's `raw` dict (the original trace event):
- `event == 'rover_confirmed'` and `raw['status']` equals the road's status; or
- `event == 'report_received'` and `raw['outcome'] == 'stored'` and `raw['observation']` says
  the same status (`OBS_CLEAR` for clear, `OBS_BLOCKED` for blocked) and
  `raw['confidence'] >= CONFIRM_CONFIDENCE` (0.9).
- Nothing else. In particular a drone `capture` does not support: it is what the drone saw, not
  what the rover received (the message may have been dropped: look at e17 in the rover_rover
  fixture).
- `unresolved` needs no support.

**Numbers** (R5, R6): use `numbers_in(text)` from `facts.py`; it already skips ids such as
`drone_1/5`, `rover_1` and `e12`. Compare by value: `float('0.90') == float('0.9')`. Rounding is a
problem on purpose: "confidence 0.9" for 0.897 would hide that it is below the threshold.

## Design questions (one line each in the module docstring)
| Question | Why it matters |
|---|---|
| Should a citation that fails R3 still count towards R4? | If yes, a wrong citation could "support" a label. The tests expect no. |
| Should R5 allow numbers from the mission line? | The deadline is useful context in a why. The tests expect yes. |
| What does your checker NOT catch? Give one example sentence that passes R1-R6 but is false. | This is the explain-back for M5, and it goes in the ADR's consequences. |

## Tests
```bash
cd ~/cai_ws/src/cai_operator && PYTHONPATH=.:../cai_rover python3 -m pytest -q test/test_report_check.py
```
26 tests, all failing until you write it. Start with R1-R3 (structure), then R4, then R5/R6.
About 40 lines. You can print a fixture's events to see the texts:
```bash
cd ~/cai_ws/src/cai_operator && PYTHONPATH=.:../cai_rover python3 -c "
import json; from cai_operator.facts import build_facts
f = build_facts(json.load(open('test/data/run_rover_rover.json')))
print(f['mission']['text']); [print(i, e['route_id'], e['text']) for i, e in f['events'].items()]"
```
