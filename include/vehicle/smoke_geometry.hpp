#pragma once

#include "vehicle/display_geometry.hpp"
#include <cstdint>
#include <optional>

namespace vehicle::display {
enum class SmokeStatus { Ready,
                         EmptyNoFlow,
                         InvalidInput,
                         InvalidObstacles,
                         GeometryRejected };

struct SmokePhaseValue {
    Point along, side;
    double phaseM = 0, wrappedM = 0;
    bool operator==(const SmokePhaseValue&) const = default;
};

struct SmokePhase {
    SmokeStatus status = SmokeStatus::InvalidInput;
    std::optional<SmokePhaseValue> value;
    bool operator==(const SmokePhase&) const = default;
};

enum class SmokeKind : std::uint32_t { Ribbon,
                                       Puff };

inline constexpr std::uint32_t smokeSeed = 0x534D4F4Bu;
inline constexpr double smokeInletM = -5.4, smokeOutletM = 9.6, smokePeriodM = 15;

inline bool validSmokeProfile(BodyProfile profile) {
    switch (profile) {
    case BodyProfile::Coupe:
    case BodyProfile::Fastback:
    case BodyProfile::Track:
        return true;
    }
    return false;
}

inline SmokePhase smokePhase(const FlowInput& f) {
    if (!validSmokeProfile(f.profile) || f.density < 1 || f.density > 3 ||
        !std::isfinite(f.flowX) || !std::isfinite(f.flowY) || !std::isfinite(f.timeS) ||
        !std::isfinite(f.relativeTravelM) || f.timeS < 0)
        return {};
    const double speed = std::hypot(f.flowX, f.flowY), timeTravelM = 2.5 * f.timeS;
    if (!std::isfinite(speed) || !std::isfinite(timeTravelM))
        return {};
    if (speed < 1e-6)
        return {SmokeStatus::EmptyNoFlow, std::nullopt};

    const Point along{f.flowX / speed, f.flowY / speed, 0}, side{-along.y, along.x, 0};
    const double w = along.y * along.y;
    const double longitudinalM = (1 - w) * std::abs(f.relativeTravelM), transverseM = w * timeTravelM;
    const double phaseM = longitudinalM + transverseM;
    if (!std::isfinite(along.x) || !std::isfinite(along.y) || !std::isfinite(w) ||
        !std::isfinite(longitudinalM) || !std::isfinite(transverseM) || !std::isfinite(phaseM))
        return {};
    const double wrappedM = wrap(phaseM, smokePeriodM);
    if (!std::isfinite(wrappedM))
        return {};
    return {SmokeStatus::Ready, SmokePhaseValue{along, side, phaseM, wrappedM}};
}

inline std::optional<double> smokeLifecycle(double uM) {
    if (!std::isfinite(uM) || uM < smokeInletM || uM > smokeOutletM)
        return std::nullopt;
    if (uM == smokeInletM || uM == smokeOutletM)
        return 0;
    const auto smooth = [](double x) {
        const double q = std::clamp(x, 0., 1.);
        return q * q * (3 - 2 * q);
    };
    return smooth((uM - smokeInletM) / .4) * smooth((smokeOutletM - uM) / 1.);
}

inline std::optional<std::uint64_t> smokeStableId(BodyProfile profile, bool internalBody, SmokeKind kind, int nozzle, int slot) {
    if (!validSmokeProfile(profile) || (kind != SmokeKind::Ribbon && kind != SmokeKind::Puff) ||
        nozzle < 0 || nozzle >= 27 || slot < 0 || slot >= (kind == SmokeKind::Puff ? 24 : 57))
        return std::nullopt;
    const std::uint32_t key = (static_cast<std::uint32_t>(profile) << 13) |
                              (static_cast<std::uint32_t>(internalBody) << 12) |
                              (static_cast<std::uint32_t>(kind) << 11) |
                              (static_cast<std::uint32_t>(nozzle) << 6) | static_cast<std::uint32_t>(slot);
    return (std::uint64_t{smokeSeed} << 32) | key;
}

inline double smokeSeedOffsetM(std::uint64_t stableId) {
    std::uint32_t x = static_cast<std::uint32_t>(stableId) ^ smokeSeed;
    x ^= x >> 16;
    x *= 0x85EBCA6Bu;
    x ^= x >> 13;
    x *= 0xC2B2AE35u;
    x ^= x >> 16;
    return static_cast<double>(x) * 0x1p-32 * smokePeriodM;
}

struct SmokeSlotValue {
    std::uint64_t stableId = 0;
    int slot = 0;
    double uM = 0, lifecycle = 0;
    bool operator==(const SmokeSlotValue&) const = default;
};

struct SmokeSlot {
    SmokeStatus status = SmokeStatus::InvalidInput;
    std::optional<SmokeSlotValue> value;
    bool operator==(const SmokeSlot&) const = default;
};

inline SmokeSlot smokeSlot(const FlowInput& f, int nozzle, int slot) {
    const auto phase = smokePhase(f);
    if (!phase.value)
        return {phase.status, std::nullopt};
    if (slot < 0 || slot >= 8 * f.density)
        return {};
    const auto id = smokeStableId(f.profile, f.internalBody, SmokeKind::Puff, nozzle, slot);
    if (!id)
        return {};
    const double distanceM = phase.value->wrappedM + smokePeriodM * slot / (8 * f.density) + smokeSeedOffsetM(*id);
    if (!std::isfinite(distanceM))
        return {};
    const double uM = smokeInletM + wrap(distanceM, smokePeriodM);
    const auto lifecycle = smokeLifecycle(uM);
    if (!lifecycle)
        return {};
    return {SmokeStatus::Ready, SmokeSlotValue{*id, slot, uM, *lifecycle}};
}
} // namespace vehicle::display
