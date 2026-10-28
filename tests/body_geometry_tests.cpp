#include "vehicle/neutral_body.hpp"
#include <iostream>
#include <stdexcept>

int main() {
    namespace d = vehicle::display;
    try {
        std::size_t quads = 0, windows = 0;
        d::visitNeutralBodyPatches([&](const char*, int rows, int columns, auto surface, bool window = false, bool = false) {
            quads += rows * columns;
            if (window)
                windows += rows * columns;
            for (int i = 0; i <= rows; ++i)
                for (int j = 0; j <= columns; ++j) {
                    const auto p = surface(double(i) / rows, double(j) / columns);
                    if (!std::isfinite(p.x + p.y + p.z) || std::abs(p.x) > 2.4 || std::abs(p.y) > 1.1 || p.z < .24 || p.z > 1.5)
                        throw std::runtime_error("master patch scale or finite invariant");
                }
        });
        // Independently count the pre-extraction Qt patch schedule.
        if (quads != 48 * (40 + 48) + 32 * 96 + 44 * 28 + 2 * 26 * 28 + 4 * 28 * 18 + 2 * 16 * 48 || windows != 2 * 26 * 28 + 4 * 28 * 18)
            throw std::runtime_error("Qt baseline patch schedule changed");
        std::cout << quads << " shell quads; " << windows << " glass quads\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
