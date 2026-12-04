"""Road layout the ROVER may know (public map of the facility).

No debris, no ground truth here: only where the roads are.
Frame: Gazebo world frame, metres (see worlds/facility_base.sdf).
"""
import math

S = (-4.0, 0.0)                    # rover start
J = (0.0, 0.0)                     # junction
P = (14.0, 0.0)                    # pump station
CENTRE_Y = {'route_a': 4.2, 'route_b': -4.2}
CORRIDOR_LEG = 2                   # index of the segment entry -> exit (inside the corridor)
ROVER_Z = 0.15                     # body centre height


def route_points(route: str):
    """S -> J -> corridor entry -> corridor exit -> P."""
    y = CENTRE_Y[route]
    return [S, J, (1.0, y), (13.0, y), P]


def path_length(points) -> float:
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def pose_along(points, s: float):
    """(x, y, yaw, segment_index) after travelling s metres along the polyline.

    s beyond the end clamps to the last point.
    """
    s = max(s, 0.0)
    for i, (a, b) in enumerate(zip(points, points[1:])):
        length = math.dist(a, b)
        yaw = math.atan2(b[1] - a[1], b[0] - a[0])
        if s <= length or i == len(points) - 2:
            f = min(s / length, 1.0)
            return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), yaw, i)
        s -= length
