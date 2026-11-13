void signedPower(std::ostream& out, std::string_view level, const app::PrototypeSnapshot& snapshot,
                 const f::FullStage& stage) {
    out << level << ',' << snapshot.timeS() << ',' << stage.ledgerPowerW[1];
    for (const auto& contact : stage.contact.wheels)
        out << ',' << contact.roadPowerW;
    for (unsigned i = 0; i < 4; ++i)
        out << ',' << stage.normalLoadN[i] * stage.inputs.road[i].first;
    for (unsigned i = 0; i < 4; ++i) {
        const auto& ports = stage.inputs.stagePorts;
        const double torque = ports && ports->drivenWheels[i] ? ports->driveNm[i].value : stage.inputs.drive[i].value;
        out << ',' << torque * snapshot.mechanical().y[24+i];
    }
    for (unsigned i = 0; i < 4; ++i)
        out << ',' << stage.steerTorqueNm[i] * stage.inputs.steer[i].first;
    out << ',' << stage.ledgerPowerW[9] << '\n';
}
