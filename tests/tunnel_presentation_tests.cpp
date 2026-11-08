#include "vehicle/tunnel_presentation.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace vehicle::display;
void require(bool value, const char* message) {
    if (!value)
        throw std::runtime_error(message);
}
bool near(double a, double b) {
    return std::abs(a - b) < 1e-10;
}
int main() {
    try {
        const std::array<double, 3> sourceOrigin{10, 20, 30}, displayOrigin{3, 4, 5};
        const auto origin = sourceToTunnelPoint(sourceOrigin, sourceOrigin, 2, displayOrigin);
        require(origin == displayOrigin, "source placement translates origin");
        const auto x = sourceToTunnelPoint({11, 20, 30}, sourceOrigin, 2, displayOrigin);
        const auto y = sourceToTunnelPoint({10, 21, 30}, sourceOrigin, 2, displayOrigin);
        const auto z = sourceToTunnelPoint({10, 20, 31}, sourceOrigin, 2, displayOrigin);
        require(x == std::array<double, 3>{1, 4, 5}, "source +X maps to scene -X");
        require(y == std::array<double, 3>{3, 2, 5}, "source +Y maps to scene -Y");
        require(z == std::array<double, 3>{3, 4, 7}, "source +Z maps to scene +Z");
        std::array<double, 3> dx{}, dy{}, dz{};
        for (int i = 0; i < 3; ++i) {
            dx[i] = x[i] - origin[i];
            dy[i] = y[i] - origin[i];
            dz[i] = z[i] - origin[i];
        }
        const std::array<double, 3> cross{dx[1] * dy[2] - dx[2] * dy[1], dx[2] * dy[0] - dx[0] * dy[2], dx[0] * dy[1] - dx[1] * dy[0]};
        require(near(cross[0], 0) && near(cross[1], 0) && near(cross[2], 4), "transformed XY cross product points +Z");
        require(cross[0] * dz[0] + cross[1] * dz[1] + cross[2] * dz[2] > 0, "source placement preserves handedness");
        require(!bodyInspectionAllowed(true, TunnelMode::MeasuredSlice, false), "measured tunnel hides current body inspection");
        require(!bodyInspectionAllowed(true, TunnelMode::RoadSimulation, true), "smoke-only tunnel hides current body inspection");
        require(bodyInspectionAllowed(true, TunnelMode::RoadSimulation, false) &&
                    bodyInspectionAllowed(false, TunnelMode::MeasuredSlice, true),
                "road and non-tunnel inspection retained");
        const double times[]{0, .1, .15};
        const auto cursor = traceCursor(times, .125);
        require(cursor && cursor->index == 1 && near(cursor->fraction, .5), "last partial RK step uses actual time");
        const auto end = traceCursor(times, 5);
        require(end && end->index == 2 && end->fraction == 0, "stopped traces never wrap through mask");
        require(!traceCursor({}, 0), "empty trace remains missing");
        require(near(fanVisualRate(0, 0), 0), "zero wind freezes");
        require(fanVisualRate(3, 4) > 0 && near(fanVisualRate(3, 4), fanVisualRate(5, 0)), "crosswind norm drives fan");
        require(fanVisualRate(10000, 0) <= 12, "visual rad/s bounded");
        FanPhase fan;
        require(near(fan.update(0, 5, 0), 0), "initial phase zero");
        const double a = fan.update(.1, 5, 0);
        require(a > 0 && near(fan.update(.1, 20, 0), a), "repeat paint and speed change do not jump");
        require(near(fan.update(.2, 0, 0), a), "zero wind freezes phase");
        const double b = fan.update(.3, 10, 0);
        require(near(b - a, .1 * fanVisualRate(10, 0)), "changed speed integrates only new interval");
        require(near(fan.update(0, 10, 0), 0), "time rollback resets");
        fan.reset();
        require(near(fan.update(4, 10, 0), 0), "reset establishes new origin");
        SliceClock clock;
        clock.advance(1);
        require(clock.timeS == 0, "paused independent clock");
        clock.playing = true;
        clock.advance(.25);
        require(near(clock.timeS, .25), "playing clock");
        clock.playing = false;
        clock.advance(10);
        require(near(clock.timeS, .25), "pause clock");
        clock.playing = true;
        clock.reset();
        require(clock.timeS == 0 && !clock.playing, "reset clock stops playback");
        FanPhase road, measured;
        road.update(0, 10, 0);
        measured.update(0, 30, 0);
        const double roadPhase = road.update(.5, 10, 0);
        measured.update(2, 30, 0);
        require(near(road.update(.5, 10, 0), roadPhase), "slice playback cannot advance road snapshot phase");
        require(near(fanVisualRate(-3, -4), fanVisualRate(3, 4)), "reverse flow magnitude");
        bool rejected = false;
        try {
            fanVisualRate(std::nan(""), 0);
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected, "missing fan input explicitly rejected");
        rejected = false;
        try {
            clock.advance(-1);
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected, "negative display elapsed explicitly rejected");
        std::cout << "tunnel presentation: all passed\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
