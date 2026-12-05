"""The operator report's shape, built per run (M5, ADR-0009).

Rule of thumb used here: whatever CAN be written as grammar goes into the schema, because then
the model cannot even type a violation. What cannot (does this event really show that? is this
number really in the facts?) goes to the checker (report_check.py).

Per road the grammar already guarantees:
  - status is exactly the label the rover's rules decided   ("const")
  - every cited id is an event about THAT road               ("enum" of its event ids)
  - clear/blocked cites at least one event                   ("minItems": 1)
"""
from typing import Dict

WHY_MAX = 220
SUMMARY_MAX = 300
MAX_CITES = 4


def route_schema(label: str, ids) -> Dict:
    ids = list(ids)
    need = 1 if label in ('clear', 'blocked') and ids else 0
    evidence = ({'type': 'array', 'items': {'enum': ids}, 'minItems': need,
                 'maxItems': min(MAX_CITES, len(ids))}
                if ids else {'type': 'array', 'maxItems': 0})
    return {
        'type': 'object', 'additionalProperties': False,
        'required': ['status', 'evidence', 'why'],
        # Order is the order the model writes: status (given), then pick facts, then explain
        # from them. M4 lesson: field order changes what a small model does.
        'properties': {
            'status': {'const': label},
            'evidence': evidence,
            'why': {'type': 'string', 'minLength': 10, 'maxLength': WHY_MAX},
        },
    }


def build_schema(facts: Dict) -> Dict:
    routes = facts['routes']
    return {
        'type': 'object', 'additionalProperties': False,
        'required': ['routes', 'summary'],
        'properties': {
            'routes': {
                'type': 'object', 'additionalProperties': False, 'required': list(routes),
                'properties': {r: route_schema(facts['labels'][r]['label'],
                                               facts['route_events'][r]) for r in routes},
            },
            'summary': {'type': 'string', 'minLength': 10, 'maxLength': SUMMARY_MAX},
        },
    }
