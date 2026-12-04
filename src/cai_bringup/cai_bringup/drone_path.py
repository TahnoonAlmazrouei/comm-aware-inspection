"""Scripted drone path as a pure function of SIM time (ADR-0002).

Same sim time -> same pose, regardless of when the node started or how fast
the computer is. That keeps report capture times repeatable across runs.
"""
import math

ALTITUDE = 8.0     # m; with hfov 1.2 rad the image is ~11 m wide on the ground
SPEED = 1.5        # m/s
# Closed loop: along route_a eastwards, cross over P, along route_b westwards.
WAYPOINTS = [(-2.0, 4.2), (13.0, 4.2), (13.0, -4.2), (-2.0, -4.2)]


def _segments(waypoints):
    pts = list(waypoints) + [waypoints[0]]
    return [(a, b, math.dist(a, b)) for a, b in zip(pts, pts[1:])]


def loop_length(waypoints=WAYPOINTS) -> float:
    return sum(length for _, _, length in _segments(waypoints))


def pose_at(t: float, waypoints=WAYPOINTS, speed=SPEED, altitude=ALTITUDE):
    """(x, y, z) of the drone at sim time t seconds."""
    s = (max(t, 0.0) * speed) % loop_length(waypoints)
    for (ax, ay), (bx, by), length in _segments(waypoints):
        if s <= length:
            f = s / length
            return (ax + f * (bx - ax), ay + f * (by - ay), altitude)
        s -= length
    ax, ay = waypoints[0]
    return (ax, ay, altitude)
