// Pure C++ model of an unreliable link. No ROS dependency, so it is unit-tested with gtest.
// Design: docs/decisions/0003-link-relay-in-cpp-on-sim-time.md
#pragma once

#include <cstddef>
#include <cstdint>
#include <random>
#include <string>
#include <vector>

namespace cai_link_relay
{

/// A time window (simulation seconds) in which the link carries nothing.
struct Blackout
{
  double start_s = 0.0;
  double end_s = 0.0;
};

/// Parameters of one link direction. Defaults describe an ideal link.
struct LinkProfile
{
  std::string name = "ideal";
  double base_delay_s = 0.0;     ///< fixed propagation delay
  double jitter_s = 0.0;         ///< extra delay, uniform in [0, jitter_s]; can reorder messages
  double drop_prob = 0.0;        ///< probability a message is lost
  double duplicate_prob = 0.0;   ///< probability a delivered message is delivered twice
  double bandwidth_bps = 0.0;    ///< bits per second; 0 means unlimited
  std::vector<Blackout> blackouts;  ///< messages SENT inside a window are lost
  std::uint64_t seed = 0;        ///< same seed + same inputs => same schedule
};

/// Throws std::invalid_argument if the profile is not physically meaningful.
void validate(const LinkProfile & profile);

/// Counters for the experiment's bytes and loss metrics.
struct LinkStats
{
  std::uint64_t messages_sent = 0;       ///< messages offered to the link
  std::uint64_t messages_dropped = 0;    ///< lost to drop_prob or a blackout
  std::uint64_t messages_duplicated = 0; ///< extra copies scheduled
  std::uint64_t deliveries_scheduled = 0;///< total deliveries, including duplicates
  std::uint64_t bytes_sent = 0;          ///< bytes offered, counted once per message
  std::uint64_t bytes_on_link = 0;       ///< bytes actually transmitted, counting duplicates
};

class FaultModel
{
public:
  explicit FaultModel(LinkProfile profile);

  /// Decide what happens to one message offered at `send_time_s` (simulation seconds).
  /// Returns the simulation times at which copies are delivered:
  ///   empty            -> the message is lost
  ///   one element      -> normal delivery
  ///   two elements     -> duplicated
  /// Times are never earlier than `send_time_s`.
  std::vector<double> schedule(double send_time_s, std::size_t bytes);

  const LinkProfile & profile() const {return profile_;}
  const LinkStats & stats() const {return stats_;}

private:
  bool in_blackout(double t_s) const;

  LinkProfile profile_;
  std::mt19937_64 rng_;
  double link_free_at_s_ = 0.0;  ///< when the link finishes sending the previous message
  LinkStats stats_;
};

}  // namespace cai_link_relay
