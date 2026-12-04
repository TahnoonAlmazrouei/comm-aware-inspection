# Compact semantic report from an observer (the drone) about one route.
# Identity, time and frame rules: docs/decisions/0004-message-identity-time-frames.md (Proposed).

uint8 OBS_UNKNOWN=0
uint8 OBS_CLEAR=1
uint8 OBS_BLOCKED=2
uint8 OBS_UNCERTAIN=3

# header.stamp    = CAPTURE time of the observation (sim time), not send time.
# header.frame_id = frame of `position`, normally "map".
std_msgs/Header header

string report_id        # "<source>/<sequence>", never reused
string source           # observer that produced it, e.g. "drone_1"
uint32 sequence         # strictly increasing per source

string route_id         # route name from the scenario file, e.g. "route_a"
uint8 observation       # one of OBS_*
float32 confidence      # [0, 1]: observer's probability that `observation` is correct
geometry_msgs/Point position  # observed point on the route, in header.frame_id
