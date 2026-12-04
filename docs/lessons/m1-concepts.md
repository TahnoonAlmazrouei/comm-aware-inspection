# M1 concepts (lessons done 4–5 Dec 2026, before coding)

Status: all six lessons done. Code not built yet. Build in the M1 thread, beginner mode, one piece at a time.
Corrections are the points I got partly wrong, so I remember the precise version.

| Piece | Concept | My understanding | Correction / precise version |
|---|---|---|---|
| 1 World | SDF `visual` vs `collision` | What you see and what is solid are separate | Drone **camera** sees `visual`; rover **lidar** and physics feel `collision`. Debris needs both |
| 1 World | Gazebo vs ROS 2 topics | Two separate systems | `ros_gz_bridge` copies only the topics you choose |
| 2 Debris | Seed | Same seed, same output (like procedural graphics, NN training) | Use `random.Random(seed)`: the global `random.random()` is shared, so any other code drawing a number silently changes the layout |
| 2 Debris | Byte-identical ground truth | — | `sort_keys=True`, round floats, no timestamps in the file |
| 3 Map | Debris-free map | — | Debris in the static map would let Nav2 plan around it, so the rover would never need drone reports and every method would score the same |
| 3 Map | Origin | — | depot map: x from -7.14 to 23.06, top y 7.52; spawn x = -8 was off the map (the M0 bug). Facility 40×20 m at 0.05 m → 800×400 px, origin (-20, -10, 0) → map = world |
| 3 Map | Costmap | — | Lidar adds debris live; blocked path → Nav2 fails = rover discovers the blockage |
| 4 Rover | Spawn + initial pose | — | AMCL `set_initial_pose: true` with the same x, y, yaw as the spawn; no clicks |
| 4 Rover | Waypoints | Force the route, in order | Also needed for the experiment: "inspect route_a" must really drive route_a |
| 5 Drone | Scripted path on sim time | Timing differences break results | Nothing crashes: the drone passes roads at different sim moments, reports arrive at different times, the rover decides differently. Silent, which is worse |
| 6 Launch | Same clock everywhere | Keeps all nodes consistent | The sign is TF/Nav2 **"extrapolation"** or "data too old / from the future" warnings, not the computer clock. Check `ros2 param get /<node> use_sim_time` and `ros2 topic echo /clock --once` |

## Open exercises
- Write `place_debris(seed)` in `cai_bringup/debris.py` and pass `test_debris.py` (same seed identical; seeds vary; route_a blocked in 400–600 of 1000 seeds).
- With the M0 TB4 demo: send a Nav2 goal from the terminal with `ros2 action send_goal /navigate_to_pose ...`, then a goal inside a wall to see a failure.

## Habit to build
Explain-backs in two full sentences: cause and effect, plus the numbers when asked.
