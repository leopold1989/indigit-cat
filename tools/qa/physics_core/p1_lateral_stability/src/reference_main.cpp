#include "analytic_csv.hpp"

#include <fstream>
#include <iostream>
#include <stdexcept>

// Standalone piecewise-constant reference. It does not link the vehicle library.

int main(int argc, char** argv) {
    try {
        if (argc != 2) {
            std::cerr << "usage: p1_lateral_reference <analytic.csv>\n";
            return 2;
        }
        std::ofstream out(argv[1]);
        if (!out) {
            std::cerr << "cannot write " << argv[1] << '\n';
            return 1;
        }
        p1out::writeAnalyticCsv(out);
        std::cout << "reference_only=1 calls_lateral_advance=0 file=" << argv[1] << '\n';
        return out ? 0 : 1;
    } catch (const std::exception& error) {
        std::cerr << "reference failed: " << error.what() << '\n';
        return 1;
    }
}
