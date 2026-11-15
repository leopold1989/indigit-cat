#pragma once

#include "vehicle/prototype_application.hpp"
#include <filesystem>

namespace vehicle::app {
inline constexpr std::string_view prototypeRecordingSchema = "prototype-session-journal-1";
inline constexpr std::string_view prototypeManifestSchema = "prototype-session-manifest-1";

class PrototypeJournal final {
  public:
    PrototypeJournal(PrototypeFrozenIdentity, std::size_t capacity,
                     testing::PrototypeJournalHook = {});
    ~PrototypeJournal();
    PrototypeJournal(PrototypeJournal&&) noexcept;
    PrototypeJournal& operator=(PrototypeJournal&&) noexcept;
    PrototypeJournal(const PrototypeJournal&) = delete;
    void append(std::shared_ptr<const PrototypeSnapshot>, bool completesRun = false);
    const PrototypeFrozenIdentity& identity() const;
    const std::vector<std::shared_ptr<const PrototypeSnapshot>>& samples() const;
    bool sealed() const;
    std::string bytes() const;
    std::string manifest() const;
    std::string manifest(const std::string& csvFile, std::uint64_t csvBytes,
                         const std::string& csvSha256) const;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

struct PrototypeExportSummary {
    std::filesystem::path csv, manifest;
    std::uint64_t rows{}, csvBytes{};
    std::string csvSha256;
};
std::filesystem::path prototypeManifestPathFor(const std::filesystem::path&);
PrototypeExportSummary exportPrototypeCompleted(PrototypeInteractiveSession&,
                                                const std::filesystem::path&);
namespace testing {
enum class PrototypeIoPhase { InitialWrite,
                              AcceptedWrite,
                              Flush,
                              Close,
                              ManifestWrite,
                              ManifestPublish };
using PrototypeIoHook = std::function<void(PrototypeIoPhase, std::uint64_t)>;
PrototypeExportSummary exportPrototypeCompleted(PrototypeInteractiveSession&,
                                                const std::filesystem::path&,
                                                const PrototypeIoHook&);
} // namespace testing
} // namespace vehicle::app
