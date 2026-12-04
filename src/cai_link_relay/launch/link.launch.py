"""Start the three link relays (one per message direction) with one link profile.

    ros2 launch cai_link_relay link.launch.py link:=degraded seed:=7

drone ──/drone/route_report────► relay ──► /rover/route_report
rover ──/rover/evidence_request─► relay ──► /drone/evidence_request
drone ──/drone/evidence_reply───► relay ──► /rover/evidence_reply

Each direction has its own FaultModel and its own seed (derived from `seed`), so a loss on the
report link never changes which replies are lost. ADR-0003.
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

# (node name, in topic, out topic, message type, seed offset)
DIRECTIONS = [
    ('relay_route_report', '/drone/route_report', '/rover/route_report',
     'cai_interfaces/msg/RouteReport', 0),
    ('relay_evidence_request', '/rover/evidence_request', '/drone/evidence_request',
     'cai_interfaces/msg/EvidenceRequest', 1),
    ('relay_evidence_reply', '/drone/evidence_reply', '/rover/evidence_reply',
     'cai_interfaces/msg/EvidenceReply', 2),
]


def make_relays(context):
    link = LaunchConfiguration('link').perform(context)
    seed = int(LaunchConfiguration('seed').perform(context))
    use_sim_time = LaunchConfiguration('use_sim_time').perform(context).lower() == 'true'
    verbose = LaunchConfiguration('verbose').perform(context).lower() == 'true'
    profile_yaml = os.path.join(
        get_package_share_directory('cai_link_relay'), 'config', f'link_{link}.yaml')

    return [
        Node(
            package='cai_link_relay', executable='link_relay_node', name=name, output='screen',
            parameters=[profile_yaml, {   # later entries override the yaml (seed, topics)
                'in_topic': in_topic, 'out_topic': out_topic, 'msg_type': msg_type,
                'seed': seed * 10 + offset, 'use_sim_time': use_sim_time, 'verbose': verbose,
            }])
        for name, in_topic, out_topic, msg_type, offset in DIRECTIONS
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('link', default_value='good',
                              choices=['good', 'degraded', 'blackout'],
                              description='Link profile from config/link_<link>.yaml'),
        DeclareLaunchArgument('seed', default_value='0',
                              description='Run seed; each direction uses seed*10 + offset'),
        DeclareLaunchArgument('use_sim_time', default_value='true',
                              description='Follow /clock (Gazebo or the fast loop)'),
        DeclareLaunchArgument('verbose', default_value='false',
                              description='Log every message in and out'),
        OpaqueFunction(function=make_relays),
    ])
