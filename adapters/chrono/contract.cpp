#include "contract.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <numbers>
#include <set>
#include <stdexcept>
namespace vehicle_adapter::detail {
namespace {
void require(bool condition, const char* message) {
    if (!condition)
        throw std::invalid_argument(message);
}
void range(double value, double low, double high, const char* message) {
    require(std::isfinite(value) && value >= low && value <= high, message);
}
void finite(const Vector3& value) {
    for (double component : value)
        require(std::isfinite(component), "non-finite vector channel");
}
double number(std::string_view token, std::string_view key) {
    const std::string prefix = "option " + std::string(key) + ": ";
    const auto bad = [&](const char* message) -> std::invalid_argument {
        return std::invalid_argument(prefix + message);
    };
    if (token.empty())
        throw bad("empty numeric token");
    std::size_t i = 0;
    if (token[i] == '+' || token[i] == '-')
        ++i;
    std::size_t digits = 0;
    auto scanDigits = [&] {
        while (i < token.size() && token[i] >= '0' && token[i] <= '9') {
            ++i;
            ++digits;
        }
    };
    scanDigits();
    if (i < token.size() && token[i] == '.') {
        ++i;
        scanDigits();
    }
    if (digits == 0)
        throw bad("expected decimal number");
    if (i < token.size() && (token[i] == 'e' || token[i] == 'E')) {
        ++i;
        if (i < token.size() && (token[i] == '+' || token[i] == '-'))
            ++i;
        digits = 0;
        scanDigits();
        if (digits == 0)
            throw bad("missing exponent");
    }
    if (i != token.size())
        throw bad("numeric token contains trailing characters");
    if (token.front() == '+')
        token.remove_prefix(1);
    double value = 0;
    auto result = std::from_chars(token.data(), token.data() + token.size(), value);
    if (result.ec != std::errc{} || result.ptr != token.data() + token.size() || !std::isfinite(value))
        throw bad("numeric conversion overflow/underflow or invalid value");
    return value;
}
} // namespace
double checkedTargetTime(double timeS, double stepS) {
    require(std::isfinite(timeS) && std::isfinite(stepS) && stepS > 0, "time and positive step must be finite");
    const double target = timeS + stepS;
    require(std::isfinite(target) && target > timeS, "target time does not advance finitely");
    return target;
}
Plan validateConfig(const RunConfig& config) {
    range(config.durationS, 0, 60, "duration must be in (0,60] s");
    range(config.stepS, 0, 0.01, "step must be in (0,0.01] s");
    require(config.durationS > 0 && config.stepS > 0, "duration and step must be positive");
    const auto& s = config.schedule;
    range(s.throttleRampStartS, 0, config.durationS, "throttle-at outside [0,duration] s");
    range(s.throttleRampLengthS, 0, 60, "ramp length outside (0,60] s");
    require(s.throttleRampLengthS > 0, "ramp length must be positive");
    range(s.throttleFull, 0, 1, "throttle outside [0,1]");
    range(s.brakeFull, 0, 1, "brake outside [0,1]");
    range(s.steeringNormalized, -1, 1, "steering outside [-1,1], unit 1");
    for (double event : {s.brakeStartS, s.steerStartS})
        require(event == -1 || (std::isfinite(event) && event >= 0 && event <= config.durationS),
                "event time must be exactly -1 or in [0,duration] s");
    const double quotient = config.durationS / config.stepS;
    require(std::isfinite(quotient) && quotient >= 1 && quotient <= maxPublicSteps,
            "public step budget must be in [1,1000000]");
    auto steps = static_cast<std::size_t>(std::floor(quotient));
    if (steps * config.stepS > config.durationS)
        --steps;
    require(steps >= 1, "no planned accepted steps");
    checkedTargetTime(0, config.stepS);
    checkedTargetTime(steps * config.stepS, config.stepS);
    return {steps, steps * config.stepS, config.durationS - steps * config.stepS};
}
Options parseOptions(std::span<const std::string_view> args) {
    Options options;
    if (args.size() == 1 && args[0] == "--help") {
        options.help = true;
        return options;
    }
    std::set<std::string_view> seen;
    for (std::size_t i = 0; i < args.size(); ++i) {
        const auto key = args[i];
        if (!seen.insert(key).second)
            throw std::invalid_argument("duplicate option: " + std::string(key));
        double* destination = nullptr;
        auto& c = options.config;
        if (key == "--duration")
            destination = &c.durationS;
        else if (key == "--step")
            destination = &c.stepS;
        else if (key == "--throttle")
            destination = &c.schedule.throttleFull;
        else if (key == "--throttle-at")
            destination = &c.schedule.throttleRampStartS;
        else if (key == "--brake")
            destination = &c.schedule.brakeFull;
        else if (key == "--brake-at")
            destination = &c.schedule.brakeStartS;
        else if (key == "--steer")
            destination = &c.schedule.steeringNormalized;
        else if (key == "--steer-at")
            destination = &c.schedule.steerStartS;
        else if (key == "--output")
            destination = nullptr;
        else
            throw std::invalid_argument("unknown option: " + std::string(key));
        if (i + 1 >= args.size())
            throw std::invalid_argument("option " + std::string(key) + " requires a value");
        const auto value = args[++i];
        if (destination)
            *destination = number(value, key);
        else {
            if (value.empty() || value.starts_with("--"))
                throw std::invalid_argument("option --output requires a non-empty path");
            options.output = std::string(value);
        }
    }
    validateConfig(options.config);
    return options;
}
DriverRequest evaluateInputs(const DriverSchedule& s, double timeS) {
    DriverRequest request{};
    if (timeS >= s.throttleRampStartS)
        request.throttle = s.throttleFull * std::min(1.0, (timeS - s.throttleRampStartS) / s.throttleRampLengthS);
    if (s.brakeStartS != -1 && timeS >= s.brakeStartS)
        request.braking = s.brakeFull;
    if (s.steerStartS != -1 && timeS >= s.steerStartS)
        request.steeringNormalized = s.steeringNormalized;
    return request;
}
void validateKinematics(const Kinematics& k) {
    finite(k.positionWorldM);
    finite(k.velocityWorldMps);
    finite(k.velocityBodyMps);
    const auto& q = k.quaternionBw;
    validateUnitQuaternion(q);
    const double headingX = 1 - 2 * (q[2] * q[2] + q[3] * q[3]);
    const double headingY = 2 * (q[0] * q[3] + q[1] * q[2]);
    require(std::hypot(headingX, headingY) > 1e-12, "yaw projection undefined");
    require(std::isfinite(k.yawRad) && std::isfinite(k.speedNormMps) && k.speedNormMps >= 0, "invalid yaw or speed norm");
}
void validateWheelPoint(const Vector3& pointWorldM) {
    finite(pointWorldM);
    require(pointWorldM[0] > -flatPatchLengthM / 2 && pointWorldM[0] < flatPatchLengthM / 2 &&
                pointWorldM[1] > -flatPatchWidthM / 2 && pointWorldM[1] < flatPatchWidthM / 2,
            "wheel center outside open flat patch (-200,200)x(-40,40) m");
}
void validateUnitQuaternion(const std::array<double, 4>& q) {
    for (double component : q)
        require(std::isfinite(component), "non-finite quaternion");
    const double norm = std::hypot(std::hypot(q[0], q[1]), std::hypot(q[2], q[3]));
    require(std::abs(norm - 1) <= 1e-10, "quaternion norm outside tolerance");
}
double roadWheelAngleBodyRad(const Vector3& axleBody) {
    finite(axleBody);
    const double projection = std::hypot(axleBody[0], axleBody[1]);
    require(std::isfinite(projection) && projection > 1e-12, "road wheel angle projection undefined");
    double angle = std::atan2(-axleBody[0], axleBody[1]);
    if (angle >= std::numbers::pi / 2)
        angle -= std::numbers::pi;
    if (angle < -std::numbers::pi / 2)
        angle += std::numbers::pi;
    return angle;
}
TireReportDiagnostic diagnoseTireReport(const Vector3& forceWorldN, const Vector3& pointWorldM,
                                        const Vector3& momentAtPointWorldNm, const Vector3& refWorldM) {
    finite(forceWorldN);
    finite(pointWorldM);
    finite(momentAtPointWorldNm);
    finite(refWorldM);
    Vector3 leverM{};
    for (std::size_t i = 0; i < 3; ++i)
        leverM[i] = pointWorldM[i] - refWorldM[i];
    finite(leverM);
    // Already world F/P/M. Transfer the report once, solely for diagnostics.
    Vector3 moment{
        momentAtPointWorldNm[0] + (leverM[1] * forceWorldN[2] - leverM[2] * forceWorldN[1]),
        momentAtPointWorldNm[1] + (leverM[2] * forceWorldN[0] - leverM[0] * forceWorldN[2]),
        momentAtPointWorldNm[2] + (leverM[0] * forceWorldN[1] - leverM[1] * forceWorldN[0])};
    finite(moment);
    return {forceWorldN[2], moment};
}
void validateCandidate(const Snapshot& c, double previousTimeS, double targetTimeS) {
    require(std::isfinite(c.timeS) && c.timeS > previousTimeS, "backend time did not advance finitely");
    const double tolerance = 64 * std::numeric_limits<double>::epsilon() * std::max(1.0, std::abs(targetTimeS));
    require(std::abs(c.timeS - targetTimeS) <= tolerance, "backend time differs from target");
    validateKinematics(c.kinematics);
    for (double angle : c.frontWheelAngleBodyRad)
        require(std::isfinite(angle) && angle >= -std::numbers::pi / 2 && angle < std::numbers::pi / 2,
                "invalid front wheel angle");
    for (const auto& wheel : c.wheels) {
        require(std::isfinite(wheel.axleSpeedRadS) && std::isfinite(wheel.supportWorldZN), "invalid wheel channel");
        finite(wheel.tireMomentAboutRefWorldNm);
    }
    if (c.duBodyDtMps2)
        require(std::isfinite(*c.duBodyDtMps2), "non-finite accepted velocity derivative");
}
} // namespace vehicle_adapter::detail
