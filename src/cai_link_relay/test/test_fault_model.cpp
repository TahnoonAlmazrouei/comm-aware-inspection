// Behaviour spec for FaultModel. Tests prefixed DISABLED_ define M2 work: remove the prefix,
// watch the test fail, implement, watch it pass. Never weaken a test to make it pass.
#include <gtest/gtest.h>

#include <algorithm>
#include <cstddef>
#include <stdexcept>
#include <vector>

#include "cai_link_relay/fault_model.hpp"

using cai_link_relay::Blackout;
using cai_link_relay::FaultModel;
using cai_link_relay::LinkProfile;

namespace
{
constexpr std::size_t kBytes = 100;
}

// ----- M0: passing now ---------------------------------------------------------------

TEST(FaultModel, IdealLinkDeliversOnceImmediately)
{
  FaultModel link(LinkProfile{});
  const auto out = link.schedule(5.0, kBytes);
  ASSERT_EQ(out.size(), 1u);
  EXPECT_DOUBLE_EQ(out[0], 5.0);
  EXPECT_EQ(link.stats().messages_sent, 1u);
  EXPECT_EQ(link.stats().bytes_sent, kBytes);
}

TEST(FaultModel, AppliesBaseDelay)
{
  LinkProfile p;
  p.base_delay_s = 0.25;
  FaultModel link(p);
  const auto out = link.schedule(1.0, kBytes);
  ASSERT_EQ(out.size(), 1u);
  EXPECT_DOUBLE_EQ(out[0], 1.25);
}

TEST(FaultModel, RejectsInvalidProfiles)
{
  LinkProfile bad_prob;
  bad_prob.drop_prob = 1.5;
  EXPECT_THROW(FaultModel{bad_prob}, std::invalid_argument);

  LinkProfile bad_delay;
  bad_delay.base_delay_s = -0.1;
  EXPECT_THROW(FaultModel{bad_delay}, std::invalid_argument);

  LinkProfile bad_window;
  bad_window.blackouts.push_back(Blackout{10.0, 5.0});
  EXPECT_THROW(FaultModel{bad_window}, std::invalid_argument);
}

// ----- M2: your exercise ---------------------------------------------------------------

TEST(FaultModel, DISABLED_LosesEverythingSentDuringBlackout)
{
  LinkProfile p;
  p.blackouts.push_back(Blackout{10.0, 20.0});
  FaultModel link(p);
  EXPECT_EQ(link.schedule(9.99, kBytes).size(), 1u);   // before
  EXPECT_TRUE(link.schedule(10.0, kBytes).empty());    // start is inside
  EXPECT_TRUE(link.schedule(15.0, kBytes).empty());
  EXPECT_EQ(link.schedule(20.0, kBytes).size(), 1u);   // end is outside
  EXPECT_EQ(link.stats().messages_dropped, 2u);
}

TEST(FaultModel, DISABLED_DropRateMatchesProfile)
{
  LinkProfile p;
  p.drop_prob = 0.2;
  p.seed = 1;
  FaultModel link(p);
  const int n = 20000;
  int lost = 0;
  for (int i = 0; i < n; ++i) {
    if (link.schedule(i * 0.01, kBytes).empty()) {++lost;}
  }
  EXPECT_NEAR(static_cast<double>(lost) / n, 0.2, 0.02);
}

TEST(FaultModel, DISABLED_DuplicateRateMatchesProfile)
{
  LinkProfile p;
  p.duplicate_prob = 0.1;
  p.seed = 2;
  FaultModel link(p);
  const int n = 20000;
  int dup = 0;
  for (int i = 0; i < n; ++i) {
    if (link.schedule(i * 0.01, kBytes).size() == 2u) {++dup;}
  }
  EXPECT_NEAR(static_cast<double>(dup) / n, 0.1, 0.02);
  EXPECT_EQ(link.stats().messages_duplicated, static_cast<std::uint64_t>(dup));
  EXPECT_EQ(link.stats().bytes_on_link, static_cast<std::uint64_t>((n + dup) * kBytes));
}

TEST(FaultModel, DISABLED_SameSeedGivesSameSchedule)
{
  LinkProfile p;
  p.drop_prob = 0.3;
  p.duplicate_prob = 0.2;
  p.jitter_s = 0.5;
  p.seed = 42;
  FaultModel a(p);
  FaultModel b(p);
  for (int i = 0; i < 1000; ++i) {
    ASSERT_EQ(a.schedule(i * 0.1, kBytes), b.schedule(i * 0.1, kBytes)) << "message " << i;
  }
}

TEST(FaultModel, DISABLED_BandwidthSerializesBackToBackMessages)
{
  LinkProfile p;
  p.bandwidth_bps = 8000.0;  // 1000 bytes take exactly 1 s
  FaultModel link(p);
  const auto first = link.schedule(0.0, 1000);
  const auto second = link.schedule(0.0, 1000);  // offered at the same time, must wait
  ASSERT_EQ(first.size(), 1u);
  ASSERT_EQ(second.size(), 1u);
  EXPECT_DOUBLE_EQ(first[0], 1.0);
  EXPECT_DOUBLE_EQ(second[0], 2.0);
}

TEST(FaultModel, DISABLED_JitterCanReorderMessages)
{
  LinkProfile p;
  p.jitter_s = 1.0;
  p.seed = 7;
  FaultModel link(p);
  std::vector<double> arrivals;
  for (int i = 0; i < 200; ++i) {
    const auto out = link.schedule(i * 0.05, kBytes);  // sent 50 ms apart, jitter up to 1 s
    ASSERT_EQ(out.size(), 1u);
    EXPECT_GE(out[0], i * 0.05);
    arrivals.push_back(out[0]);
  }
  EXPECT_FALSE(std::is_sorted(arrivals.begin(), arrivals.end()))
    << "with this much jitter some messages must arrive out of order";
}
