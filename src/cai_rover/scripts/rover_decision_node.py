#!/usr/bin/env python3
"""Rover decision node for the Gazebo demo (M3). ROS wrapper around cai_rover.decision.RoverBrain.

Same brain as the fast loop; only the plumbing differs:
    /rover/route_report   (in, RouteReport)      from the drone, through the C++ relay
    /rover/evidence_reply (in, EvidenceReply)    from the drone, through the C++ relay
    /rover/evidence_request (out)                to the drone, through the C++ relay
    /rover/at_junction    (in, Empty)            rover_path_node reached J
    /rover/route_cmd      (out, String)          route to drive
    /rover/route_result   (in, String)           "ROUTE_RESULT route=... outcome=..."
At `deadline_s` it writes the trace and final report to `trace_path` and logs the report.
Link parameters are the NOMINAL profile (same yaml as the relay); the rover never sees blackouts.
"""
import json
import os

import rclpy
from builtin_interfaces.msg import Time
from cai_interfaces.msg import EvidenceReply, EvidenceRequest, RouteReport
from rclpy.node import Node
from std_msgs.msg import Empty, String

from cai_rover.decision import LinkBelief, RoverBrain
from cai_rover.evidence_store import Evidence


def secs(stamp) -> float:
    return stamp.sec + stamp.nanosec * 1e-9


def to_time(t: float) -> Time:
    sec = int(t)
    return Time(sec=sec, nanosec=int(round((t - sec) * 1e9)) % 1_000_000_000)


def to_evidence(m: RouteReport, now_s: float) -> Evidence:
    return Evidence(m.report_id, m.source, m.sequence, m.route_id, m.observation,
                    float(m.confidence), secs(m.header.stamp), now_s)


class RoverDecisionNode(Node):
    def __init__(self):
        super().__init__('rover_decision')
        p = lambda name, default: self.declare_parameter(name, default).value  # noqa: E731
        method = p('method', 'value_of_evidence')
        link = LinkBelief(p('profile_name', 'good'), p('base_delay_s', 0.02), p('jitter_s', 0.01),
                          p('drop_prob', 0.0), p('bandwidth_bps', 1_000_000.0))
        # The relay yaml also carries these; declared so the shared yaml loads cleanly.
        for name, default in [('duplicate_prob', 0.0), ('seed', 0),
                              ('blackout_starts_s', [0.0]), ('blackout_ends_s', [0.0])]:
            self.declare_parameter(name, default)
        self.deadline_s = p('deadline_s', 106.6)
        self.trace_path = os.path.expanduser(p('trace_path', '~/cai_runs/demo/trace.json'))
        self.label = p('label', 'simulated (Gazebo demo, synthetic observations)')
        self.brain = RoverBrain(method, link)
        self.waiting = None                      # pending request dict
        self.done = False
        self.req_pub = self.create_publisher(EvidenceRequest, '/rover/evidence_request', 10)
        self.cmd_pub = self.create_publisher(String, '/rover/route_cmd', 10)
        self.create_subscription(RouteReport, '/rover/route_report', self.on_report, 10)
        self.create_subscription(EvidenceReply, '/rover/evidence_reply', self.on_reply, 10)
        self.create_subscription(Empty, '/rover/at_junction', self.on_junction, 10)
        self.create_subscription(String, '/rover/route_result', self.on_result, 10)
        self.create_timer(0.1, self.tick)
        self.get_logger().info(f'method={method} link={link.name} deadline={self.deadline_s}')

    def now(self) -> float:
        return self.get_clock().now().nanoseconds * 1e-9

    def on_report(self, m: RouteReport):
        t = self.now()
        out = self.brain.on_report(to_evidence(m, t), t)
        self.get_logger().info(f'{m.report_id} {m.route_id} obs={m.observation} '
                               f'conf={m.confidence:.2f} -> {out}')

    def on_reply(self, m: EvidenceReply):
        t = self.now()
        out = self.brain.on_report(to_evidence(m.report, t), t, secs(m.deadline), m.request_id)
        self.get_logger().info(f'reply {m.request_id} obs={m.report.observation} -> {out}')
        if out == 'answered' and self.waiting and m.request_id == self.waiting['request_id']:
            self.drive(t, 'reply received')

    def on_junction(self, _msg):
        t = self.now()
        req = self.brain.at_junction(t)
        why = self.brain.trace[-1 if req is None else -2].get('why', '')
        self.get_logger().info(f'at J t={t:.1f}: {"REQUEST" if req else "no request"} ({why})')
        if req is None:
            self.drive(t, 'no request')
            return
        self.waiting = req
        m = EvidenceRequest()
        m.header.stamp = to_time(t)
        m.request_id, m.requester, m.sequence = req['request_id'], req['requester'], req['sequence']
        m.route_id, m.about_report_id = req['route_id'], req['about_report_id']
        m.kind = EvidenceRequest.KIND_COMPACT_UPDATE
        m.deadline = to_time(req['deadline_s'])
        self.req_pub.publish(m)

    def drive(self, t, why):
        self.waiting = None
        route = self.brain.choose_route(t, why)
        self.cmd_pub.publish(String(data=route))
        self.get_logger().info(f'drive {route} ({why})')

    def on_result(self, msg: String):
        fields = dict(kv.split('=', 1) for kv in msg.data.split()[1:])
        status = 'clear' if fields.get('outcome') == 'reached_P' else 'blocked'
        self.brain.add_finding(self.now(), fields['route'], status)

    def tick(self):
        t = self.now()
        if self.waiting and t >= self.waiting['deadline_s']:
            self.brain.log(t, 'reply_timeout', request_id=self.waiting['request_id'])
            self.drive(t, 'reply timeout')
        if not self.done and t >= self.deadline_s:
            self.done = True
            report = self.brain.final_report(self.deadline_s)
            os.makedirs(os.path.dirname(self.trace_path), exist_ok=True)
            with open(self.trace_path, 'w') as f:
                json.dump({'label': self.label, 'method': self.brain.method,
                           'link': self.brain.link.name, 'deadline_s': self.deadline_s,
                           'final_report': report, 'trace': self.brain.trace},
                          f, indent=1, sort_keys=True)
            self.get_logger().info(f'FINAL_REPORT {json.dumps(report)} -> {self.trace_path}')


def main():
    rclpy.init()
    node = RoverDecisionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
