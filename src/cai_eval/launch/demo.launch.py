"""Gazebo demo run (M3): world + C++ link relays + drone fixture + rover decision + scripted rover.

    ros2 launch cai_eval demo.launch.py seed:=7 link:=degraded method:=value_of_evidence

Same decision code as the fast loop. Writes ~/cai_runs/demo/<method>_<link>_seed<N>.json.
Labelled "simulated (Gazebo demo)": never mixed with fast-loop numbers.
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node

from cai_eval.mission import VARIANTS


def setup(context):
    cfg = context.launch_configurations
    seed, link, method = int(cfg['seed']), cfg['link'], cfg['method']
    bringup = get_package_share_directory('cai_bringup')
    relay = get_package_share_directory('cai_link_relay')
    link_yaml = os.path.join(relay, 'config', f'link_{link}.yaml')
    sim = {'use_sim_time': True}
    deadline = VARIANTS['finish_the_job']['deadline_s']
    trace = os.path.expanduser(f'~/cai_runs/demo/{method}_{link}_seed{seed}.json')
    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(bringup, 'launch', 'facility.launch.py')),
            launch_arguments={'seed': str(seed), 'route': 'none', 'rviz': cfg['rviz']}.items()),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(relay, 'launch', 'link.launch.py')),
            launch_arguments={'link': link, 'seed': str(seed), 'use_sim_time': 'true'}.items()),
        Node(package='cai_eval', executable='drone_fixture_node.py', name='drone_fixture',
             parameters=[sim, {'seed': seed}], output='screen'),
        Node(package='cai_rover', executable='rover_decision_node.py', name='rover_decision',
             parameters=[link_yaml, sim, {'method': method, 'deadline_s': deadline,
                                          'trace_path': trace}], output='screen'),
        Node(package='cai_bringup', executable='rover_path_node.py', name='rover_path',
             parameters=[sim, {'wait_at_junction': True, 'start_time': 20.0}],
             output='screen'),
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('seed', default_value='7'),
        DeclareLaunchArgument('link', default_value='degraded',
                              choices=['good', 'degraded', 'blackout']),
        DeclareLaunchArgument('method', default_value='value_of_evidence',
                              choices=['compact_only', 'fixed_threshold', 'value_of_evidence',
                                       'always_request']),
        DeclareLaunchArgument('rviz', default_value='true'),
        OpaqueFunction(function=setup),
    ])
