#include "vehicle/prototype_stage_ports.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <locale>
#include <set>
#include <sstream>

namespace vehicle::prototype {
namespace {
[[noreturn]] void fail(StagePortErrorCode c, std::string p, std::string r) {
    throw StagePortError(c, std::move(p), std::move(r));
}
void finite(double x) {
    if (!std::isfinite(x))
        fail(StagePortErrorCode::NonFinite, "stagePorts", "finite SI value required");
}
void required(std::string_view x) {
    if (x.empty() || x.size() > 1048576 || x.find('\0') != x.npos)
        fail(StagePortErrorCode::MissingMetadata, "source", "bounded nonempty text required");
}
bool hashValid(const std::string& s) {
    return s.size() == 64 && s.find_first_not_of("0123456789abcdef") == s.npos;
}
void scalar(const PortScalar& s) {
    finite(s.value);
    finite(s.timeDerivative);
    for (double v : s.stateGradient)
        finite(v);
}
bool zero(const PortScalar& s) {
    return s.value == 0 && s.timeDerivative == 0 && std::all_of(s.stateGradient.begin(), s.stateGradient.end(), [](double v) { return v == 0; });
}
void descriptor(PortEncoding& e, const StagePortDescriptor& d) {
    e.text(d.id);
    e.text(d.version);
    e.number(static_cast<int>(d.role));
    e.source(d.source);
    e.number(d.timeS.lo);
    e.number(d.timeS.hi);
    e.number(d.timeBreakpoints.size());
    for (double t : d.timeBreakpoints)
        e.number(t);
    for (bool b : d.drivenWheels)
        e.number(b);
    e.number(d.pointB.has_value());
    if (d.pointB)
        for (double v : *d.pointB)
            e.number(v);
    e.text(d.referencePointId);
    e.number(d.lossIds.size());
    for (const auto& id : d.lossIds)
        e.text(id);
}
} // namespace
std::string_view stagePortErrorName(StagePortErrorCode c) {
#define PE(x)                   \
    case StagePortErrorCode::x: \
        return #x
    switch (c) {
        PE(MissingMetadata);
        PE(InvalidSource);
        PE(InvalidUnits);
        PE(InvalidDomain);
        PE(NonFinite);
        PE(SourceIdentityMismatch);
        PE(InvalidAxes);
        PE(Shape);
        PE(MissingCell);
        PE(OutOfMap);
        PE(UnknownVoltage);
        PE(ConditionMismatch);
        PE(MissingNegativeTorqueMap);
        PE(NonPassiveMap);
        PE(DuplicateLoss);
        PE(UnsupportedNormalization);
        PE(UnsupportedRegeneration);
        PE(UnsupportedShaftTopology);
        PE(UnsupportedMode);
        PE(MissingIdleMap);
        PE(UnsupportedChemicalClosure);
        PE(OwnershipViolation);
        PE(StageIdentityMismatch);
        PE(DerivativeUnavailable);
        PE(ResourceLimit);
    }
#undef PE
    return "UnknownStagePortError";
}
StagePortError::StagePortError(StagePortErrorCode c, std::string p, std::string r)
    : std::invalid_argument(std::string(stagePortErrorName(c)) + ":" + p + ":" + r), code_(c), path_(std::move(p)), reason_(std::move(r)) {}
void PortEncoding::text(std::string_view s) {
    bytes += std::to_string(s.size()) + ":";
    bytes.append(s);
}
void PortEncoding::number(double v) {
    finite(v);
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s << std::setprecision(17) << (v == 0 ? 0. : v);
    text(s.str());
}
void PortEncoding::source(const component::SourceRecord& s) {
    text(component::sourceName(s.source.value()));
    for (const auto* p : {&s.sourceReference, &s.sourceHash, &s.applicableIdentity, &s.sourceVersion, &s.originalUnits, &s.siUnits, &s.conversionReference, &s.frame, &s.referencePoint, &s.quantityDefinition, &s.extractionDate, &s.licenseStatus, &s.uncertainty, &s.domainReference, &s.fixedConstraint})
        text(*p);
    number(s.valueRangeSI.size());
    for (const auto& r : s.valueRangeSI) {
        number(r.lo);
        number(r.hi);
    }
    number(s.calibration.has_value());
    if (s.calibration) {
        const auto& c = *s.calibration;
        for (const auto* p : {&c.method, &c.calibrationGroup, &c.calibrationHash, &c.holdoutGroup, &c.holdoutHash})
            text(*p);
        number(c.calibrationRuns.size());
        for (const auto& r : c.calibrationRuns)
            text(r);
        number(c.holdoutRuns.size());
        for (const auto& r : c.holdoutRuns)
            text(r);
    }
}
void validatePortSource(const component::SourceRecord& s) {
    if (!s.source)
        fail(StagePortErrorCode::MissingMetadata, "source.kind", "missing");
    switch (*s.source) {
    case component::Source::OfficialSpec:
    case component::Source::Measured:
    case component::Source::Calibrated:
    case component::Source::Estimated:
    case component::Source::Assumed:
        break;
    default:
        fail(StagePortErrorCode::InvalidSource, "source.kind", "unknown provenance");
    }
    for (const auto* p : {&s.sourceReference, &s.sourceHash, &s.applicableIdentity, &s.sourceVersion, &s.originalUnits, &s.siUnits, &s.conversionReference, &s.frame, &s.referencePoint, &s.quantityDefinition, &s.extractionDate, &s.licenseStatus, &s.uncertainty, &s.domainReference})
        required(*p);
    if (!hashValid(s.sourceHash))
        fail(StagePortErrorCode::InvalidSource, "source.hash", "SHA256 required");
    if (s.valueRangeSI.empty() || s.valueRangeSI.size() > 1000000)
        fail(StagePortErrorCode::InvalidDomain, "source.range", "missing or oversized");
    for (auto r : s.valueRangeSI) {
        finite(r.lo);
        finite(r.hi);
        if (r.lo > r.hi)
            fail(StagePortErrorCode::InvalidDomain, "source.range", "reversed");
    }
    if (*s.source == component::Source::Calibrated && !s.calibration)
        fail(StagePortErrorCode::MissingMetadata, "source.calibration", "missing");
    if (s.calibration) {
        const auto& c = *s.calibration;
        for (const auto* p : {&c.method, &c.calibrationGroup, &c.holdoutGroup})
            required(*p);
        if (!hashValid(c.calibrationHash) || !hashValid(c.holdoutHash) || c.calibrationGroup == c.holdoutGroup || c.calibrationHash == c.holdoutHash || c.calibrationRuns.empty() || c.holdoutRuns.empty())
            fail(StagePortErrorCode::InvalidSource, "source.calibration", "independent groups/runs required");
        std::set<std::string> runs;
        for (const auto& r : c.calibrationRuns) {
            required(r);
            if (!runs.insert(r).second)
                fail(StagePortErrorCode::InvalidSource, "source.calibrationRuns", "duplicate");
        }
        for (const auto& r : c.holdoutRuns) {
            required(r);
            if (!runs.insert(r).second)
                fail(StagePortErrorCode::InvalidSource, "source.holdoutRuns", "shared/duplicate run");
        }
    }
}
StagePortSet::StagePortSet(const std::vector<std::shared_ptr<const StagePortProvider>>& providers) {
    if (providers.empty() || providers.size() > 2)
        fail(StagePortErrorCode::ResourceLimit, "stagePorts.providers", "one drive and/or one wrench provider");
    std::set<StagePortRole> roles;
    std::set<std::string> losses, ids;
    PortEncoding e;
    e.text(stagePortContract);
    for (const auto& provider : providers) {
        if (!provider)
            fail(StagePortErrorCode::MissingMetadata, "stagePorts.provider", "missing");
        auto copy = provider->frozenCopy();
        if (!copy || copy->canonicalBytes().empty() || copy->canonicalBytes().size() > 67108864 || copy->canonicalBytes() != provider->canonicalBytes())
            fail(StagePortErrorCode::StageIdentityMismatch, "stagePorts.frozenCopy", "inconsistent frozen value");
        const auto d = copy->descriptor();
        required(d.id);
        required(d.version);
        validatePortSource(d.source);
        finite(d.timeS.lo);
        finite(d.timeS.hi);
        if (!(d.timeS.lo < d.timeS.hi))
            fail(StagePortErrorCode::InvalidDomain, "stagePorts.timeS", "nonempty finite interval required");
        switch (d.role) {
        case StagePortRole::WheelDrive:
            if (d.source.frame != "B" || d.source.siUnits != "1")
                fail(StagePortErrorCode::InvalidUnits, "stagePorts.drive.source", "dimensionless body-frame ownership contract required");
            if (d.pointB || !d.referencePointId.empty() || std::none_of(d.drivenWheels.begin(), d.drivenWheels.end(), [](bool b) { return b; }))
                fail(StagePortErrorCode::OwnershipViolation, "stagePorts.drive", "paired wheel torque owns explicit wheels only");
            break;
        case StagePortRole::BodyWrench:
            if (d.source.frame != "B" || d.source.siUnits != "N;N*m" || d.source.referencePoint != d.referencePointId)
                fail(StagePortErrorCode::InvalidUnits, "stagePorts.wrench.source", "SI body-frame force/moment at named point required");
            if (!d.pointB || d.referencePointId.empty() || std::any_of(d.drivenWheels.begin(), d.drivenWheels.end(), [](bool b) { return b; }))
                fail(StagePortErrorCode::OwnershipViolation, "stagePorts.wrench", "fixed body point required");
            for (double v : *d.pointB)
                finite(v);
            break;
        default:
            fail(StagePortErrorCode::OwnershipViolation, "stagePorts.role", "unknown");
        }
        if (!roles.insert(d.role).second || !ids.insert(d.id).second)
            fail(StagePortErrorCode::OwnershipViolation, "stagePorts.owner", "duplicate role/id");
        double previous = d.timeS.lo;
        for (double t : d.timeBreakpoints) {
            finite(t);
            if (!(t > previous && t < d.timeS.hi))
                fail(StagePortErrorCode::InvalidDomain, "stagePorts.breakpoints", "strict interior order");
            previous = t;
        }
        for (const auto& id : d.lossIds) {
            required(id);
            if (!losses.insert(id).second)
                fail(StagePortErrorCode::DuplicateLoss, "stagePorts.lossIds", id);
        }
        descriptor(e, d);
        e.text(copy->canonicalBytes());
        descriptors_.push_back(d);
        providerBytes_.push_back(copy->canonicalBytes());
        providers_.push_back(std::move(copy));
    }
    canonical_ = std::move(e.bytes);
    hash_ = common::sha256(canonical_);
}
StagePortEvaluation StagePortSet::evaluate(const StagePortInput& in) const {
    if (!hashValid(in.configurationSha256) || in.stageId.empty())
        fail(StagePortErrorCode::StageIdentityMismatch, "stagePorts.input", "stage/configuration identity missing");
    finite(in.timeS);
    for (double v : in.mechanical)
        finite(v);
    StagePortEvaluation result;
    result.configurationSha256 = in.configurationSha256;
    result.stageId = in.stageId;
    result.timeS = in.timeS;
    result.providerSetSha256 = hash_;
    result.inputMechanical = in.mechanical;
    for (std::size_t i = 0; i < providers_.size(); ++i) {
        PortEncoding now, frozen;
        descriptor(now, providers_[i]->descriptor());
        descriptor(frozen, descriptors_[i]);
        if (now.bytes != frozen.bytes || providers_[i]->canonicalBytes() != providerBytes_[i])
            fail(StagePortErrorCode::StageIdentityMismatch, "stagePorts.provider", "frozen data changed");
        const auto& d = descriptors_[i];
        if (in.timeS < d.timeS.lo || in.timeS > d.timeS.hi)
            fail(StagePortErrorCode::OutOfMap, "stagePorts.timeS", "outside provider domain");
        auto r = providers_[i]->evaluate(in);
        if (r.configurationSha256 != in.configurationSha256 || r.stageId != in.stageId || r.timeS != in.timeS)
            fail(StagePortErrorCode::StageIdentityMismatch, "stagePorts.result", "stale stage/time/configuration");
        for (const auto& x : r.driveNm)
            scalar(x);
        for (const auto& x : r.forceB)
            scalar(x);
        for (const auto& x : r.momentBNm)
            scalar(x);
        if (d.role == StagePortRole::WheelDrive) {
            for (std::size_t w = 0; w < 4; ++w)
                if (!d.drivenWheels[w] && !zero(r.driveNm[w]))
                    fail(StagePortErrorCode::OwnershipViolation, "stagePorts.drive", "unowned wheel");
            for (std::size_t j = 0; j < 3; ++j)
                if (!zero(r.forceB[j]) || !zero(r.momentBNm[j]))
                    fail(StagePortErrorCode::OwnershipViolation, "stagePorts.drive", "unowned wrench");
            result.driveNm = r.driveNm;
            result.shaft = r.shaft;
            result.drivenWheels = d.drivenWheels;
        } else {
            for (const auto& x : r.driveNm)
                if (!zero(x))
                    fail(StagePortErrorCode::OwnershipViolation, "stagePorts.wrench", "unowned drive");
            if (r.shaft)
                fail(StagePortErrorCode::OwnershipViolation, "stagePorts.wrench", "unowned source report");
            result.forceB = r.forceB;
            result.momentBNm = r.momentBNm;
            result.bodyWrench = true;
        }
        if (r.shaft) {
            const auto& s = *r.shaft;
            for (const auto* x : {&s.mapSpeedRadS, &s.mapTorqueNm, &s.shaftPowerW, &s.wheelPowerW, &s.gearLossW})
                scalar(*x);
            for (const auto* x : {&s.dcPowerW, &s.sourceLossW, &s.fuelRateKgS})
                if (*x)
                    scalar(**x);
            for (double x : s.rotorAbsolutePowerW)
                finite(x);
            for (double x : s.carrierReactionPowerW)
                finite(x);
        }
    }
    return result;
}
double StagePortSet::nextTimeBoundary(double t, double target) const {
    for (const auto& d : descriptors_)
        for (double x : d.timeBreakpoints)
            if (x > t)
                target = std::min(target, x);
    return target;
}
} // namespace vehicle::prototype
