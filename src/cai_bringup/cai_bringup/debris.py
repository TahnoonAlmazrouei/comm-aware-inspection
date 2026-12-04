"""Seeded debris placement for the facility world (M1, Piece 2).

The tests in test/test_debris.py are the spec.

Only the scenario generator calls this. Its output becomes ground_truth.json,
which only the evaluator reads. A robot node importing this module is a bug.
"""

import random

# Corridor geometry, copied from the comment in worlds/facility_base.sdf.
# Free space between the building face and the outer wall's inner face:
#   route_a: y in [2.5, 5.9]    route_b: y in [-5.9, -2.5]
CORRIDOR_CENTRE_Y = {'route_a': 4.2, 'route_b': -4.2}
CORRIDOR_WIDTH = 3.4              # m; a barrier this long closes the corridor
DEBRIS_X_RANGE = (3.0, 11.0)      # m; debris stays clear of J's and P's open areas
BARRIER_SIZE = [0.4, CORRIDOR_WIDTH, 0.6]   # [x, y, z] in metres
P_BLOCKED = 0.5                   # each route is blocked independently
ROUTES = ('route_a', 'route_b')   # fixed order: draw route_a first, then route_b


def place_debris(seed: int) -> dict:
    """Return the debris layout for one seed.

    Shape of the result (the tests check every part of it):

        {
          'seed': 7,
          'routes': {
            'route_a': {'blocked': True,
                        'debris': [{'x': 6.37, 'y': 4.2, 'yaw': 0.0,
                                    'size': [0.4, 3.4, 0.6]}]},
            'route_b': {'blocked': False, 'debris': []},
          },
        }

    Rules:
      - Use a private random.Random(seed), never the global random module.
      - For each route in ROUTES order: blocked with probability P_BLOCKED.
      - A blocked route gets exactly one barrier at x drawn uniformly from
        DEBRIS_X_RANGE, y = the corridor centre, yaw 0.0, size BARRIER_SIZE.
      - Round every float to 2 decimals, so the JSON is byte-identical.
    """
    # Private generator: nothing else in the process can shift our draws,
    # and we never touch the global random state.
    rng = random.Random(seed)
    routes = {}
    for route in ROUTES:                       # fixed order => fixed draw order
        blocked = rng.random() < P_BLOCKED
        debris = []
        if blocked:
            debris.append({
                'x': round(rng.uniform(*DEBRIS_X_RANGE), 2),
                'y': CORRIDOR_CENTRE_Y[route],
                'yaw': 0.0,
                'size': list(BARRIER_SIZE),    # a copy, never the shared constant
            })
        routes[route] = {'blocked': blocked, 'debris': debris}
    return {'seed': seed, 'routes': routes}
