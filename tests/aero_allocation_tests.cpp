#include "aero_import.hpp"
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <iterator>
#include <new>
#include <stdexcept>

namespace {
bool guardAllocation = false;
}
// Fault injection prevents the regression itself from exhausting host memory.
void* operator new(std::size_t size) {
    if (guardAllocation && size >= 1024 * 1024)
        throw std::bad_alloc();
    if (void* p = std::malloc(size ? size : 1))
        return p;
    throw std::bad_alloc();
}
void operator delete(void* p) noexcept {
    std::free(p);
}
void operator delete(void* p, std::size_t) noexcept {
    std::free(p);
}
int main() {
    try {
        std::ifstream input(VEHICLE_AERO_EXAMPLE, std::ios::binary);
        if (!input)
            throw std::runtime_error("fixture unavailable");
        std::string text{std::istreambuf_iterator<char>(input), {}};
        std::string axis;
        for (int i = 0; i < 128; ++i)
            axis += (i ? "," : "") + std::to_string(i);
        for (const auto key : {"speed_axis_m_s=", "beta_axis_rad=", "ride_height_axis_m="}) {
            const auto begin = text.find(key) + std::char_traits<char>::length(key);
            text.replace(begin, text.find('\n', begin) - begin, axis);
        }
        guardAllocation = true;
        bool rejected = false;
        try {
            (void)vehicle::aero::parseAeroMap(text);
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        guardAllocation = false;
        if (!rejected)
            throw std::runtime_error("incomplete grid was accepted");
        std::cout << "incomplete grid rejected before amplified allocation\n";
        return 0;
    } catch (const std::exception& error) {
        guardAllocation = false;
        std::cerr << "grid must reject before allocating coefficient product: " << error.what() << '\n';
        return 1;
    }
}
