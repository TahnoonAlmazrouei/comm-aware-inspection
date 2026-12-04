#!/usr/bin/env python3
"""Moves the Gazebo 'drone' model along its scripted path (10 Hz, sim time)."""
import rclpy
from rclpy.node import Node
from ros_gz_interfaces.msg import Entity
from ros_gz_interfaces.srv import SetEntityPose

from cai_bringup.drone_path import pose_at


class DronePath(Node):
    def __init__(self):
        super().__init__('drone_path')
        world = self.declare_parameter('world_name', 'facility').value
        self.model = self.declare_parameter('model_name', 'drone').value
        self.client = self.create_client(SetEntityPose, f'/world/{world}/set_pose')
        self.pending = None
        self.create_timer(0.1, self.tick)   # sim-time timer (use_sim_time:=true)

    def tick(self):
        t = self.get_clock().now().nanoseconds * 1e-9
        if t <= 0.0 or not self.client.service_is_ready():
            return   # no /clock yet, or bridge not up
        if self.pending is not None and not self.pending.done():
            return   # never queue calls: drop this tick instead
        x, y, z = pose_at(t)
        req = SetEntityPose.Request()
        req.entity.name = self.model
        req.entity.type = Entity.MODEL
        req.pose.position.x, req.pose.position.y, req.pose.position.z = x, y, z
        req.pose.orientation.w = 1.0
        self.pending = self.client.call_async(req)


def main():
    rclpy.init()
    node = DronePath()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
