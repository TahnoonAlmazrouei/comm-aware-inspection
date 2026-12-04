#include "cai_link_relay/fault_model.hpp"

#include <stdexcept>
#include <utility>
#include <algorithm>

namespace cai_link_relay
{

namespace
{
bool is_probability(double p) {return p >= 0.0 && p <= 1.0;}
}  // namespace

void validate(const LinkProfile & p)
{
  if (p.base_delay_s < 0.0) {throw std::invalid_argument("base_delay_s must be >= 0");}
  if (p.jitter_s < 0.0) {throw std::invalid_argument("jitter_s must be >= 0");}
  if (!is_probability(p.drop_prob)) {throw std::invalid_argument("drop_prob must be in [0, 1]");}
  if (!is_probability(p.duplicate_prob)) {
    throw std::invalid_argument("duplicate_prob must be in [0, 1]");
  }
  if (p.bandwidth_bps < 0.0) {throw std::invalid_argument("bandwidth_bps must be >= 0");}
  for (const auto & b : p.blackouts) {
    if (b.end_s < b.start_s) {throw std::invalid_argument("blackout end_s must be >= start_s");}
  }
}

FaultModel::FaultModel(LinkProfile profile)
: profile_(std::move(profile)), rng_(profile_.seed)
{
  validate(profile_);
}

bool FaultModel::in_blackout(double t_s) const
{
  for (const auto & b : profile_.blackouts) {
    if (t_s >= b.start_s && t_s < b.end_s) {return true;}
  }
  return false;
}

std::vector<double> FaultModel::schedule(double send_time_s, std::size_t bytes)
{
  ++stats_.messages_sent;
  stats_.bytes_sent += bytes;

  // ---------------------------------------------------------------------------
  // M0 behaviour: pass-through with the fixed base delay only.
  //
  // M2 EXERCISE (you implement this; the DISABLED_ tests in test/test_fault_model.cpp define
  // the required behaviour). Suggested order, one test at a time:
  //   1. Blackouts: a message sent inside a blackout window is lost.
  //   2. Drop: lose the message with probability drop_prob (use rng_, never rand()).
  //   3. Bandwidth: transmission takes bytes * 8 / bandwidth_bps seconds, and the link sends one
  //      message at a time, so a message cannot start before link_free_at_s_.
  //   4. Jitter: add uniform [0, jitter_s] delay to each delivered copy.
  //   5. Duplicate: with probability duplicate_prob, schedule a second copy.
  //   6. Update stats_ for every case.
  // Keep one rule: identical profile + seed + inputs must give identical output.
  // ---------------------------------------------------------------------------

  if (in_blackout(send_time_s)) {        // your blackout block (already there)
    ++stats_.messages_dropped;
    return {};
  }

  std::bernoulli_distribution coin(profile_.drop_prob);
  if (coin(rng_)) {
    ++stats_.messages_dropped;
    return {};
  }

  double start = std::max(send_time_s, link_free_at_s_);                                 // wait if the lane is busy
  double tx = profile_.bandwidth_bps > 0.0 ? bytes * 8.0 / profile_.bandwidth_bps : 0.0; // 0 = unlimited
  link_free_at_s_ = start + tx;                                                          // lane busy until then
  std::uniform_real_distribution<double> jitter(0.0, profile_.jitter_s);                 // make the dice
  double arrival = link_free_at_s_ + profile_.base_delay_s + jitter(rng_);               // roll it and add

  std::vector<double> out{arrival};                                         // list with the first copy
  std::bernoulli_distribution dup(profile_.duplicate_prob);                 // second coin
  if (dup(rng_)) {                                                          // heads: the radio resends
    out.push_back(link_free_at_s_ + profile_.base_delay_s + jitter(rng_));  // 2nd copy, own jitter roll
    ++stats_.messages_duplicated;
  }
  stats_.deliveries_scheduled += out.size();                                // count every copy
  stats_.bytes_on_link += bytes * out.size();                               // every copy uses the link
  return out;
}
}  // namespace cai_link_relay
