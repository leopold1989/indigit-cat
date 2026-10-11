#include <gtest/gtest.h>

#include <stdexcept>

#include "vehicle/simulation.hpp"

namespace {

TEST(GoogleTestDemo, ExperimentLifecycleRuns)
{
    vehicle::Config config;
    config.durationS = 1.0;
    config.throttle = 0.65;
    vehicle::Experiment experiment(config);
    EXPECT_TRUE(experiment.snapshot().status == vehicle::RunStatus::Ready);
    EXPECT_NO_THROW(experiment.step());
    EXPECT_TRUE(experiment.snapshot().status == vehicle::RunStatus::Paused);
    EXPECT_GT(experiment.snapshot().timeS, 0.0);
}

TEST(GoogleTestDemo, PhysicsSanityChecks)
{
    vehicle::Config config;
    config.durationS = 2.0;
    vehicle::Experiment experiment(config);
    experiment.start();
    experiment.advance(100);
    const vehicle::Snapshot snap = experiment.snapshot();
    EXPECT_GT(snap.speedMps, 0.0);   // Electric throttle accelerates from rest.
    EXPECT_GT(snap.kineticEnergyJ, 0.0);
    EXPECT_GT(snap.normalForceN, 0.0);  // Aggregate support = +m*g.
}

TEST(GoogleTestDemo, InvalidConfigurationRejected)
{
    vehicle::Config config;
    config.durationS = -1.0;
    EXPECT_THROW({ vehicle::Experiment bad(config); }, std::invalid_argument);
}

TEST(GoogleTestDemo, ArithmeticSanity)
{
    EXPECT_EQ(2 + 2, 4);
    EXPECT_NEAR(0.1 + 0.2, 0.3, 1e-12);
}

}  // namespace
