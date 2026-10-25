#include "cfd_job_client.hpp"

#include "strict_json.hpp"
#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QPointer>
#include <QProcess>
#include <QThread>
#include <QTimer>
#include <algorithm>
#include <functional>
#include <stdexcept>
#include <utility>

namespace vehicle::desktop {
namespace {
QString actionName(CfdJobAction action) {
    switch (action) {
    case CfdJobAction::Preflight:
        return QStringLiteral("preflight");
    case CfdJobAction::Start:
        return QStringLiteral("start");
    case CfdJobAction::Status:
        return QStringLiteral("status");
    case CfdJobAction::Cancel:
        return QStringLiteral("cancel");
    case CfdJobAction::Continue:
        return QStringLiteral("continue");
    }
    return {};
}

void parseReply(CfdJobReply& reply) {
    using Outcome = CfdJobReply::Outcome;
    try {
        const auto strict = dynamic_io::parse(std::string_view(reply.standardOutput.constData(),
                                                               reply.standardOutput.size()));
        if (strict.kind != dynamic_io::Json::Kind::Object)
            throw std::runtime_error("Expected one JSON object");
        reply.report = QJsonDocument::fromJson(reply.standardOutput).object();
        const auto& report = reply.report;
        bool described = false;
        for (const auto* key : {"reason", "status", "execution"}) {
            if (report.contains(key)) {
                if (!report[key].isString() || report[key].toString().isEmpty())
                    throw std::runtime_error("Invalid report description");
                described = true;
            }
        }
        // Current configured cancel returns an identity-bound ACK, not cleanup.
        if (reply.action == CfdJobAction::Cancel && report.contains("accepted")) {
            if (!report["accepted"].isBool())
                throw std::runtime_error("Invalid cancel acknowledgment");
            described = true;
        }
        if (!described)
            throw std::runtime_error("Missing reason/status/execution");
        // Current preflight and error reports omit identity; bind them to the
        // invocation. When the service supplies identity, it must agree exactly.
        for (const auto& pair : {std::pair{"jobId", reply.selection.jobId},
                                 std::pair{"action", actionName(reply.action)}}) {
            if (report.contains(pair.first) && report[pair.first] != pair.second) {
                reply.outcome = Outcome::IdentityMismatch;
                reply.diagnostic = QStringLiteral("Service %1 differs from request").arg(pair.first);
                return;
            }
        }
        const bool child = reply.action == CfdJobAction::Continue && report.contains("parentRunId");
        const auto runKey = child ? "parentRunId" : "runId";
        if ((report.contains(runKey) && report[runKey] != reply.selection.runId) ||
            (!child && report.contains("generation") &&
             strict.at("generation").uint64() != static_cast<std::uint64_t>(reply.selection.generation))) {
            reply.outcome = Outcome::IdentityMismatch;
            reply.diagnostic = QStringLiteral("Service run/generation differs from request");
            return;
        }
        // Only documented CLI operation exits carry reports. Even exit zero is
        // just an observation; contractExit/execution/recording remain untouched.
        if (reply.exitCode != 0 && reply.exitCode != 2 && reply.exitCode != 3 && reply.exitCode != 4 && reply.exitCode != 5 &&
            reply.exitCode != 6 && reply.exitCode != 8 && reply.exitCode != 124) {
            reply.outcome = Outcome::ProcessFailure;
            reply.diagnostic = QStringLiteral("Unexpected CLI exit %1").arg(reply.exitCode);
            return;
        }
        reply.outcome = Outcome::Report;
    } catch (const std::exception& error) {
        reply.outcome = Outcome::MalformedProtocol;
        reply.diagnostic = QStringLiteral("Malformed CLI report: %1").arg(QString::fromUtf8(error.what()));
    }
}

// Independent of the consumer's lifetime. Delete only after the direct CLI has
// exited, so QProcess destruction never performs a GUI-thread synchronous wait.
class Operation final : public QObject {
  public:
    Operation(const CfdJobClientOptions& options, CfdJobReply reply,
              std::function<void(CfdJobReply)> started, std::function<void(CfdJobReply)> finished)
        : QObject(QCoreApplication::instance()), reply_(std::move(reply)),
          finished_(std::move(finished)), stdoutLimit_(options.stdoutLimitBytes), stderrLimit_(options.stderrLimitBytes) {
        setObjectName(QStringLiteral("cfd-cli-operation"));
        process_.setParent(this);
        process_.setObjectName(QStringLiteral("cfd-cli-process"));
        process_.setProgram(reply_.program);
        process_.setArguments(reply_.arguments);
        process_.setWorkingDirectory(reply_.workingDirectory);
        auto environment = options.environment;
        environment.insert(QStringLiteral("PYTHONDONTWRITEBYTECODE"), QStringLiteral("1"));
        process_.setProcessEnvironment(environment);
        connect(&process_, &QProcess::started, this, [this, started = std::move(started)] {
            reply_.processId = process_.processId();
            process_.closeWriteChannel();
            started(reply_);
        });
        connect(&process_, &QProcess::readyReadStandardOutput, this, [this] { drain(QProcess::StandardOutput); });
        connect(&process_, &QProcess::readyReadStandardError, this, [this] { drain(QProcess::StandardError); });
        connect(&process_, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
            if (error == QProcess::FailedToStart) {
                reply_.outcome = CfdJobReply::Outcome::FailedToStart;
                reply_.diagnostic = process_.errorString();
                finish();
            } else if (!forced_) {
                reply_.outcome = CfdJobReply::Outcome::ProcessFailure;
                reply_.diagnostic = process_.errorString();
                forced_ = true;
                process_.kill();
            }
        });
        connect(&process_, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
            drain(QProcess::StandardOutput);
            drain(QProcess::StandardError);
            reply_.exitCode = code;
            reply_.normalExit = status == QProcess::NormalExit;
            if (!forced_ && reply_.normalExit)
                parseReply(reply_);
            finish();
        });
        timer_.setSingleShot(true);
        connect(&timer_, &QTimer::timeout, this, [this] {
            if (!forced_) {
                forced_ = true;
                reply_.outcome = CfdJobReply::Outcome::Timeout;
                reply_.diagnostic = QStringLiteral("CLI observation deadline exceeded; run/cleanup unknown");
                // Only this QProcess, never WSL or a solver/process group. This
                // transport abort cannot establish service-side cleanup.
                process_.kill();
            }
        });
        timer_.start(options.requestTimeoutMs);
        process_.start();
    }

  private:
    void drain(QProcess::ProcessChannel channel) {
        process_.setReadChannel(channel);
        auto& output = channel == QProcess::StandardOutput ? reply_.standardOutput : reply_.standardError;
        auto& count = channel == QProcess::StandardOutput ? reply_.stdoutBytes : reply_.stderrBytes;
        const auto limit = channel == QProcess::StandardOutput ? stdoutLimit_ : stderrLimit_;
        char buffer[4096];
        // Fixed chunks avoid an unbounded readAll copy; discard only after
        // recording a hard transport failure, never a successful truncated report.
        while (process_.bytesAvailable() > 0) {
            const auto size = process_.read(buffer, sizeof buffer);
            if (size <= 0)
                break;
            count += size;
            output.append(buffer, std::min<qsizetype>(size, limit - output.size()));
            if (count > limit && !forced_) {
                forced_ = true;
                reply_.outcome = CfdJobReply::Outcome::OutputLimit;
                reply_.diagnostic = QStringLiteral("CLI output limit exceeded; report incomplete, cleanup unknown");
                process_.kill();
            }
        }
    }
    void finish() {
        if (done_)
            return;
        done_ = true;
        timer_.stop();
        deleteLater();
        finished_(std::move(reply_));
    }
    CfdJobReply reply_;
    std::function<void(CfdJobReply)> finished_;
    qsizetype stdoutLimit_;
    qsizetype stderrLimit_;
    QProcess process_;
    QTimer timer_;
    bool forced_ = false;
    bool done_ = false;
};
} // namespace

CfdJobClient::CfdJobClient(CfdJobClientOptions options, QObject* parent)
    : QObject(parent), options_(std::move(options)) {
    if (!QCoreApplication::instance() || thread() != QCoreApplication::instance()->thread() ||
        !QDir::isAbsolutePath(options_.pythonExecutable) ||
        !QDir::isAbsolutePath(options_.serviceDirectory) || !QFileInfo(options_.serviceDirectory).isDir() ||
        options_.requestTimeoutMs <= 0 || options_.stdoutLimitBytes <= 0 || options_.stderrLimitBytes <= 0)
        throw std::invalid_argument("CFD client requires explicit absolute Python/cwd and positive transport bounds");
    qRegisterMetaType<CfdJobReply>();
}

CfdJobClient::~CfdJobClient() = default;

bool CfdJobClient::selectJob(CfdJobSelection selection, QString* error) {
    Q_ASSERT(thread() == QThread::currentThread());
    if (closing_ || !QDir::isAbsolutePath(selection.jobFile) || selection.jobId.isEmpty() ||
        selection.runId.isEmpty() || selection.generation < 0) {
        if (error)
            *error = QStringLiteral("Closed client or missing absolute job path/job/run/generation");
        return false;
    }
    selection_ = std::move(selection);
    ++selectionEpoch_;
    latestRequest_ = 0;
    return true;
}

quint64 CfdJobClient::request(CfdJobAction action, QString* error) {
    Q_ASSERT(thread() == QThread::currentThread());
    if (closing_ || selectionEpoch_ == 0 || pending_ >= 2 || actionName(action).isEmpty()) {
        if (error)
            *error = QStringLiteral("Client closed, no job selected, invalid action, or two CLI requests still draining");
        return 0;
    }
    CfdJobReply reply;
    reply.requestId = ++nextRequest_;
    latestRequest_ = reply.requestId;
    reply.selection = selection_;
    reply.action = action;
    reply.program = options_.pythonExecutable;
    reply.arguments = {QStringLiteral("-B"), QStringLiteral("-m"), QStringLiteral("tools.cfd.job"),
                       actionName(action), QStringLiteral("--job"), selection_.jobFile};
    reply.workingDirectory = options_.serviceDirectory;
    const quint64 id = reply.requestId;
    const quint64 epoch = selectionEpoch_;
    ++pending_;
    const QPointer<CfdJobClient> guard(this);
    new Operation(options_, std::move(reply), [guard, epoch](CfdJobReply started) {
        if (guard) {
            started.stale = guard->closing_ || epoch != guard->selectionEpoch_ || started.requestId != guard->latestRequest_;
            emit guard->requestStarted(std::move(started));
        } }, [guard, epoch](CfdJobReply finished) {
        if (guard)
            guard->settle(std::move(finished), epoch); });
    return id;
}

void CfdJobClient::settle(CfdJobReply reply, quint64 epoch) {
    --pending_;
    reply.stale = closing_ || epoch != selectionEpoch_ || reply.requestId != latestRequest_;
    const QPointer<CfdJobClient> guard(this);
    emit requestSettled(reply);
    if (!guard)
        return;
    if (!reply.stale && !closing_ && epoch == selectionEpoch_ && reply.requestId == latestRequest_)
        emit replyReady(std::move(reply));
    if (guard && closing_ && pending_ == 0)
        notifyClosed();
}

void CfdJobClient::notifyClosed() {
    if (!closedEmitted_) {
        closedEmitted_ = true;
        emit closed();
    }
}

void CfdJobClient::close() {
    Q_ASSERT(thread() == QThread::currentThread());
    if (closing_)
        return;
    closing_ = true;
    if (pending_ == 0)
        QTimer::singleShot(0, this, [this] { notifyClosed(); });
}
} // namespace vehicle::desktop
