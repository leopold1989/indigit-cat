#include "../adapters/cycle/cycle_import.hpp"
#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {
using namespace vehicle::cycle;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

void near(double actual, double expected, const std::string& message) {
    // Fixed 1 J / 1 m / 1 s scale for near-zero values, not selected after a run.
    const double error = std::abs(actual - expected) / std::max(1.0, std::abs(expected));
    require(std::isfinite(actual) && error <= 1e-10,
            message + ": actual=" + std::to_string(actual) + " expected=" + std::to_string(expected));
}

template <class Exception, class F>
void throws(F action, const std::string& message) {
    try {
        action();
    } catch (const Exception&) {
        return;
    }
    throw std::runtime_error("expected exception: " + message);
}

void constantSpeedAnalytic() {
    const SpeedTrace trace{{37, 38, 43, 49}, {20, 20, 20, 20}};
    const RoadLoad load{80, 3, 0.4, 1500};
    const double expected = (80 + 3 * 20 + 0.4 * 20 * 20) * 20 * 12;
    const auto e = tractiveEnergy(trace, load);
    near(e.positiveJ, expected, "constant-speed wheel energy");
    near(e.negativeJ, 0, "no negative energy");
    near(e.distanceM, 240, "exact constant-speed distance");
    near(e.durationS, 12, "duration excludes time origin");
    near(e.positiveJPerM, expected / 240, "positive energy per distance");
    const auto negative = tractiveEnergy(trace, {-80, -3, -0.4, 1500});
    near(negative.positiveJ, 0, "negative finite coefficients accepted");
    near(negative.negativeJ, -expected, "signed road load retained");
    const auto free = tractiveEnergy(trace, {0, 0, 0, 1500});
    near(free.positiveJ, 0, "zero road load");
    near(free.negativeJ, 0, "zero negative road load");
}

void inertiaOnlyTrapezoid() {
    // 4 s acceleration, 5 s cruise, 4 s deceleration, with rest at both ends.
    const SpeedTrace trace{{-5, -3, 1, 6, 10, 12}, {0, 0, 25, 25, 0, 0}};
    const RoadLoad load{0, 0, 0, 1500};
    const double kinetic = 0.5 * 1500 * 25 * 25;
    const auto e = tractiveEnergy(trace, load);
    near(e.positiveJ, kinetic, "inertia gain is half m v squared");
    near(e.negativeJ, -kinetic, "inertia loss is minus half m v squared");
    near(e.distanceM, 225, "exact trapezoid distance");
    near(e.durationS, 17, "rest intervals contribute duration");
    near(e.positiveJPerM, kinetic / 225, "positive inertia per distance");
    const auto repeat = tractiveEnergy(trace, load);
    require(repeat.positiveJ == e.positiveJ && repeat.negativeJ == e.negativeJ &&
                trace.speedMps == std::vector<double>({0, 0, 25, 25, 0, 0}),
            "evaluation is repeatable and does not mutate inputs");
}

void powerSignChangeAnalytic() {
    const SpeedTrace trace{{7, 17}, {30, 10}};
    const RoadLoad load{100, 10, 2, 500};
    // Independent oracle: bracket = 2*v^2+10*v-900. Find its positive
    // root by bisection (not production's quadratic solver). The primitive
    // in speed is Q(v) = v^4/2 + 10*v^3/3 - 450*v^2, and dt=dv/(-2).
    long double lo = 10, hi = 30;
    for (int i = 0; i < 100; ++i) {
        const long double v = (lo + hi) / 2;
        if (2 * v * v + 10 * v - 900 > 0)
            hi = v;
        else
            lo = v;
    }
    const long double root = (lo + hi) / 2;
    const auto q = [](long double v) { return v * v * (v * v / 2 + 10 * v / 3 - 450); };
    const double positive = static_cast<double>((q(root) - q(30)) / -2);
    const double negative = static_cast<double>((q(10) - q(root)) / -2);
    require(positive > 0 && negative < 0, "oracle has both signs");
    const auto e = tractiveEnergy(trace, load);
    near(e.positiveJ, positive, "deceleration positive segment");
    near(e.negativeJ, negative, "deceleration negative segment");
    near(e.distanceM, 200, "deceleration distance");

    // Two interior roots, allowed by finite signed EPA coefficients:
    // a=1, m=1, bracket=(v-2)*(v-4). Independent known-root primitive.
    const SpeedTrace two{{0, 4}, {1, 5}};
    const auto primitive = [](double v) { return 4 * v * v - 2 * v * v * v + v * v * v * v / 4; };
    const double pos = primitive(2) - primitive(1) + primitive(5) - primitive(4);
    const double neg = primitive(4) - primitive(2);
    const auto roots = tractiveEnergy(two, {7, -6, 1, 1});
    near(roots.positiveJ, pos, "two-root positive energy");
    near(roots.negativeJ, neg, "two-root negative energy");
    const auto inverted = tractiveEnergy(two, {-9, 6, -1, 1});
    near(inverted.positiveJ, -neg, "negative quadratic leading coefficient");
    near(inverted.negativeJ, -pos, "negative quadratic negative segments");

    // Linear bracket 2*(v-3), constant zero bracket and a repeated root.
    const auto linearPrimitive = [](double v) { return 2 * v * v * v / 3 - 3 * v * v; };
    const auto linear = tractiveEnergy(two, {-7, 2, 0, 1});
    near(linear.positiveJ, linearPrimitive(5) - linearPrimitive(3), "linear-root positive");
    near(linear.negativeJ, linearPrimitive(3) - linearPrimitive(1), "linear-root negative");
    const auto zero = tractiveEnergy(two, {-1, 0, 0, 1});
    near(zero.positiveJ, 0, "identically zero bracket positive");
    near(zero.negativeJ, 0, "identically zero bracket negative");
    const auto repeatedPrimitive = [](double v) { return v * v * v * v / 4 - 2 * v * v * v + 4.5 * v * v; };
    const auto repeated = tractiveEnergy(two, {8, -6, 1, 1});
    near(repeated.positiveJ, repeatedPrimitive(5) - repeatedPrimitive(1), "repeated quadratic root");
    near(repeated.negativeJ, 0, "repeated root does not change sign");
    const auto endpoint = tractiveEnergy({{0, 2}, {4, 0}}, {10, 0, 1, 5});
    near(endpoint.positiveJ, 32, "zero-speed double root at endpoint");
    near(endpoint.negativeJ, 0, "endpoint root not an interior sign change");
}

void domainRejects() {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    const double inf = std::numeric_limits<double>::infinity();
    const RoadLoad load{1, 2, 3, 1000};
    for (const auto& trace : {SpeedTrace{{}, {}}, SpeedTrace{{0}, {1}}, SpeedTrace{{0, 1}, {1}},
                              SpeedTrace{{0, 0}, {1, 1}}, SpeedTrace{{1, 0}, {1, 1}},
                              SpeedTrace{{0, nan}, {1, 1}}, SpeedTrace{{0, inf}, {1, 1}},
                              SpeedTrace{{0, 1}, {-1, 1}}, SpeedTrace{{0, 1}, {nan, 1}},
                              SpeedTrace{{0, 1}, {inf, 1}}, SpeedTrace{{0, 1}, {0, 0}}})
        throws<std::invalid_argument>([&] { tractiveEnergy(trace, load); }, "invalid domain trace");
    const SpeedTrace trace{{0, 1}, {1, 1}};
    for (const auto& bad : {RoadLoad{nan, 0, 0, 1}, RoadLoad{0, inf, 0, 1}, RoadLoad{0, 0, nan, 1},
                            RoadLoad{0, 0, 0, nan}, RoadLoad{0, 0, 0, inf}, RoadLoad{0, 0, 0, 0},
                            RoadLoad{0, 0, 0, -1}})
        throws<std::invalid_argument>([&] { tractiveEnergy(trace, bad); }, "invalid road-load parameter");
    throws<std::overflow_error>(
        [&] { tractiveEnergy({{0, 1}, {1e308, 1e308}}, {0, 0, 1e308, 1}); },
        "unrepresentable result must fail explicitly");
}

void importRejects() {
    struct BadInput {
        std::string_view text;
        std::size_t line;
    };
    constexpr BadInput bad[]{{"Time Speed\n0 0\n1 10\n", 2},
                             {"Time Speed (mph)\n0 1\n0 2\n", 3},
                             {"Time Speed (mph)\n1 1\n0 2\n", 3},
                             {"Time Speed (mph)\n0 -1\n1 2\n", 2},
                             {"Time Speed (mph)\n0 nan\n1 2\n", 2},
                             {"Time Speed (mph)\nNaN 0\n1 2\n", 2},
                             {"Time Speed (mph)\n0 INF\n1 2\n", 2},
                             {"Time Speed (mph)\n-Infinity 0\n1 2\n", 2},
                             {"Time Speed (mph)\n0 1e999\n1 2\n", 2},
                             {"Time Speed (mph)\n0 0\n", 3},
                             {"Time Speed (mph)\n", 2},
                             {"", 1},
                             {"0 0\nTime Speed (mph)\n1 2\n", 1},
                             {"Time Speed (mph)\n0 1 2\n1 2\n", 2},
                             {"Time Speed (mph)\n0,1\n1 2\n", 2},
                             {"Time Speed (mph)\n0 nope\n1 2\n", 2},
                             {"Time Speed (mph)\n0x 1\n1 2\n", 2},
                             {"Time Speed (mph)\n0 1\nfooter\n", 3},
                             {"Time Speed (mph)\n0 +-1\n1 2\n", 2},
                             {"Time Speed (mph and km/h)\n0 0\n1 2\n", 1},
                             {"Time Speed (mph)\nTime Speed (km/h)\n0 0\n1 2\n", 2},
                             {"Time Speed (xmph)\n0 0\n1 2\n", 2}};
    for (const auto& input : bad) {
        bool rejected = false;
        try {
            parseCycle(input.text);
        } catch (const std::invalid_argument& e) {
            rejected = true;
            require(std::string(e.what()).find("line " + std::to_string(input.line) + ":") != std::string::npos,
                    "import error identifies the offending line");
        }
        require(rejected, "malformed import rejected: " + std::string(input.text));
    }
    const auto mph = parseCycle("- Information: synthetic test only\r\nTime(s)\tSpeed(MPH)\r\n"
                                "  +0\t0 \r\n+1 10\r\n2\t20\r\n");
    require(mph.timeS.size() == 3, "valid CRLF sample");
    near(mph.speedMps[1], 4.4704, "mph conversion");
    near(mph.speedMps[2], 8.9408, "mph second speed");
    const auto kph = parseCycle("Synthetic\nTime (s) Speed (KM/H)\n0 36\n1 72");
    near(kph.speedMps[0], 10, "km/h conversion");
    near(kph.speedMps[1], 20, "km/h conversion without final newline");

    const auto imported = importCycle(VEHICLE_CYCLE_SAMPLE);
    std::ifstream in(VEHICLE_CYCLE_SAMPLE, std::ios::binary);
    const std::string bytes{std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
    require(imported.fileSha256 == vehicle::common::sha256(bytes), "hash covers original fixture bytes");
    require(imported.fileSha256 != vehicle::common::sha256(bytes + "\r\n"), "hash retains line endings");
    near(imported.trace.speedMps[0], 4.4704, "file import converts speed");
    throws<std::runtime_error>(
        [] { importCycle(std::filesystem::path(VEHICLE_CYCLE_SAMPLE) / "missing-cycle.txt"); },
        "unreadable file is not a default cycle");
    throws<std::runtime_error>(
        [] { importCycle(std::filesystem::path(VEHICLE_CYCLE_SAMPLE).parent_path()); },
        "directory read failure is not an empty cycle");
    domainRejects();
}

struct Case {
    std::string_view name;
    void (*run)();
};
constexpr Case cases[]{{"cycle.constant_speed_analytic", constantSpeedAnalytic},
                       {"cycle.inertia_only_trapezoid", inertiaOnlyTrapezoid},
                       {"cycle.power_sign_change_analytic", powerSignChangeAnalytic},
                       {"cycle.import_rejects", importRejects}};
} // namespace

int main(int argc, char** argv) {
    int failures = 0;
    bool selected = false;
    for (const auto& c : cases) {
        if (argc == 2 && c.name != argv[1])
            continue;
        selected = true;
        try {
            c.run();
            std::cout << "PASS " << c.name << '\n';
        } catch (const std::exception& e) {
            ++failures;
            std::cerr << "FAIL " << c.name << ": " << e.what() << '\n';
        }
    }
    if (!selected) {
        std::cerr << "Unknown cycle test\n";
        return 2;
    }
    return failures ? 1 : 0;
}
