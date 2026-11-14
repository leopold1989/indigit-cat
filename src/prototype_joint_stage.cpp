#include "prototype_joint_internal.hpp"
#include <algorithm>
#include <cmath>

namespace vehicle::app::joint {
Vector pack(const PrototypeSnapshot::Data& state) {
    Vector y{};
    std::copy(state.mechanical.y.begin(), state.mechanical.y.end(), y.begin());
    const auto& b = state.electrical;
    y[socSlot] = b.soc;
    y[chargeSlot] = b.chargeOutC;
    y[dcSlot] = b.dcNetJ;
    y[drawSlot] = b.dcDrawJ;
    y[returnSlot] = b.dcReturnJ;
    y[ohmicSlot] = b.ohmicLossJ;
    y[temperatureSlot] = state.thermal.temperatureK;
    for (std::size_t i = 0; i < heatOwners.size(); ++i) {
        const auto found = state.thermal.portHeatJ.find(heatOwners[i]);
        if (found != state.thermal.portHeatJ.end())
            y[heatSlot + i] = found->second;
    }
    y[boundarySlot] = state.thermalBoundaryHeatJ;
    return y;
}
PrototypeSnapshot::Data unpack(const PrototypeSnapshot::Data& base, const Vector& y, double timeS) {
    auto state = base;
    state.mechanical.timeS = timeS;
    std::copy_n(y.begin(), 38, state.mechanical.y.begin());
    if (state.hasElectrical)
        state.electrical = {timeS, y[socSlot], y[chargeSlot], y[dcSlot], y[drawSlot], y[returnSlot], y[ohmicSlot]};
    if (state.hasThermal) {
        state.thermal.timeS = timeS;
        state.thermal.temperatureK = y[temperatureSlot];
        state.thermalBoundaryHeatJ = y[boundarySlot];
        for (std::size_t i = 0; i < heatOwners.size(); ++i)
            if (y[heatSlot + i] != 0 || state.thermal.portHeatJ.contains(heatOwners[i]))
                state.thermal.portHeatJ[heatOwners[i]] = y[heatSlot + i];
    }
    return state;
}
namespace {
double mechanicalRate(const p::PortScalar& value) {
    double rate = std::abs(value.timeDerivative);
    for (std::size_t i = 0; i < value.stateGradient.size(); ++i)
        rate += std::abs(value.stateGradient[i]) * (i < 14 ? 1. : 100.);
    return rate;
}
bool lengthCoordinate(std::size_t i) {
    return i < 2 || i == 3 || (i >= 6 && i < 10);
}
} // namespace
Stage evaluate(const System& system, const PrototypeSnapshot::Data& state, const Evaluation& evaluation) {
    for (double value : pack(state))
        if (!std::isfinite(value))
            throw f::FullError(f::ErrorCode::NonFiniteEvaluation, "joint.state", "nonfinite joint slot", evaluation.context);
    Stage out;
    out.mechanical = system.mechanical.evaluateCoupled(state.mechanical, evaluation.context, evaluation.brakeSide);
    std::copy(out.mechanical.rhs.begin(), out.mechanical.rhs.end(), out.rhs.begin());
    out.ratePerS = out.mechanical.RfastPerS;
    const auto& ports = out.mechanical.inputs.stagePorts;
    const auto* shaft = ports && ports->shaft ? &*ports->shaft : nullptr;
    double heatRateBound = 0;
    std::vector<p::ThermalHeatPort> heat;
    const auto addHeat = [&](std::size_t slot, const p::PortScalar& power) {
        out.rhs[heatSlot + slot] = power.value;
        heat.push_back({heatOwners[slot], power.value});
        heatRateBound += mechanicalRate(power);
    };
    if (system.thermal && shaft) {
        if (shaft->sourceLossW)
            addHeat(0, *shaft->sourceLossW);
        addHeat(1, shaft->gearLossW);
    }
    const auto& settings = system.definition.jointSolver;
    if (system.battery) {
        if (!shaft || !shaft->dcPowerW)
            throw p::ElectricalError(p::ElectricalErrorCode::StageIdentityMismatch, "joint.dc", "battery requires the same-stage DC port");
        const double dc = shaft->dcPowerW->value;
        if (dc < 0 && !shaft->batteryRegenerationSupported)
            throw p::ElectricalError(p::ElectricalErrorCode::UnsupportedRegeneration, "joint.regen", "negative DC without admitted regeneration");
        const double temperature = system.thermal ? state.thermal.temperatureK : system.definition.batteryTemperatureK;
        const auto root = system.battery->solveCurrent(state.electrical.soc, temperature, dc);
        if ((state.electrical.soc == system.battery->definition().soc.lo && root.currentA > 0) ||
            (state.electrical.soc == system.battery->definition().soc.hi && root.currentA < 0))
            throw p::ElectricalError(p::ElectricalErrorCode::SocDomain, "joint.soc", "outward current at SOC boundary; no clamp or continuation policy");
        const auto sensitivity = system.battery->sensitivityBounds(root);
        const double currentRateBound = mechanicalRate(*shaft->dcPowerW) * sensitivity.currentPerW +
                                        sensitivity.currentPerSoc * settings.socRateScale +
                                        (system.thermal ? sensitivity.currentPerK * settings.temperatureRateScaleK : 0);
        out.rhs[socSlot] = -root.currentA / system.battery->definition().capacityC;
        out.rhs[chargeSlot] = root.currentA;
        out.rhs[dcSlot] = dc;
        out.rhs[drawSlot] = std::max(0., dc);
        out.rhs[returnSlot] = std::max(0., -dc);
        out.rhs[ohmicSlot] = root.ohmicLossW;
        out.ratePerS = std::max(out.ratePerS, currentRateBound / system.battery->definition().capacityC / settings.socRateScale);
        if (system.thermal) {
            out.rhs[heatSlot + 2] = root.ohmicLossW;
            heat.push_back({heatOwners[2], root.ohmicLossW});
            heatRateBound += 2 * std::abs(root.currentA) * root.resistanceOhm * currentRateBound +
                             root.currentA * root.currentA * (sensitivity.resistancePerSoc * settings.socRateScale + sensitivity.resistancePerK * settings.temperatureRateScaleK);
        }
    }
    if (system.thermal) {
        const auto rate = system.thermal->evaluateRate(state.thermal, heat, true);
        out.rhs[temperatureSlot] = rate.temperatureKPerS;
        out.rhs[boundarySlot] = rate.environmentPowerW;
        const auto& d = system.thermal->definition();
        out.ratePerS = std::max(out.ratePerS, (heatRateBound / settings.temperatureRateScaleK + d.heatTransferCoefficientWPerK) / d.heatCapacityJPerK);
    }
    for (double value : out.rhs)
        if (!std::isfinite(value))
            throw f::FullError(f::ErrorCode::NonFiniteEvaluation, "joint.rhs", "nonfinite joint derivative", evaluation.context);
    if (!std::isfinite(out.ratePerS))
        throw f::FullError(f::ErrorCode::DerivativeFailure, "joint.rate", "nonfinite feedback rate bound", evaluation.context);
    return out;
}
double errorScale(const System& system, std::size_t slot, double before, double after) {
    const auto& m = *system.definition.mechanical.solver;
    if (slot < 38) {
        const double atol = slot < 14 ? (lengthCoordinate(slot) ? *m.positionAbsoluteToleranceM : *m.angleAbsoluteToleranceRad) : slot < 28 ? (lengthCoordinate(slot - 14) ? *m.linearVelocityAbsoluteToleranceMps : *m.angularVelocityAbsoluteToleranceRadS)
                                                                                                                                            : *m.workAbsoluteToleranceJ;
        // Keep the mechanical translation/ledger-origin invariant error guard.
        const double scale = slot >= 14 && slot < 28 ? std::max(std::abs(before), std::abs(after)) : std::abs(after - before);
        return atol + *m.relativeTolerance * scale;
    }
    const auto& a = system.definition.jointSolver;
    const double atol = slot == socSlot ? a.socAbsoluteTolerance : slot == chargeSlot    ? a.chargeAbsoluteToleranceC
                                                               : slot < temperatureSlot  ? a.electricalWorkAbsoluteToleranceJ
                                                               : slot == temperatureSlot ? a.temperatureAbsoluteToleranceK
                                                                                         : a.thermalWorkAbsoluteToleranceJ;
    return atol + a.relativeTolerance * std::max(std::abs(before), std::abs(after));
}
} // namespace vehicle::app::joint
