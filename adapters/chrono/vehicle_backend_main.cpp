#include "offline_cli.hpp"
#include <csignal>
#include <iostream>
#include <string_view>
#include <vector>
namespace {
volatile std::sig_atomic_t cancelled = 0;
void interrupt(int) {
    cancelled = 1;
}
} // namespace
int main(int argc, char** argv) {
    std::signal(SIGINT, interrupt);
    std::vector<std::string_view> arguments;
    for (int i = 1; i < argc; ++i)
        arguments.emplace_back(argv[i]);
    return vehicle_adapter::detail::runCli(arguments, std::cout, std::cerr, cancelled);
}
