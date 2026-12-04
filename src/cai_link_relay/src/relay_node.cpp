// ROS 2 node that relays one topic through an unreliable-link model.
// It is type-agnostic: it relays serialized messages, so the same node carries RouteReport,
// EvidenceRequest or EvidenceReply, and it measures exact serialized sizes for the bytes metric.
// All timing uses the node clock, which is simulation time when use_sim_time is true (ADR-0003).

#include <cstdint>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include "rclcpp/rclcpp.hpp"
#include "rclcpp/serialized_message.hpp"

#include "cai_link_relay/fault_model.hpp"

namespace cai_link_relay
{

class LinkRelayNode : public rclcpp::Node
{
public:
  explicit LinkRelayNode(const rclcpp::NodeOptions & options = rclcpp::NodeOptions())
  : Node("link_relay", options)
  {
    const auto in_topic = declare_parameter<std::string>("in_topic", "in");
    const auto out_topic = declare_parameter<std::string>("out_topic", "out");
    const auto msg_type = declare_parameter<std::string>("msg_type", "");
    const auto qos_depth = declare_parameter<std::int64_t>("qos_depth", 100);
    const auto tick_period_s = declare_parameter<double>("tick_period_s", 0.005);
    verbose_ = declare_parameter<bool>("verbose", false);

    LinkProfile profile;
    profile.name = declare_parameter<std::string>("profile_name", "ideal");
    profile.base_delay_s = declare_parameter<double>("base_delay_s", 0.0);
    profile.jitter_s = declare_parameter<double>("jitter_s", 0.0);
    profile.drop_prob = declare_parameter<double>("drop_prob", 0.0);
    profile.duplicate_prob = declare_parameter<double>("duplicate_prob", 0.0);
    profile.bandwidth_bps = declare_parameter<double>("bandwidth_bps", 0.0);
    profile.seed = static_cast<std::uint64_t>(declare_parameter<std::int64_t>("seed", 0));

    const auto starts =
      declare_parameter<std::vector<double>>("blackout_starts_s", std::vector<double>{});
    const auto ends =
      declare_parameter<std::vector<double>>("blackout_ends_s", std::vector<double>{});
    if (starts.size() != ends.size()) {
      throw std::invalid_argument("blackout_starts_s and blackout_ends_s must have equal length");
    }
    for (std::size_t i = 0; i < starts.size(); ++i) {
      profile.blackouts.push_back(Blackout{starts[i], ends[i]});
    }

    if (msg_type.empty()) {
      throw std::invalid_argument("parameter msg_type is required, e.g. cai_interfaces/msg/RouteReport");
    }

    model_ = std::make_unique<FaultModel>(profile);  // validates the profile

    const auto qos = rclcpp::QoS(static_cast<std::size_t>(qos_depth)).reliable();
    pub_ = create_generic_publisher(out_topic, msg_type, qos);
    sub_ = create_generic_subscription(
      in_topic, msg_type, qos,
      [this](std::shared_ptr<const rclcpp::SerializedMessage> msg) {on_message(*msg);});

    timer_ = rclcpp::create_timer(
      this, get_clock(), rclcpp::Duration::from_seconds(tick_period_s),
      [this]() {release_due();});

    RCLCPP_INFO(
      get_logger(), "relay %s -> %s [%s] profile=%s seed=%lu",
      in_topic.c_str(), out_topic.c_str(), msg_type.c_str(), profile.name.c_str(),
      static_cast<unsigned long>(profile.seed));
  }

  ~LinkRelayNode() override
  {
    const auto & s = model_->stats();
    RCLCPP_INFO(
      get_logger(),
      "stats: sent=%lu dropped=%lu duplicated=%lu deliveries=%lu bytes_sent=%lu bytes_on_link=%lu "
      "still_queued=%zu",
      static_cast<unsigned long>(s.messages_sent), static_cast<unsigned long>(s.messages_dropped),
      static_cast<unsigned long>(s.messages_duplicated),
      static_cast<unsigned long>(s.deliveries_scheduled),
      static_cast<unsigned long>(s.bytes_sent), static_cast<unsigned long>(s.bytes_on_link),
      queue_.size());
  }

private:
  void on_message(const rclcpp::SerializedMessage & msg)
  {
    const double now_s = get_clock()->now().seconds();
    const auto deliveries = model_->schedule(now_s, msg.size());
    for (const double t : deliveries) {
      queue_.emplace(t, msg);  // copy: each delivery owns its bytes
    }
    if (verbose_) {
      RCLCPP_INFO(
        get_logger(), "t=%.3f in: %zu bytes -> %zu deliveries", now_s, msg.size(),
        deliveries.size());
    }
  }

  void release_due()
  {
    const double now_s = get_clock()->now().seconds();
    while (!queue_.empty() && queue_.begin()->first <= now_s) {
      pub_->publish(queue_.begin()->second);
      if (verbose_) {
        RCLCPP_INFO(
          get_logger(), "t=%.3f out: %zu bytes (due %.3f)", now_s,
          queue_.begin()->second.size(), queue_.begin()->first);
      }
      queue_.erase(queue_.begin());
    }
  }

  std::unique_ptr<FaultModel> model_;
  std::multimap<double, rclcpp::SerializedMessage> queue_;  // delivery time -> message
  rclcpp::GenericPublisher::SharedPtr pub_;
  rclcpp::GenericSubscription::SharedPtr sub_;
  rclcpp::TimerBase::SharedPtr timer_;
  bool verbose_ = false;
};

}  // namespace cai_link_relay

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<cai_link_relay::LinkRelayNode>());
  rclcpp::shutdown();
  return 0;
}
