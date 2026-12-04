"""End-to-end fault tests through the real relay executable, on simulation time.

The test itself plays "Gazebo": it publishes /clock, so it controls time exactly. It starts three
relays from the installed `link_relay_node` (the same entry point `ros2 launch` uses), sends one
RouteReport every 0.1 s of sim time through each, and checks what comes out:

  ideal     -> every report arrives exactly once
  faulty    -> some reports are lost and some arrive twice (drop 0.2, duplicate 0.2)
  blackout  -> nothing sent inside [10, 20) s arrives; everything else does
  held      -> with base delay 2 s, a report does not arrive while the clock is paused

Run: colcon test --packages-select cai_link_relay && colcon test-result --verbose
"""
import time
import unittest

import launch
import launch_ros.actions
import launch_testing.actions
import pytest
import rclpy
from builtin_interfaces.msg import Time
from cai_interfaces.msg import RouteReport
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rosgraph_msgs.msg import Clock

MSG_TYPE = 'cai_interfaces/msg/RouteReport'
RELAYS = {
    'ideal': {},
    'faulty': {'drop_prob': 0.2, 'duplicate_prob': 0.2, 'jitter_s': 0.3, 'seed': 1},
    'blackout': {'blackout_starts_s': [10.0], 'blackout_ends_s': [20.0]},
    'held': {'base_delay_s': 2.0},
}
STEP_S = 0.1
N_STEPS = 300  # 30 s of sim time


def relay_node(name, extra):
    params = {'in_topic': f'/e2e/{name}/in', 'out_topic': f'/e2e/{name}/out',
              'msg_type': MSG_TYPE, 'use_sim_time': True}
    params.update(extra)
    return launch_ros.actions.Node(package='cai_link_relay', executable='link_relay_node',
                                   name=f'relay_{name}', parameters=[params], output='screen')


@pytest.mark.launch_test
def generate_test_description():
    nodes = [relay_node(name, extra) for name, extra in RELAYS.items()]
    return launch.LaunchDescription(nodes + [launch_testing.actions.ReadyToTest()])


def stamp(t_s):
    sec = int(t_s)
    return Time(sec=sec, nanosec=int(round((t_s - sec) * 1e9)))


class TestRelayEndToEnd(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        rclpy.init()
        cls.node = rclpy.create_node('relay_e2e_probe')
        qos = QoSProfile(depth=1000, reliability=ReliabilityPolicy.RELIABLE)
        cls.clock_pub = cls.node.create_publisher(Clock, '/clock', 10)
        cls.pubs = {n: cls.node.create_publisher(RouteReport, f'/e2e/{n}/in', qos) for n in RELAYS}
        cls.received = {n: [] for n in RELAYS}
        cls.subs = [
            cls.node.create_subscription(
                RouteReport, f'/e2e/{n}/out',
                lambda msg, n=n: cls.received[n].append(msg.sequence), qos)
            for n in RELAYS]
        cls.sim_t = 0.0
        cls._wait_for_relays()

    @classmethod
    def tearDownClass(cls):
        cls.node.destroy_node()
        rclpy.shutdown()

    @classmethod
    def _wait_for_relays(cls, timeout_s=20.0):
        end = time.monotonic() + timeout_s
        while time.monotonic() < end:
            cls._set_clock(0.0)
            ready = all(cls.pubs[n].get_subscription_count() >= 1 for n in RELAYS)
            ready = ready and all(s.get_publisher_count() >= 1 for s in cls.subs)
            if ready:
                return
            rclpy.spin_once(cls.node, timeout_sec=0.1)
        raise AssertionError('relays did not come up')

    @classmethod
    def _set_clock(cls, t_s):
        cls.sim_t = t_s
        cls.clock_pub.publish(Clock(clock=stamp(t_s)))

    @classmethod
    def _spin(cls, wall_s):
        end = time.monotonic() + wall_s
        while time.monotonic() < end:
            rclpy.spin_once(cls.node, timeout_sec=0.01)

    def _send(self, name, seq):
        msg = RouteReport(report_id=f'probe/{seq}', source='probe', sequence=seq,
                          route_id='route_a', observation=RouteReport.OBS_CLEAR, confidence=0.9)
        msg.header.stamp = stamp(self.sim_t)
        self.pubs[name].publish(msg)

    def test_1_links_behave_as_profiled(self):
        # Clock first, then the message: the relay stamps it with the latest /clock it has seen.
        for i in range(N_STEPS):
            self._set_clock(i * STEP_S)
            self._spin(0.01)
            for name in ('ideal', 'faulty', 'blackout'):
                self._send(name, i)
            self._spin(0.01)
        # Let everything due drain: jump past the last possible delivery and keep the clock ticking.
        for k in range(50):
            self._set_clock(N_STEPS * STEP_S + 5.0 + k * 0.1)
            self._spin(0.02)

        ideal = self.received['ideal']
        self.assertEqual(sorted(ideal), list(range(N_STEPS)), 'ideal link must deliver each once')

        faulty = self.received['faulty']
        unique = set(faulty)
        self.assertLess(len(unique), N_STEPS, 'faulty link must lose some reports')
        self.assertGreater(len(faulty), len(unique), 'faulty link must duplicate some reports')
        # 300 reports, drop 0.2: expect ~240 unique; a wide band keeps the test from flaking.
        self.assertTrue(180 <= len(unique) <= 290, f'unique deliveries {len(unique)}')

        got = set(self.received['blackout'])
        sent_inside = {i for i in range(N_STEPS) if 10.2 <= i * STEP_S <= 19.8}
        sent_outside = {i for i in range(N_STEPS) if i * STEP_S <= 9.8 or i * STEP_S >= 20.2}
        self.assertFalse(got & sent_inside, 'reports sent during the blackout must be lost')
        self.assertTrue(sent_outside <= got, 'reports sent outside the blackout must arrive')

    def test_2_paused_clock_holds_delayed_messages(self):
        t0 = 100.0
        self._set_clock(t0)
        self._spin(0.2)
        self._send('held', 9999)
        # Sim time frozen at t0 for 3 wall seconds: due at t0 + 2, so nothing may arrive.
        for _ in range(30):
            self._set_clock(t0)
            self._spin(0.1)
        self.assertEqual(self.received['held'], [], 'paused sim time must hold the message')
        # Advance sim time past the due time: now it arrives.
        for k in range(30):
            self._set_clock(t0 + 2.05 + k * 0.01)
            self._spin(0.05)
        self.assertEqual(self.received['held'], [9999])
