#pragma once

#include "prototype_session_config.hpp"
#include <cstddef>
#include <memory>
#include <vector>

namespace vehicle::prototype_io::session_detail {
using dynamic_io::Json;

std::vector<double> readNumbers(const Json& json, std::size_t expected = 0);
component::Range readRange(const Json& json);
component::SourceRecord readSource(const Json& json);
component::SourceRecord derivedSource(component::SourceRecord source, std::string unit,
                                      std::string frame, std::string referencePoint,
                                      std::string domainReference, std::size_t rangeCount = 1);

app::PrototypeSessionDefinition mechanicalSession(const Json& config, std::string_view definitionBytes,
                                                  const component::SourceRecord& baseSource);
std::shared_ptr<const prototype::StagePortSet> powertrainPorts(const Json& config,
                                                               const component::SourceRecord& baseSource);
void attachJoint(const Json& config, app::PrototypeSessionDefinition& session);
} // namespace vehicle::prototype_io::session_detail
