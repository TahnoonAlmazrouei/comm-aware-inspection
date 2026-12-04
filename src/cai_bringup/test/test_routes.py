import math

from cai_bringup.routes import CORRIDOR_LEG, J, P, S, path_length, pose_along, route_points


def test_routes_run_s_j_corridor_p():
    for route, sign in (('route_a', 1), ('route_b', -1)):
        pts = route_points(route)
        assert pts[0] == S and pts[1] == J and pts[-1] == P
        assert all(sign * y >= 0 for _, y in pts)


def test_pose_along_start_end_and_clamp():
    pts = route_points('route_a')
    assert pose_along(pts, 0.0)[:2] == S
    end = pose_along(pts, path_length(pts) + 5.0)
    assert math.isclose(end[0], P[0]) and math.isclose(end[1], P[1])


def test_corridor_leg_is_inside_the_corridor():
    pts = route_points('route_a')
    s_mid = sum(math.dist(a, b) for a, b in zip(pts[:3], pts[1:3])) + 5.0
    x, y, yaw, leg = pose_along(pts, s_mid)
    assert leg == CORRIDOR_LEG and math.isclose(y, 4.2) and math.isclose(yaw, 0.0)
