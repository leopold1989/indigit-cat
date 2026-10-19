#pragma once
#include "contract.hpp"
#include <csignal>
#include <filesystem>
#include <iosfwd>
#include <memory>
namespace vehicle_adapter::detail {
enum class OutputFault { None,
                         Write,
                         Flush,
                         Close,
                         Rename };
bool moveNoReplace(const std::filesystem::path& source, const std::filesystem::path& target);
class ExclusivePartial {
  public:
    explicit ExclusivePartial(const std::filesystem::path& path);
    ~ExclusivePartial();
    ExclusivePartial(const ExclusivePartial&) = delete;
    ExclusivePartial& operator=(const ExclusivePartial&) = delete;
    std::ostream& stream();
    void close();

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
int runCli(std::span<const std::string_view> args, std::ostream& output, std::ostream& error,
           const volatile std::sig_atomic_t& cancelled, OutputFault fault = OutputFault::None);
} // namespace vehicle_adapter::detail
