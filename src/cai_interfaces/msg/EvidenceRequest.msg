# Request from a decision maker (the rover) for more evidence about one route.
# Sent on a topic, not a service, so the link relay can delay or drop each direction (ADR-0003).

uint8 KIND_COMPACT_UPDATE=1   # a fresh RouteReport only
uint8 KIND_IMAGE_CROP=2       # a RouteReport plus a compressed image crop

# header.stamp = time the request was made (sim time).
std_msgs/Header header

string request_id       # "<requester>/<sequence>", never reused
string requester        # e.g. "rover_1"
uint32 sequence         # strictly increasing per requester

string route_id
string about_report_id  # report being questioned; empty if none
uint8 kind              # one of KIND_*
builtin_interfaces/Time deadline  # after this, a reply cannot change the requester's next decision
