#include "vehicle/prototype_electrical.hpp"
#include "vehicle/common/sha256.hpp"
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>

namespace {
namespace c = vehicle::component;
namespace p = vehicle::prototype;
constexpr const char* fixture = "task15 original assumed Thevenin; SI; constant Voc/R; no real-vehicle calibration; science unvalidated";
constexpr double voc = 120;
constexpr double resistance = .1;
constexpr double capacityC = 10000;
constexpr double temperatureK = 298.15;
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double expected, const char* label) {
    if (!std::isfinite(actual) || std::abs(actual - expected) > 1e-10 * std::max(1., std::abs(expected))) {
        std::ostringstream stream;
        stream.precision(17);
        stream << label << " actual=" << actual << " expected=" << expected;
        throw std::runtime_error(stream.str());
    }
}
c::SourceRecord source() {
    c::SourceRecord record;
    record.source = c::Source::Assumed;
    record.sourceReference = "inline:task15-assumed-thevenin";
    record.sourceHash = vehicle::common::sha256(fixture);
    record.applicableIdentity = "task15";
    record.sourceVersion = "1";
    record.originalUnits = record.siUnits = "SI";
    record.conversionReference = "identity SI; Ah converted only at boundary by 3600 C/Ah";
    record.frame = "B";
    record.referencePoint = "battery_port";
    record.quantityDefinition = "original assumed mathematical Thevenin fixture";
    record.extractionDate = "2026-11-11";
    record.licenseStatus = "original assumption";
    record.uncertainty = "missing";
    record.domainReference = "assumed-constant-voc-r";
    record.valueRangeSI = {{0, 1}, {0, 1e6}, {200, 400}};
    return record;
}
p::BatteryModel model() {
    p::BatteryDefinition definition;
    definition.id = "task15-assumed-thevenin";
    definition.version = "1";
    definition.source = source();
    definition.capacityC = capacityC;
    definition.openCircuitVoltageV = {{.2, .8}, {voc, voc}};
    definition.resistanceSoc = {.2, .8};
    definition.resistanceTemperatureK = {273.15, 333.15};
    definition.resistanceOhm = {.1, .1, .1, .1};
    definition.soc = {.2, .8};
    definition.temperatureK = {273.15, 333.15};
    definition.terminalVoltageV = {50, 150};
    definition.dischargeCurrentA = {0, 2000};
    definition.chargeCurrentA = {0, 100};
    definition.dischargePowerW = {0, 50000};
    definition.chargeAcceptancePowerW = {0, 5000};
    definition.socReference = .5;
    return p::BatteryModel(definition);
}
p::ElectricalInventory at(double soc) {
    p::ElectricalInventory inventory;
    inventory.soc = soc;
    return inventory;
}
struct Oracle {
    double currentA, voltageV, discriminant, lossW, storedPowerW;
};
Oracle independentRoot(double powerW) {
    const double discriminant = voc * voc - 4 * resistance * powerW;
    require(discriminant > 0, "independent oracle has no real root");
    const double current = 2 * powerW / (voc + std::sqrt(discriminant));
    const double collapsed = (voc + std::sqrt(discriminant)) / (2 * resistance);
    require(std::abs(current - collapsed) > 1, "oracle branches collapsed");
    const double voltage = voc - current * resistance;
    const double residual = resistance * current * current - voc * current + powerW;
    require(std::abs(residual) <= 1e-9, "independent quadratic residual");
    require(std::abs(voltage * current - powerW) <= 1e-8, "independent port power residual");
    return {current, voltage, discriminant, current * current * resistance, voc * current};
}
void expectUnchanged(const p::ElectricalInventory& actual, const p::ElectricalInventory& expected, const char* label) {
    require(actual == expected, std::string(label) + " inventory changed");
}
void energyCycle() {
    require(p::coulombsFromAmpereHours(1) == 3600, "ampere-hour boundary conversion");
    auto battery = model();
    require(battery.configurationSha256() == model().configurationSha256(), "definition hash unstable");
    require(battery.configurationSha256().size() == 64, "definition hash");
    const auto start = at(.5);
    require(battery.storedEnergyJ(start.soc) == 0, "reference stored energy");
    const auto discharge = independentRoot(1190);
    const auto charge = independentRoot(-1210);
    require(std::abs(discharge.currentA - 10) < 1e-9 && std::abs(charge.currentA + 10) < 1e-9, "fixture is no longer the exact 10 A branch");
    const auto solved = battery.solveCurrent(start.soc, temperatureK, 1190);
    near(solved.currentA, discharge.currentA, "discharge current");
    near(solved.terminalVoltageV, discharge.voltageV, "discharge voltage");
    near(solved.discriminant, discharge.discriminant, "discharge discriminant");
    near(solved.ohmicLossW, discharge.lossW, "discharge loss");
    near(solved.storedPowerW, discharge.storedPowerW, "discharge stored power");
    require(std::abs(solved.currentA - (voc + std::sqrt(discharge.discriminant)) / (2 * resistance)) > 1, "collapsed discharge root");
    const auto afterDischarge = battery.integrateConstantPower(start, temperatureK, 1190, 2);
    const double dischargeCharge = discharge.currentA * 2;
    const double dischargeSoc = start.soc - dischargeCharge / capacityC;
    const double dischargeStored = -voc * discharge.currentA * 2;
    near(afterDischarge.timeS, 2, "discharge time");
    near(afterDischarge.soc, dischargeSoc, "discharge soc");
    near(afterDischarge.chargeOutC, dischargeCharge, "discharge charge");
    near(afterDischarge.dcNetJ, 2380, "discharge dc");
    near(afterDischarge.dcDrawJ, 2380, "discharge draw");
    near(afterDischarge.dcReturnJ, 0, "discharge return");
    near(afterDischarge.ohmicLossJ, discharge.lossW * 2, "discharge ohmic");
    near(battery.storedEnergyJ(afterDischarge.soc) - battery.storedEnergyJ(start.soc), dischargeStored, "discharge stored integral");
    near(-(battery.storedEnergyJ(afterDischarge.soc) - battery.storedEnergyJ(start.soc)), afterDischarge.dcNetJ + afterDischarge.ohmicLossJ, "discharge closure");
    p::RegenCommand regen;
    regen.negativeTorqueMapAdmitted = true;
    regen.regenRequired = true;
    regen.frictionBrakeSufficient = true;
    regen.requestedAbsorptionPowerW = 1210;
    regen.batteryPortPowerW = -1210;
    const auto recovered = battery.applyRegeneration(afterDischarge, temperatureK, 1, regen);
    require(recovered.admitted && !recovered.recoveryCapabilityMissing, "admitted regeneration was not booked at the DC port");
    near(recovered.root.currentA, charge.currentA, "regen current");
    near(recovered.electricalRecoveryJ, 1210, "regen recovery");
    near(recovered.mechanicalBrakeJ, 0, "regen mechanical remainder");
    const double chargeStored = -voc * charge.currentA;
    near(recovered.inventory.soc, afterDischarge.soc - charge.currentA / capacityC, "regen soc");
    near(recovered.inventory.chargeOutC, afterDischarge.chargeOutC + charge.currentA, "regen charge");
    near(recovered.inventory.dcNetJ, afterDischarge.dcNetJ - 1210, "regen dc");
    near(recovered.inventory.dcDrawJ, afterDischarge.dcDrawJ, "regen draw unchanged");
    near(recovered.inventory.dcReturnJ, 1210, "regen return");
    near(recovered.inventory.ohmicLossJ, afterDischarge.ohmicLossJ + charge.lossW, "regen ohmic");
    const double storedChange = battery.storedEnergyJ(recovered.inventory.soc) - battery.storedEnergyJ(start.soc);
    near(storedChange, dischargeStored + chargeStored, "cycle stored integral");
    near(-storedChange, recovered.inventory.dcNetJ + recovered.inventory.ohmicLossJ, "cycle closure");
    near(recovered.inventory.chargeOutC, -(recovered.inventory.soc - start.soc) * capacityC, "charge-soc identity");
    p::ElectricalInterval dischargeInterval{temperatureK, 2, 1190, std::nullopt};
    p::ElectricalInterval chargeInterval{temperatureK, 1, -1210, regen};
    const auto committed = battery.commit(start, {dischargeInterval, chargeInterval});
    require(committed == recovered.inventory, "joint commit diverged from the sequential DC ledger");
    std::cout << "energy_cycle I_discharge_A=" << solved.currentA
              << " I_regen_A=" << recovered.root.currentA
              << " delta_soc=" << (committed.soc - start.soc)
              << " Qout_C=" << committed.chargeOutC
              << " WdcNet_J=" << committed.dcNetJ
              << " Lbattery_J=" << committed.ohmicLossJ
              << " Ebat_J=" << storedChange
              << " closure_W=" << (-storedChange - committed.dcNetJ - committed.ohmicLossJ)
              << " assumed_engineering_only=true science=unvalidated battery_dc_is_not_wheel_work=true\n";
}
void requireRejection(const p::BatteryModel& battery, const p::ElectricalInventory& start, const std::vector<p::ElectricalInterval>& intervals, p::ElectricalErrorCode code, const char* reasonToken, bool prefixAdvances) {
    const auto saved = start;
    try {
        battery.commit(start, intervals);
        throw std::runtime_error(std::string(reasonToken) + " produced a committed step");
    } catch (const p::ElectricalError& error) {
        require(error.code() == code, error.what());
        require(error.reason().find(reasonToken) != std::string::npos, error.reason());
        expectUnchanged(error.accepted(), saved, reasonToken);
        expectUnchanged(start, saved, reasonToken);
        require((error.privatePrefix().soc != saved.soc) == prefixAdvances, std::string(reasonToken) + " private prefix");
        if (prefixAdvances)
            require(error.privatePrefix().chargeOutC != saved.chargeOutC, "private charge did not advance");
    }
}
void rejectInfeasible() {
    auto battery = model();
    const auto start = at(.5);
    requireRejection(battery, start, {{temperatureK, 2, 1190, std::nullopt}, {temperatureK, 1, 40000, std::nullopt}}, p::ElectricalErrorCode::NoRealCurrentRoot, "no real current root", true);
    requireRejection(battery, start, {{temperatureK, 2, 1190, std::nullopt}, {400, 1, 1190, std::nullopt}}, p::ElectricalErrorCode::TemperatureDomain, "temperature", true);
    requireRejection(battery, start, {{temperatureK, 1, 60000, std::nullopt}}, p::ElectricalErrorCode::PowerDomain, "discharge power", false);
    requireRejection(battery, at(.201), {{temperatureK, 2, 1190, std::nullopt}}, p::ElectricalErrorCode::SocDomain, "clamp", false);
    p::RegenCommand full;
    full.negativeTorqueMapAdmitted = true;
    full.regenRequired = true;
    full.frictionBrakeSufficient = true;
    full.requestedAbsorptionPowerW = 1210;
    full.batteryPortPowerW = -1210;
    const auto fullSoc = at(.8);
    requireRejection(battery, fullSoc, {{temperatureK, 1, -1210, full}}, p::ElectricalErrorCode::UnsupportedRegeneration, "soc", false);
    p::RegenCommand cold = full;
    requireRejection(battery, start, {{400, 1, -1210, cold}}, p::ElectricalErrorCode::UnsupportedRegeneration, "temperature", false);
    p::RegenCommand unmapped = full;
    unmapped.negativeTorqueMapAdmitted = false;
    requireRejection(battery, start, {{temperatureK, 1, -1210, unmapped}}, p::ElectricalErrorCode::UnsupportedRegeneration, "negative torque map", false);
    p::RegenCommand mechanicalOnly = unmapped;
    mechanicalOnly.regenRequired = false;
    mechanicalOnly.regenDisabled = true;
    const auto before = fullSoc;
    const auto fallback = battery.applyRegeneration(before, temperatureK, 1, mechanicalOnly);
    require(!fallback.admitted && fallback.recoveryCapabilityMissing, "mechanical fallback hid a missing regen capability");
    near(fallback.electricalRecoveryJ, 0, "disabled regen recovery");
    near(fallback.mechanicalBrakeJ, 1210, "disabled regen mechanical brake");
    near(fallback.inventory.soc, before.soc, "disabled regen soc");
    near(fallback.inventory.chargeOutC, before.chargeOutC, "disabled regen charge");
    near(fallback.inventory.dcNetJ, before.dcNetJ, "disabled regen dc");
    near(fallback.inventory.dcReturnJ, before.dcReturnJ, "disabled regen return");
    near(fallback.inventory.ohmicLossJ, before.ohmicLossJ, "disabled regen loss");
    near(fallback.inventory.timeS, before.timeS + 1, "disabled regen time");
    near(battery.storedEnergyJ(fallback.inventory.soc), battery.storedEnergyJ(before.soc), "disabled regen stored energy");
    const auto retried = battery.commit(start, {{temperatureK, 2, 1190, std::nullopt}});
    const auto fresh = battery.integrateConstantPower(start, temperatureK, 1190, 2);
    require(retried == fresh, "retry continued from a rejected prefix");
    const auto oracle = independentRoot(1190);
    near(retried.chargeOutC, oracle.currentA * 2, "retry charge oracle");
    near(retried.soc, start.soc - oracle.currentA * 2 / capacityC, "retry soc oracle");
    std::cout << "reject_infeasible no_real_root=true full_soc_recharge_rejected=true temperature_rejected=true "
              << "power_not_clamped=true soc_not_clamped=true regen_without_map_rejected=true "
              << "disabled_recovery_J=0 rollback_exact=true retry_independent=true "
              << "assumed_engineering_only=true science=unvalidated\n";
}

void rejectUnmappedNegativeDc() {
    auto battery = model();
    const auto start = at(.5);
    requireRejection(battery, start, {{temperatureK, 1, -1210, std::nullopt}},
                     p::ElectricalErrorCode::UnsupportedRegeneration, "unmapped negative dc", false);
    std::cout << "reject_unmapped_negative_dc plain_negative_dc_rejected=true dc_return_J=0 soc_unchanged=true "
              << "assumed_engineering_only=true science=unvalidated\n";
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    std::cout.precision(17);
    try {
        const std::string name = argv[1];
        if (name == "energy_cycle")
            energyCycle();
        else if (name == "reject_infeasible")
            rejectInfeasible();
        else if (name == "reject_unmapped_negative_dc")
            rejectUnmappedNegativeDc();
        else
            return 2;
        std::cout << "prototype_electrical." << name << " PASS assumed_engineering_only=true science=unvalidated\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
