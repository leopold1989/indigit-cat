#pragma once

#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include "vehicle/workbench_session.hpp"
#include "vehicle/common/io.hpp"
#include "strict_json.hpp"
#include <sstream>
#include <type_traits>

// Recording only. The worker calls this while the original typed prefix is retained.
namespace vehicle::app::recording {
namespace j = dynamic_io;
using J = j::Json;
inline constexpr std::size_t supplementLimit = 16777216; // existing replay-cache byte bound
inline void require(bool value, const char* message) {
    if (!value)
        throw std::runtime_error(message);
}
inline std::string nativeText(std::string value) {
#ifdef _WIN32
    std::string result;
    result.reserve(value.size());
    for (const char c : value) {
        if (c == '\n')
            result += '\r'; // same translation as the existing text-mode CSV files
        result += c;
    }
    return result;
#else
    return value;
#endif
}
inline J demoColumns(const std::string& prefix, bool electric) {
    const auto end = prefix.size() - 1;
    const auto begin = prefix.rfind('\n', end - 1);
    const auto header = prefix.substr(begin == std::string::npos ? 0 : begin + 1, end - (begin == std::string::npos ? 0 : begin + 1));
    std::vector<J> columns;
    std::istringstream input(header);
    std::string name;
    while (std::getline(input, name, ',')) {
        J item;
        item.object["name"] = J::string(name);
        const bool flag = name == "aero_beta_defined" || name == "aero_interval_defined" ||
                          name == "aero_lateral_unapplied" || name == "aero_hold_endpoint_beta_defined";
        const bool integer = name == "gear" || name == "shift_phase" || name == "internal_substeps" ||
                             name == "aero_lookup_warnings" || name == "aero_step_warnings" ||
                             name == "aero_lateral_unapplied_reason" || name == "aero_hold_endpoint_warnings";
        const bool engine = name == "gear" || name == "shift_phase" || name == "boost_fraction" ||
                            name == "engine_K" || name == "engine_heat_W" || name == "engine_cooling_W" ||
                            name == "engine_torque_factor";
        item.object["type"] = J::string(flag ? "bool" : integer        ? "uint"
                                                    : name == "time_s" ? "time"
                                                                       : "number");
        item.object["optional"] = J::flag(electric && engine);
        columns.push_back(std::move(item));
    }
    return J::list(std::move(columns));
}
template <class Writer, class Config, class Select>
J demo(const Config& config, const auto& frames, Select select) {
    std::ostringstream stream;
    Writer writer(stream, config);
    const auto prefix = stream.str();
    J side;
    side.object["header"] = J::string(nativeText(prefix));
    stream.str("");
    std::vector<J> rows;
    for (const auto& frame : frames) {
        writer.write(select(*frame));
        auto row = nativeText(stream.str());
        require(row.size() <= common::csvLineByteLimit, "CSV row exceeds existing 64 KiB line bound");
        rows.push_back(J::string(std::move(row)));
        stream.str("");
    }
    writer.close();
    side.object["rows"] = J::list(std::move(rows));
    side.object["columns"] = demoColumns(prefix, false);
    return side;
}
inline J supplement(const WorkbenchRequest& input, const auto& frames, const std::string& session,
                    std::uint64_t batch, const std::string& payloadHash,
                    const std::vector<AuditEvent>& events = {}) {
    require(!frames.empty() && frames.size() <= 128, "Recording prefix must be 1..128 samples");
    const auto& first = *frames.front();
    const auto& last = *frames.back();
    std::vector<RunRequest> inputs;
    std::visit([&](const auto& value) {
        using T = std::decay_t<decltype(value)>;
        if constexpr (std::is_same_v<T, RunRequest>)
            inputs.push_back(value);
        else if constexpr (std::is_same_v<T, PairRequest>) {
            const auto pair = preparePairRequests(value);
            inputs.assign(pair.begin(), pair.end());
        }
    },
               input.input);
    std::vector<J> sides;
    for (std::size_t n = 0; n < first.sides.size(); ++n) {
        J side, manifest;
        const auto& actual = first.sides[n];
        if (first.model == WorkbenchModel::Dynamic) {
            require(first.dynamicIdentity.has_value() && actual.acceptedRecording.has_value(), "Dynamic accepted recording identity missing");
            const auto& id = *first.dynamicIdentity;
            side.object["header"] = J::string(dynamicRecordingHeader(id, *actual.acceptedRecording));
            side.object["columns"] = j::parse(dynamicRecordingColumns());
            std::vector<J> rows;
            for (const auto& frame : frames) {
                require(frame->generation == first.generation && frame->dynamicIdentity->canonicalSha256 == id.canonicalSha256,
                        "Dynamic recording changed generation/configuration");
                require(frame->sides[n].acceptedRecording.has_value(), "Missing true pre-control accepted recording");
                auto row = dynamicRecordingRow(*frame->sides[n].acceptedRecording);
                require(row.size() <= common::csvLineByteLimit, "Dynamic CSV row exceeds existing line bound");
                rows.push_back(J::string(std::move(row)));
            }
            side.object["rows"] = J::list(std::move(rows));
            manifest = j::parse(dynamicRecordingManifest(id, *last.sides[n].acceptedRecording));
        } else {
            require(n < inputs.size(), "Recording has no frozen per-side input");
            auto frozen = inputs[n];
            if (frozen.extendedModel)
                side = demo<storage::ExtendedCsvWriter>(frozen.extended, frames, [n](const auto& f) -> const ExtendedSnapshot& { return *f.sides[n].extended; });
            else
                side = demo<storage::CsvWriter>(frozen.config, frames, [n](const auto& f) -> const Snapshot& { return f.sides[n].motion; });
            side.object["columns"] = demoColumns([&] {
                std::ostringstream text;
                if (frozen.extendedModel) {
                    storage::ExtendedCsvWriter w(text, frozen.extended);
                    w.close();
                } else {
                    storage::CsvWriter w(text, frozen.config);
                    w.close();
                }
                return text.str();
            }(),
                                                 frozen.extendedModel && actual.powertrain == Powertrain::Electric);
            frozen.stopAfterSteps = last.acceptedStep;
            auto m = describe(frozen, "desktop");
            m.options = frozenOptions(frozen);
            m.events = events;
            m.executionStatus = last.status == WorkbenchStatus::Completed ? "completed" : "partial (exported before completion)";
            m.replayable = true;
            m.replayNote = "frozen SI config and accepted-step prefix; command events are audit only";
            manifest = j::parse(renderManifest(m));
        }
        require(side.at("header").str().size() <= common::metadataByteLimit, "Recording header exceeds existing metadata bound");
        side.object["manifest"] = std::move(manifest); // template, never a published CSV manifest
        side.object["id"] = J::string(actual.id);
        side.object["powertrain"] = J::string(actual.powertrain == Powertrain::Electric ? "electric" : "combustion");
        side.object["statusMapping"] = J::string("identity");
        std::vector<J> acceptedStatuses;
        for (const auto& frame : frames) {
            const auto& value = frame->sides[n];
            const auto state = value.acceptedRecording ? value.acceptedRecording->motion.status : value.motion.status;
            const char* name = nullptr;
            switch (state) {
            case RunStatus::Ready:
                name = "ready";
                break;
            case RunStatus::Running:
                name = "running";
                break;
            case RunStatus::Paused:
                name = "paused";
                break;
            case RunStatus::Completed:
                name = "completed";
                break;
            case RunStatus::Failed:
                name = "failed";
                break;
            }
            acceptedStatuses.push_back(J::string(name));
        }
        side.object["acceptedStatuses"] = J::list(std::move(acceptedStatuses));
        std::vector<J> quantities;
        for (const auto& q : actual.quantities) {
            J metadata;
            metadata.object["name"] = J::string(q.name);
            metadata.object["unit"] = J::string(q.unit);
            metadata.object["frame"] = J::string(q.frame);
            metadata.object["point"] = q.point ? J::string(*q.point) : J{};
            if (!q.point)
                metadata.object["point"].kind = J::Kind::Null;
            metadata.object["pointUnavailableReason"] = J::string(q.pointUnavailableReason);
            metadata.object["meaning"] = J::string(q.meaning);
            metadata.object["unavailableReason"] = J::string(q.unavailableReason);
            quantities.push_back(std::move(metadata));
        }
        side.object["quantities"] = J::list(std::move(quantities));
        sides.push_back(std::move(side));
    }
    J out;
    out.object["format"] = J::string("qt-csv-supplement-2");
    out.object["sessionId"] = J::string(session);
    out.object["generation"] = J::integer(first.generation);
    out.object["batchSequence"] = J::integer(batch);
    out.object["firstAcceptedStep"] = J::integer(first.acceptedStep);
    out.object["lastAcceptedStep"] = J::integer(last.acceptedStep);
    out.object["sampleCount"] = J::integer(frames.size());
    out.object["payloadSha256"] = J::string(payloadHash);
    out.object["sides"] = J::list(std::move(sides));
    return out;
}
inline std::string finalize(const WorkbenchRequest& input, const WorkbenchSnapshot& frame,
                            const std::string& session, std::uint64_t batch,
                            const std::string& payloadHash, const J& request,
                            const std::vector<AuditEvent>& events = {}) {
    require(frame.status == WorkbenchStatus::Ready || frame.status == WorkbenchStatus::Paused ||
                frame.status == WorkbenchStatus::Completed,
            "CSV requires a stable nonfailed native boundary");
    require(frame.model != WorkbenchModel::Dynamic || frame.status == WorkbenchStatus::Completed,
            "dynamic CSV requires Completed");
    const auto name = request.at("csvFile").str();
    require(name.size() > 4 && name.ends_with(".csv") && name.size() <= 128 &&
                name.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-.:") == std::string::npos &&
                name.find(':') == std::string::npos && name.find("..") == std::string::npos,
            "CSV manifest filename must be a safe relative basename");
    const auto hash = request.at("csvSha256").str();
    require(hash.size() == 64 && hash.find_first_not_of("0123456789abcdef") == std::string::npos,
            "CSV hash must be exact SHA256");
    const auto bytes = request.at("csvBytes").uint64();
    require(bytes > 0 && bytes <= 2147483648ULL, "CSV byte count exceeds the existing package ceiling");
    const std::vector<std::shared_ptr<const WorkbenchSnapshot>> current{std::make_shared<const WorkbenchSnapshot>(frame)};
    const auto formatted = supplement(input, current, session, batch, payloadHash, events);
    for (const auto& side : formatted.at("sides").array) {
        if (side.at("id").str() != request.at("sideId").str())
            continue;
        auto manifest = side.at("manifest");
        manifest.object["csv_file"] = J::string(name);
        manifest.object["csv_bytes"] = J::integer(bytes);
        manifest.object["csv_sha256"] = J::string(hash);
        if (frame.model == WorkbenchModel::Dynamic)
            manifest.object["csv_rows"] = J::integer(frame.acceptedStep + 1);
        return j::compact(manifest) + '\n'; // native canonical JSON; same closed native fields
    }
    throw std::runtime_error("requested native side is absent");
}
} // namespace vehicle::app::recording
