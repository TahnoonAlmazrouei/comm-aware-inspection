import math

from cai_bringup.drone_path import ALTITUDE, SPEED, WAYPOINTS, loop_length, pose_at


def test_starts_at_first_waypoint_at_altitude():
    assert pose_at(0.0) == (WAYPOINTS[0][0], WAYPOINTS[0][1], ALTITUDE)


def test_same_sim_time_same_pose_and_loops():
    period = loop_length() / SPEED
    assert pose_at(12.3) == pose_at(12.3)
    assert all(math.isclose(a, b, abs_tol=1e-9)
               for a, b in zip(pose_at(5.0), pose_at(5.0 + period)))


def test_flies_over_both_routes():
    period = loop_length() / SPEED
    ys = [pose_at(period * k / 100)[1] for k in range(100)]
    assert any(math.isclose(y, 4.2) for y in ys) and any(math.isclose(y, -4.2) for y in ys)
