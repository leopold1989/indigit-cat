#include "offline_cli.hpp"
#include <fstream>
#include <iomanip>
#include <limits>
#include <locale>
#include <ostream>
#include <streambuf>
#include <stdexcept>
#ifdef _WIN32
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/types.h>
#include <unistd.h>
#endif

#ifndef CHRONO_ADAPTER_SOURCE_COMMIT
#define CHRONO_ADAPTER_SOURCE_COMMIT "missing"
#endif
#ifndef CHRONO_ADAPTER_SOURCE_DIRTY
#define CHRONO_ADAPTER_SOURCE_DIRTY "missing"
#endif

namespace vehicle_adapter::detail {
namespace {
void checkStream(const std::ostream& stream, const char* phase) {
    if (!stream)
        throw std::runtime_error(phase);
}
void writeMetadata(std::ostream& csv, const Options& options, const Plan& plan, const ModelMetadata& m) {
    const auto& c = options.config;
    const auto& s = c.schedule;
    csv << "# chrono_offline_contract=3; backend=Chrono; version=" << m.backendVersion
        << "; model=" << m.modelIdentity << "; status=uncalibrated/unvalidated; provenance=assumed\n"
        << "# source_commit=" << CHRONO_ADAPTER_SOURCE_COMMIT << "; source_dirty=" << CHRONO_ADAPTER_SOURCE_DIRTY << '\n'
        << "# units=SI; world=right_handed_Z_up; body=REF_X_forward_Y_left; reference=chassis_REF_O; q_bw=[w,x,y,z]\n"
        << "# chassis_com_offset_body_m=" << m.chassisComOffsetBodyM[0] << ',' << m.chassisComOffsetBodyM[1] << ',' << m.chassisComOffsetBodyM[2] << '\n'
        << "# steering_unit=1; steering_range=[-1,1]; steering_positive=left; roadWheelAngleRad=available; road_wheel_angle_unit=rad; road_wheel_angle_frame=chassis_REF_body_XY; road_wheel_angle_positive=left; road_wheel_angle_range=[-pi/2,pi/2); road_wheel_angle_source=wheel_state_rot_local_Y; road_wheel_angle_time=time_s; road_wheel_angle_contact_required=false\n"
        << "# terrain=rigid_flat_world_Z; patch_m=" << flatPatchLengthM << 'x' << flatPatchWidthM
        << "; patch_open_xy_m=(" << -flatPatchLengthM / 2 << ',' << flatPatchLengthM / 2
        << ")x(" << -flatPatchWidthM / 2 << ',' << flatPatchWidthM / 2
        << "); terrain_provenance=assumed; terrain_guard=wheel_center_projection_open_xy; initial_ref_m=(0,0,0.6)\n"
        << "# friction=0.9; restitution=0.01; young_modulus_Pa=20000000; poisson_ratio=0.3; provenance=assumed\n"
        << "# gravity_owner=Chrono_each_mass_COM; suspension_owner=Chrono_joints; tire_owner=TMeasy_contact_patch; drive_brake_owner=E90; aero=disabled\n"
        << "# support=ground_on_wheel_world_Z_N; force_point=report_P_world; wheel_center_when_in_contact; zero_report_P_may_be_zero; wheel_order=FL,FR,RL,RR; force_sampling=post_advance_cached_tmeasy\n"
        << "# tire_moment_frame=world; tire_moment_unit=Nm; tire_moment_reference=chassis_REF_O_at_force_report_time; tire_moment_positive=right_hand_world_axes; tire_moment_transfer=M_P_plus_(P_minus_O)_cross_F; tire_moment_role=diagnostic_only\n"
        << "# du_body_dt=accepted_body_longitudinal_component_difference; inertial_acceleration=unavailable\n"
        << "# timestepper=" << m.timestepper << "; solver=" << m.solver << "; solver_max_iterations=" << m.solverMaxIterations
        << "; solver_tolerance=" << m.solverTolerance << "; public_step_s=" << c.stepS << "; tire_step_s=0.001\n"
        << "# requested_duration_s=" << c.durationS << "; planned_steps=" << plan.steps << "; effective_duration_s=" << plan.effectiveDurationS << "; discarded_tail_s=" << plan.discardedTailS << '\n'
        << "# throttle=" << s.throttleFull << "; throttle_at_s=" << s.throttleRampStartS << "; throttle_ramp_length_s=" << s.throttleRampLengthS
        << "; brake=" << s.brakeFull << "; brake_at_s=" << s.brakeStartS << "; steering_normalized=" << s.steeringNormalized << "; steer_at_s=" << s.steerStartS << "; disabled_event_s=-1; input_sampling=public_step_start\n"
        << "# data_directory=" << m.dataDirectory << "; data_identity=" << m.dataIdentity << "; compiled_model_identity=Chrono_DLL_hashes_in_execution_ledger\n"
        << "# real_tire_calibration_domain=缺失; real_vehicle_validation=缺失\n";
    csv << "run_id,accepted_step,time_s,pos_world_x_m,pos_world_y_m,pos_world_z_m,vel_world_x_mps,vel_world_y_mps,vel_world_z_mps,vel_body_x_mps,vel_body_y_mps,vel_body_z_mps,speed_norm_mps,yaw_rad,q_bw_w,q_bw_x,q_bw_y,q_bw_z,du_body_dt_mps2,du_body_dt_available,input_eval_time_s,throttle,brake,steering_normalized,force_kinematics_time_s,force_report_time_s,axle_speed_fl_radps,axle_speed_fr_radps,axle_speed_rl_radps,axle_speed_rr_radps,support_world_z_fl_N,support_world_z_fr_N,support_world_z_rl_N,support_world_z_rr_N,road_wheel_angle_fl_rad,road_wheel_angle_fr_rad";
    for (const char* wheel : {"fl", "fr", "rl", "rr"})
        for (const char* axis : {"x", "y", "z"})
            csv << ",tire_moment_ref_world_" << axis << '_' << wheel << "_Nm";
    csv << '\n';
}
void writeRow(std::ostream& csv, const Snapshot& value) {
    const auto& k = value.kinematics;
    csv << value.runId << ',' << value.acceptedStep << ',' << value.timeS;
    for (const auto& vector : {k.positionWorldM, k.velocityWorldMps, k.velocityBodyMps})
        for (double component : vector)
            csv << ',' << component;
    csv << ',' << k.speedNormMps << ',' << k.yawRad;
    for (double component : k.quaternionBw)
        csv << ',' << component;
    csv << ',';
    if (value.duBodyDtMps2)
        csv << *value.duBodyDtMps2;
    csv << ',' << (value.duBodyDtMps2 ? 1 : 0) << ',' << value.inputEvalTimeS
        << ',' << value.inputs.throttle << ',' << value.inputs.braking << ',' << value.inputs.steeringNormalized
        << ',' << value.forceKinematicsTimeS << ',' << value.forceReportTimeS;
    for (const auto& wheel : value.wheels)
        csv << ',' << wheel.axleSpeedRadS;
    for (const auto& wheel : value.wheels)
        csv << ',' << wheel.supportWorldZN;
    for (double angle : value.frontWheelAngleBodyRad)
        csv << ',' << angle;
    for (const auto& wheel : value.wheels)
        for (double moment : wheel.tireMomentAboutRefWorldNm)
            csv << ',' << moment;
    csv << '\n';
}
bool occupied(const std::filesystem::path& path) {
    const auto status = std::filesystem::symlink_status(path);
    return status.type() != std::filesystem::file_type::not_found;
}
#ifdef _WIN32
class exclusive_filebuf : public std::streambuf {
  public:
    explicit exclusive_filebuf(HANDLE handle) : handle_(handle) {}
    ~exclusive_filebuf() override { close_noexcept(); }
    exclusive_filebuf(const exclusive_filebuf&) = delete;
    exclusive_filebuf& operator=(const exclusive_filebuf&) = delete;
    void close() {
        if (handle_ == INVALID_HANDLE_VALUE)
            return;
        if (!FlushFileBuffers(handle_)) {
            CloseHandle(handle_);
            handle_ = INVALID_HANDLE_VALUE;
            throw std::runtime_error("flush failed");
        }
        if (!CloseHandle(handle_)) {
            handle_ = INVALID_HANDLE_VALUE;
            throw std::runtime_error("close failed");
        }
        handle_ = INVALID_HANDLE_VALUE;
    }

  protected:
    int_type overflow(int_type ch) override {
        if (traits_type::eq_int_type(ch, traits_type::eof()))
            return ch;
        const char c = traits_type::to_char_type(ch);
        return write_chars(&c, 1) == 1 ? ch : traits_type::eof();
    }
    std::streamsize xsputn(const char* s, std::streamsize n) override { return write_chars(s, n); }
    int sync() override {
        if (handle_ == INVALID_HANDLE_VALUE)
            return -1;
        return FlushFileBuffers(handle_) ? 0 : -1;
    }

  private:
    std::streamsize write_chars(const char* s, std::streamsize n) {
        DWORD written = 0;
        if (!WriteFile(handle_, s, static_cast<DWORD>(n), &written, nullptr))
            return 0;
        return static_cast<std::streamsize>(written);
    }
    void close_noexcept() {
        if (handle_ == INVALID_HANDLE_VALUE)
            return;
        FlushFileBuffers(handle_);
        CloseHandle(handle_);
        handle_ = INVALID_HANDLE_VALUE;
    }
    HANDLE handle_ = INVALID_HANDLE_VALUE;
};
#else
class exclusive_filebuf : public std::streambuf {
  public:
    explicit exclusive_filebuf(int fd) : fd_(fd) {}
    ~exclusive_filebuf() override { close_noexcept(); }
    exclusive_filebuf(const exclusive_filebuf&) = delete;
    exclusive_filebuf& operator=(const exclusive_filebuf&) = delete;
    void close() {
        if (fd_ < 0)
            return;
        if (::fsync(fd_) != 0) {
            ::close(fd_);
            fd_ = -1;
            throw std::runtime_error("flush failed");
        }
        if (::close(fd_) != 0) {
            fd_ = -1;
            throw std::runtime_error("close failed");
        }
        fd_ = -1;
    }

  protected:
    int_type overflow(int_type ch) override {
        if (traits_type::eq_int_type(ch, traits_type::eof()))
            return ch;
        const char c = traits_type::to_char_type(ch);
        return write_chars(&c, 1) == 1 ? ch : traits_type::eof();
    }
    std::streamsize xsputn(const char* s, std::streamsize n) override { return write_chars(s, n); }
    int sync() override {
        if (fd_ < 0)
            return -1;
        return ::fsync(fd_) == 0 ? 0 : -1;
    }

  private:
    std::streamsize write_chars(const char* s, std::streamsize n) {
        const ssize_t written = ::write(fd_, s, static_cast<size_t>(n));
        return written < 0 ? 0 : static_cast<std::streamsize>(written);
    }
    void close_noexcept() {
        if (fd_ < 0)
            return;
        ::fsync(fd_);
        ::close(fd_);
        fd_ = -1;
    }
    int fd_ = -1;
};
#endif
} // namespace

struct ExclusivePartial::Impl {
    exclusive_filebuf buffer;
    std::ostream stream;
#ifdef _WIN32
    explicit Impl(HANDLE handle) : buffer(handle), stream(&buffer) {}
#else
    explicit Impl(int fd) : buffer(fd), stream(&buffer) {}
#endif
};

ExclusivePartial::ExclusivePartial(const std::filesystem::path& path) {
#ifdef _WIN32
    HANDLE handle = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (handle == INVALID_HANDLE_VALUE)
        throw std::runtime_error("cannot exclusively create .partial output");
    impl_ = std::make_unique<Impl>(handle);
#else
    const int fd = ::open(path.c_str(), O_CREAT | O_EXCL | O_WRONLY | O_TRUNC, 0666);
    if (fd < 0)
        throw std::runtime_error("cannot exclusively create .partial output");
    impl_ = std::make_unique<Impl>(fd);
#endif
}
ExclusivePartial::~ExclusivePartial() = default;
std::ostream& ExclusivePartial::stream() {
    return impl_->stream;
}
void ExclusivePartial::close() {
    impl_->buffer.close();
}

bool moveNoReplace(const std::filesystem::path& source, const std::filesystem::path& target) {
#ifdef _WIN32
    return MoveFileExW(source.c_str(), target.c_str(), 0) != 0;
#else
    std::error_code error;
    std::filesystem::create_hard_link(source, target, error);
    if (error)
        return false;
    std::filesystem::remove(source, error);
    return !error;
#endif
}

int runCli(std::span<const std::string_view> args, std::ostream& output, std::ostream& error,
           const volatile std::sig_atomic_t& cancelled, OutputFault fault) {
    Options options;
    Plan plan{};
    std::filesystem::path partial;
    try {
        options = parseOptions(args);
        if (options.help) {
            output << "Chrono standalone uncalibrated/unvalidated offline check\n"
                      "--duration (0,60] s --step (0,0.01] s; max 1000000 public steps; floor duration/step, discard tail\n"
                      "--throttle [0,1] --throttle-at [0,T] s (default 1; ramp 1 s)\n"
                      "--brake [0,1] --brake-at {-1 or [0,T]} s\n"
                      "--steer [-1,1] unit 1, positive left --steer-at {-1 or [0,T]} s\n"
                      "--output new.csv (both target and .partial must be absent); --help alone\n";
            return 0;
        }
        plan = validateConfig(options.config);
        partial = options.output;
        partial += ".partial";
        if (occupied(options.output) || occupied(partial))
            throw std::invalid_argument("output or .partial already exists");
    } catch (const std::invalid_argument& e) {
        error << "configuration_error phase=parse_or_policy reason=" << e.what() << " accepted_steps=0 recorded_steps=0 last_time_s=0 no_last_accepted_snapshot\n";
        return 2;
    } catch (const std::exception& e) {
        error << "failed phase=output_policy reason=" << e.what() << " accepted_steps=0 recorded_steps=0 last_time_s=0 no_last_accepted_snapshot\n";
        return 1;
    }
    ChronoVehicleBackend backend;
    std::size_t recorded = 0;
    const char* phase = "initialize";
    try {
        backend.initialize(options.config);
        auto confirmCancel = [&] {
            if (cancelled) {
                backend.cancel();
                return true;
            }
            return false;
        };
        phase = "open";
        ExclusivePartial partial_file(partial);
        std::ostream& csv = partial_file.stream();
        csv.imbue(std::locale::classic());
        csv << std::setprecision(std::numeric_limits<double>::max_digits10);
        writeMetadata(csv, options, plan, backend.metadata());
        checkStream(csv, "metadata write failed");
        for (std::size_t i = 0; i < plan.steps; ++i) {
            if (confirmCancel())
                break;
            phase = "step";
            auto snapshot = backend.step();
            phase = "write";
            if (fault == OutputFault::Write)
                csv.setstate(std::ios::badbit);
            writeRow(csv, snapshot);
            checkStream(csv, "row write failed");
            ++recorded;
        }
        if (confirmCancel() || backend.state() == BackendState::Cancelled) {
            error << "cancelled phase=public_boundary accepted_steps=" << backend.stepCount() << " recorded_steps=" << recorded << " last_time_s=" << backend.timeS();
            if (!backend.lastAccepted())
                error << " no_last_accepted_snapshot";
            error << '\n';
            return 130;
        }
        if (recorded != plan.steps || backend.stepCount() != plan.steps)
            throw std::runtime_error("termination counts differ from plan");
        phase = "flush";
        if (fault == OutputFault::Flush)
            csv.setstate(std::ios::badbit);
        csv.flush();
        checkStream(csv, "flush failed");
        phase = "close";
        if (fault == OutputFault::Close)
            csv.setstate(std::ios::failbit);
        partial_file.close();
        checkStream(csv, "close failed");
        if (confirmCancel()) {
            error << "cancelled phase=before_seal accepted_steps=" << backend.stepCount() << " recorded_steps=" << recorded << " last_time_s=" << backend.timeS() << '\n';
            return 130;
        }
        phase = "rename";
        if (fault == OutputFault::Rename)
            throw std::runtime_error("injected rename failure");
        if (occupied(options.output))
            throw std::runtime_error("completion target already exists");
        if (!moveNoReplace(partial, options.output))
            throw std::runtime_error("non-replacing seal failed");
        const auto final = *backend.lastAccepted();
        output << std::setprecision(std::numeric_limits<double>::max_digits10)
               << "chrono adapter check complete; uncalibrated/unvalidated\nrequested_duration_s=" << options.config.durationS
               << " planned_steps=" << plan.steps << " effective_duration_s=" << plan.effectiveDurationS << " discarded_tail_s=" << plan.discardedTailS
               << " accepted_steps=" << backend.stepCount() << " recorded_steps=" << recorded << " last_time_s=" << final.timeS
               << " vel_body_x_mps=" << final.kinematics.velocityBodyMps[0] << " speed_norm_mps=" << final.kinematics.speedNormMps << " du_body_dt_mps2=";
        if (final.duBodyDtMps2)
            output << *final.duBodyDtMps2;
        else
            output << "缺失";
        output << "\noutput=" << options.output.string() << '\n';
        return 0;
    } catch (const std::exception& e) {
        error << "failed phase=" << phase << " reason=" << e.what() << " accepted_steps=" << backend.stepCount()
              << " recorded_steps=" << recorded << " last_time_s=" << backend.timeS();
        if (!backend.lastAccepted())
            error << " no_last_accepted_snapshot";
        if (auto diagnostic = backend.diagnostic())
            error << " backend_phase=" << diagnostic->phase << " run_id=" << diagnostic->runId << " attempted_step=" << diagnostic->attemptedStep << " attempted_time_s=" << diagnostic->attemptedTimeS;
        error << '\n';
        return 1;
    } catch (...) {
        error << "failed phase=" << phase << " reason=non_standard_exception accepted_steps=" << backend.stepCount()
              << " recorded_steps=" << recorded << " last_time_s=" << backend.timeS() << '\n';
        return 1;
    }
}
} // namespace vehicle_adapter::detail
