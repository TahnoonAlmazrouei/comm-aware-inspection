# Reply from the observer to one EvidenceRequest.

# header.stamp = time the reply was sent (sim time). The evidence's capture time is report.header.stamp.
std_msgs/Header header

string reply_id         # "<source>/<sequence>", never reused
string request_id       # the request this answers (correlation ID)
builtin_interfaces/Time deadline  # copied from the request, so the receiver can log lateness

RouteReport report                    # updated compact report
sensor_msgs/CompressedImage crop      # empty unless the request kind was KIND_IMAGE_CROP
