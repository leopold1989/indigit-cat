#include "scene_measured_slice.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/tunnel_presentation.hpp"

#include <cmath>
#include <iostream>
#include <locale>
#include <numeric>
#include <sstream>
#include <stdexcept>

namespace {
using vehicle::desktop::MeasuredSlice;
using vehicle::desktop::prepareMeasuredSlice;
using vehicle::flow_io::MeanFlow;
using vehicle::flow_io::TraceStatus;

void check(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}
bool near(double a, double b) {
    return std::abs(a - b) < 1e-12;
}

MeasuredSlice prepare(const std::shared_ptr<const MeanFlow>& field) {
    int checkpoints = 0;
    auto result = prepareMeasuredSlice(field, [&] {
        ++checkpoints;
        return false;
    });
    check(result && result->field == field && !field->sourceBytesVerified, "fixture ownership or provenance changed");
    check(result->traces.size() == 54 && checkpoints == 55, "seed or cancellation budget changed");
    return std::move(*result);
}

// A deterministic comparison record for the old and new worker implementations.
// The analytic and mask assertions below are independent of this digest.
void printDigest(const MeasuredSlice& slice) {
    std::ostringstream bytes;
    bytes.imbue(std::locale::classic());
    bytes << std::hexfloat << slice.displayScale << ' ' << slice.durationS << '\n';
    for (const auto& [x, z, speed] : slice.glyphs)
        bytes << "v " << x << ' ' << z << ' ' << speed << '\n';
    for (const auto& [x, z] : slice.maskedGlyphs)
        bytes << "m " << x << ' ' << z << '\n';
    for (const auto& trace : slice.traces) {
        check(!trace.points.empty() && trace.points.size() == trace.timesS.size() && trace.timesS.back() == trace.elapsedS, "trace samples lost their timestamps");
        bytes << "t " << static_cast<int>(trace.status) << ' ' << trace.elapsedS << '\n';
        for (std::size_t i = 0; i < trace.points.size(); ++i)
            bytes << trace.timesS[i] << ' ' << trace.points[i].x << ' ' << trace.points[i].z << '\n';
    }
    std::cout << vehicle::common::sha256(bytes.str()) << '\n';
}

void uniformFlow() {
    const auto field = std::make_shared<const MeanFlow>(
        std::vector<double>{0, 4}, std::vector<double>{0, 2}, std::vector<double>(4, 1),
        std::vector<double>(4, 0), std::vector<bool>(4, true));
    const auto slice = prepare(field);
    check(near(slice.displayScale, 1.3) && slice.durationS == 2, "uniform scale or time cap");
    check(slice.glyphs.size() == 4 && slice.maskedGlyphs.empty(), "uniform samples");
    for (std::size_t row = 0; row < 18; ++row) {
        const auto& first = slice.traces[3 * row];
        check(first.status == TraceStatus::Complete && first.elapsedS == 2, "uniform travel");
        for (std::size_t i = 0; i < first.points.size(); ++i)
            check(near(first.points[i].x, .08 + first.timesS[i]) && near(first.points[i].z, (row + .5) / 9.), "constant velocity trace");
        check(slice.traces[3 * row + 1].points.front().x == 2, "midfield seed");
        const auto& last = slice.traces[3 * row + 2];
        check(last.status == TraceStatus::OutsideDomain && near(last.points.front().x, 3.92), "outlet trace must stop");
    }
    for (const int stop : {1, 27, 54, 55}) {
        int count = 0;
        const auto partial = prepareMeasuredSlice(field, [&] { return ++count == stop; });
        check(!partial && count == stop, "cancelled candidate escaped or trace work continued");
    }
    printDigest(slice);
}
void masksAndZeroWind() {
    const auto masked = prepare(std::make_shared<const MeanFlow>(
        std::vector<double>{0, 1, 2}, std::vector<double>{0, 1}, std::vector<double>(6, 3),
        std::vector<double>(6, 4), std::vector<bool>{true, true, false, true, true, false}));
    check(masked.maskedGlyphs == std::vector<std::array<double, 2>>{{2, 0}, {2, 1}} && masked.glyphs.size() == 4, "mask order or coverage");
    check(masked.glyphs[2] == std::array<double, 3>{0, 1, 5}, "XZ speed magnitude or stride");
    check(masked.traces.back().status == TraceStatus::Masked && masked.traces.back().elapsedS == 0, "masked seed advanced");
    printDigest(masked);

    const auto still = prepare(std::make_shared<const MeanFlow>(
        std::vector<double>{0, 4}, std::vector<double>{0, 2}, std::vector<double>(4, 0),
        std::vector<double>(4, 0), std::vector<bool>(4, true), -4));
    check(near(still.displayScale, .7) && still.durationS == 1, "offset plane scale or still duration");
    for (const auto& trace : still.traces)
        check(trace.status == TraceStatus::Complete && trace.points.front().x == trace.points.back().x &&
                  trace.points.front().z == trace.points.back().z,
              "zero wind displaced a trace");
    printDigest(still);
}
void boundedPreview() {
    std::vector<double> x(193), z(65);
    std::iota(x.begin(), x.end(), 0.);
    std::iota(z.begin(), z.end(), 0.);
    const auto n = x.size() * z.size();
    const auto dense = prepare(std::make_shared<const MeanFlow>(std::move(x), std::move(z),
                                                                std::vector<double>(n, 200), std::vector<double>(n, 0), std::vector<bool>(n, true)));
    check(dense.glyphs.size() == 65 * 33 && dense.glyphs[66] == std::array<double, 3>{3, 2, 200}, "display decimation changed");
    const auto& trace = dense.traces.front();
    check(trace.status == TraceStatus::BudgetExceeded && trace.points.size() == 513 &&
              trace.elapsedS < dense.durationS && near(trace.elapsedS, .64),
          "trace step cap changed");
    const auto stopped = vehicle::display::traceCursor(trace.timesS, dense.durationS);
    check(stopped && stopped->index == 512 && stopped->fraction == 0, "truncated trace must not loop");
    printDigest(dense);
}
} // namespace

int main() {
    try {
        uniformFlow();
        masksAndZeroWind();
        boundedPreview();
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
