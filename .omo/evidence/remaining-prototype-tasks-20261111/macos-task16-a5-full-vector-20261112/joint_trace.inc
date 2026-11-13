void trialHeader(std::ostream& out) {
    out << "level,public_step,trial_id,decision,start_s,time_s,h_s,mechanical_error,auxiliary_error,"
           "joint_error,rate_per_s,completed_stages,stage0_s,stage1_s,stage2_s,stage3_s,stage4_s,stage5_s,stage6_s\n";
}

std::string_view decision(app::PrototypeTrialReason reason) {
    switch (reason) {
    case app::PrototypeTrialReason::Accepted: return "accepted";
    case app::PrototypeTrialReason::EmbeddedError: return "embedded_error";
    case app::PrototypeTrialReason::RateLimit: return "rate_limit";
    case app::PrototypeTrialReason::Failed: return "failed";
    }
    throw std::runtime_error("unknown trial reason");
}

void trace(std::ostream& out, std::string_view level, std::uint64_t publicStep, const app::PrototypeStepTrace& step) {
    out << level << ',' << publicStep << ',' << step.trialId << ',' << decision(step.reason) << ','
        << step.startTimeS << ',' << step.timeS << ',' << step.stepS << ',' << step.mechanicalErrorNorm << ','
        << step.auxiliaryErrorNorm << ',' << step.errorNorm << ',' << step.ratePerS << ',' << step.completedStages;
    for (const double stamp : step.stageTimesS)
        out << ',' << stamp;
    out << '\n';
}

void observeTrialAndSample(std::ostream& trialOut, std::ostream& samples, std::string_view level,
                           const app::PrototypeInteractiveSession& session, const app::PrototypeWorkerSnapshot& solved,
                           const app::PrototypeSnapshot& snap, const p::PrototypeDynamics& mechanical, double ambient) {
    require(session.state().lastRecorded.get() == &snap && solved.snapshot.get() == &snap,
            "trial evidence not from committed production snapshot");
    const auto& steps = snap.solverTrace();
    require(!steps.empty(), "no actual joint solver history on committed sample");
    for (const auto& step : steps)
        trace(trialOut, level, snap.acceptedSteps(), step);
    const auto stage = mechanical.evaluate(snap.mechanical(), "joint-A5-endpoint-loads");
    sample(samples, snap, mechanical, ambient, stage);
}
