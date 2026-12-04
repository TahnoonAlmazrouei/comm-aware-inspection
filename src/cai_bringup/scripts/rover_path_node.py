#!/usr/bin/env python3
"""Scripted rover: drives S -> J -> route -> P on sim time, stops at debris.

Motion is scripted (teleport along the path at constant speed), like the
drone. The only thing that can stop it is its OWN front lidar: if something
is closer than stop_distance while inside the corridor, it halts and reports
the route blocked. It never reads ground truth.

Prints exactly one line when done:
    ROUTE_RESULT route=route_a outcome=reached_P t=31.2
    ROUTE_RESULT route=route_a outcome=blocked x=5.62 y=4.20 t=18.4
"""
import math

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from ros_gz_interfaces.msg import Entity
from ros_gz_interfaces.srv import SetEntityPose
from sensor_msgs.msg import LaserScan

from cai_bringup.routes import CORRIDOR_LEG, ROVER_Z, path_length, pose_along, route_points


class RoverPath(Node):
    def __init__(self):
        super().__init__('rover_path')
        self.route = self.declare_parameter('route', 'route_a').value
        self.speed = self.declare_parameter('speed', 0.5).value              # m/s
        self.start_time = self.declare_parameter('start_time', 3.0).value    # sim s
        self.stop_distance = self.declare_parameter('stop_distance', 1.0).value
        world = self.declare_parameter('world_name', 'facility').value
        self.points = route_points(self.route)
        self.length = path_length(self.points)
        self.s = 0.0              # metres travelled
        self.last_t = None
        self.front_range = math.inf
        self.done = False
        self.client = self.create_client(SetEntityPose, f'/world/{world}/set_pose')
        self.pending = None
        self.create_subscription(LaserScan, '/rover/scan', self.on_scan,
                                 qos_profile_sensor_data)
        self.create_timer(0.1, self.tick)

    def on_scan(self, msg):
        valid = [r for r in msg.ranges if msg.range_min < r < msg.range_max]
        self.front_range = min(valid) if valid else math.inf

    def finish(self, outcome, t, x=None, y=None):
        where = f' x={x:.2f} y={y:.2f}' if x is not None else ''
        line = f'ROUTE_RESULT route={self.route} outcome={outcome}{where} t={t:.1f}'
        print(line, flush=True)
        self.get_logger().info(line)
        self.done = True

    def tick(self):
        t = self.get_clock().now().nanoseconds * 1e-9
        if self.done or t < self.start_time or not self.client.service_is_ready():
            return
        if self.last_t is not None:
            self.s += self.speed * (t - self.last_t)   # sim-time step, not wall time
        self.last_t = t
        x, y, yaw, leg = pose_along(self.points, self.s)
        if leg == CORRIDOR_LEG and self.front_range < self.stop_distance:
            return self.finish('blocked', t, x, y)
        self.send_pose(x, y, yaw)
        if self.s >= self.length:
            self.finish('reached_P', t)

    def send_pose(self, x, y, yaw):
        if self.pending is not None and not self.pending.done():
            return   # never queue calls
        req = SetEntityPose.Request()
        req.entity.name = 'rover'
        req.entity.type = Entity.MODEL
        req.pose.position.x, req.pose.position.y, req.pose.position.z = x, y, ROVER_Z
        req.pose.orientation.z = math.sin(yaw / 2)
        req.pose.orientation.w = math.cos(yaw / 2)
        self.pending = self.client.call_async(req)


def main():
    rclpy.init()
    node = RoverPath()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
