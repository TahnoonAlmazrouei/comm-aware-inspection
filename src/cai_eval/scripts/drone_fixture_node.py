#!/usr/bin/env python3
"""Drone side of the Gazebo demo (ADR-0005): publishes synthetic RouteReports, answers requests.

World side, like the fast loop: it knows the seeded layout (it stands in for perception until M7).
Same schedule and noise as cai_eval/mission.py: captures route_a at 5 + 31.2k s, route_b at
20.6 + 31.2k s; a request gets a focused look 1 s later. Sim time only.

    /drone/route_report    (out, RouteReport)    -> relay -> /rover/route_report
    /drone/evidence_request (in, EvidenceRequest) <- relay <- /rover/evidence_request
    /drone/evidence_reply  (out, EvidenceReply)  -> relay -> /rover/evidence_reply
"""
import rclpy
from builtin_interfaces.msg import Time
from cai_interfaces.msg import EvidenceReply, EvidenceRequest, RouteReport
from rclpy.node import Node

from cai_bringup.debris import place_debris
from cai_bringup.routes import CENTRE_Y
from cai_eval.fixture import DroneFixture
from cai_eval.mission import FIRST_CAPTURE_S, PERIOD_S


def to_time(t: float) -> Time:
    sec = int(t)
    return Time(sec=sec, nanosec=int(round((t - sec) * 1e9)) % 1_000_000_000)


class DroneFixtureNode(Node):
    def __init__(self):
        super().__init__('drone_fixture')
        seed = self.declare_parameter('seed', 7).value
        self.response_s = self.declare_parameter('response_s', 1.0).value
        layout = place_debris(seed)
        self.fixture = DroneFixture(seed, {r: v['blocked'] for r, v in layout['routes'].items()})
        self.next_capture = dict(FIRST_CAPTURE_S)
        self.seq = 0
        self.reply_seq = 0
        self.answered = set()
        self.queue = []                          # (due time, request) for focused looks
        self.report_pub = self.create_publisher(RouteReport, '/drone/route_report', 10)
        self.reply_pub = self.create_publisher(EvidenceReply, '/drone/evidence_reply', 10)
        self.create_subscription(EvidenceRequest, '/drone/evidence_request', self.on_request, 10)
        self.create_timer(0.05, self.tick)

    def now(self) -> float:
        return self.get_clock().now().nanoseconds * 1e-9

    def make_report(self, t, route, obs, conf) -> RouteReport:
        self.seq += 1
        m = RouteReport()
        m.header.stamp = to_time(t)          # capture time (ADR-0004)
        m.header.frame_id = 'map'
        m.source, m.sequence = 'drone_1', self.seq
        m.report_id = f'drone_1/{self.seq}'
        m.route_id, m.observation, m.confidence = route, obs, float(conf)
        m.position.x, m.position.y = 7.0, CENTRE_Y[route]
        return m

    def on_request(self, req: EvidenceRequest):
        if req.request_id in self.answered:
            return                           # duplicate copy from the link: answer once
        self.answered.add(req.request_id)
        self.queue.append((self.now() + self.response_s, req))
        self.get_logger().info(f'request {req.request_id} about {req.route_id}')

    def tick(self):
        t = self.now()
        if t <= 0.0:
            return
        for route in sorted(self.next_capture, key=self.next_capture.get):
            if t >= self.next_capture[route]:
                obs, conf = self.fixture.survey(route)
                m = self.make_report(self.next_capture[route], route, obs, conf)
                self.report_pub.publish(m)
                self.get_logger().info(f'report {m.report_id} {route} obs={obs} conf={conf}')
                self.next_capture[route] += PERIOD_S
        for item in [q for q in self.queue if t >= q[0]]:
            self.queue.remove(item)
            req = item[1]
            obs, conf = self.fixture.focused(req.route_id)
            self.reply_seq += 1
            r = EvidenceReply()
            r.header.stamp = to_time(t)
            r.reply_id = f'drone_1_reply/{self.reply_seq}'
            r.request_id, r.deadline = req.request_id, req.deadline
            r.report = self.make_report(t, req.route_id, obs, conf)
            self.reply_pub.publish(r)
            self.get_logger().info(f'reply to {req.request_id}: obs={obs} conf={conf}')


def main():
    rclpy.init()
    node = DroneFixtureNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
