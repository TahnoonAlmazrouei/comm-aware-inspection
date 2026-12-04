"""M1-lean: seeded facility world + scripted drone camera + scripted rover.

    ros2 launch cai_bringup facility.launch.py seed:=7                  # world + drone
    ros2 launch cai_bringup facility.launch.py seed:=7 route:=route_a   # + rover drives

Writes <runs_dir>/seed_<N>/ground_truth.json and world.sdf (see scenario.py).
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, LogInfo, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node

from cai_bringup.debris import place_debris
from cai_bringup.scenario import write_run


def setup(context):
    seed = int(context.launch_configurations['seed'])
    route = context.launch_configurations['route']
    runs_dir = os.path.expanduser(context.launch_configurations['runs_dir'])
    pkg = get_package_share_directory('cai_bringup')

    # 1. Scenario: seed -> layout -> ground_truth.json + world with debris.
    with open(os.path.join(pkg, 'worlds', 'facility_base.sdf')) as f:
        base_sdf = f.read()
    paths = write_run(place_debris(seed), base_sdf, runs_dir)

    # 2. Gazebo server + GUI, running (-r) from t = 0.
    gz = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(
            get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')),
        launch_arguments={'gz_args': f'-r -v 3 {paths["world"]}'}.items())

    # 3. Bridge: Gazebo -> ROS for clock, camera, lidar; ROS -> Gazebo set_pose.
    #    Without /clock no node with use_sim_time ever sees time advance.
    bridge = Node(
        package='ros_gz_bridge', executable='parameter_bridge', name='gz_bridge',
        arguments=['/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
                   '/drone/camera/image@sensor_msgs/msg/Image[gz.msgs.Image',
                   '/drone/camera/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo',
                   '/rover/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
                   '/world/facility/set_pose@ros_gz_interfaces/srv/SetEntityPose'],
        output='screen')

    sim_time = {'use_sim_time': True}
    actions = [
        LogInfo(msg=f'seed={seed} ground_truth={paths["ground_truth"]}'),
        gz, bridge,
        Node(package='cai_bringup', executable='drone_path_node.py', name='drone_path',
             parameters=[sim_time], output='screen'),
    ]
    # 4. Optional rover run. It gets the route name only, never the run folder.
    if route != 'none':
        actions.append(Node(package='cai_bringup', executable='rover_path_node.py',
                            name='rover_path', output='screen',
                            parameters=[sim_time, {'route': route}]))
    if context.launch_configurations['rviz'] == 'true':
        actions.append(Node(package='rviz2', executable='rviz2', name='rviz2',
                            arguments=['-d', os.path.join(pkg, 'rviz', 'drone_camera.rviz')],
                            parameters=[sim_time], output='log'))
    return actions


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('seed', default_value='7', description='Same seed, same world'),
        DeclareLaunchArgument('route', default_value='none', description='none | route_a | route_b'),
        DeclareLaunchArgument('runs_dir', default_value='~/cai_ws/runs',
                              description='Parent folder of runs/seed_<N>/'),
        DeclareLaunchArgument('rviz', default_value='true', description='Start RViz'),
        OpaqueFunction(function=setup),
    ])
