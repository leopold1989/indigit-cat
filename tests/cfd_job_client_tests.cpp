#include "cfd_job_client.hpp"

#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QEventLoop>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QPointer>
#include <QProcess>
#include <QTimer>
#include <QUuid>
#include <functional>
#include <iostream>
#include <stdexcept>
#include <vector>

using namespace vehicle::desktop;
using Outcome = CfdJobReply::Outcome;

namespace {
void require(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}
void writeFile(const QString& path, const QByteArray& bytes) {
    QFile file(path);
    require(file.open(QIODevice::WriteOnly), "open owned evidence/fixture file");
    require(file.write(bytes) == bytes.size(), "complete evidence/fixture write");
}
QByteArray readFile(const QString& path) {
    QFile file(path);
    require(file.open(QIODevice::ReadOnly), "read fixture/evidence");
    return file.readAll();
}
void waitUntil(const std::function<bool()>& predicate, int timeoutMs = 10000) {
    if (predicate())
        return;
    QEventLoop loop;
    QTimer poll, deadline;
    poll.setInterval(1);
    QObject::connect(&poll, &QTimer::timeout, &loop, [&] {
        if (predicate())
            loop.quit();
    });
    deadline.setSingleShot(true);
    QObject::connect(&deadline, &QTimer::timeout, &loop, &QEventLoop::quit);
    poll.start();
    deadline.start(timeoutMs);
    loop.exec();
    require(predicate(), "bounded event-loop wait expired");
}
void drainOperations() {
    waitUntil([] {
        QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
        return QCoreApplication::instance()->findChildren<QObject*>("cfd-cli-operation").empty();
    });
}

struct Harness {
    QString python, source, root;
    QString expectedModule;
    QHash<qint64, QString> births;
    CfdJobClientOptions options;
    int receipts = 0;
    int assertions = 0;

    void check(bool condition, const char* message) {
        ++assertions;
        require(condition, message);
    }
    void record(const QString& label, const CfdJobReply& reply, int ticks) {
        const auto prefix = root + QStringLiteral("/%1-%2").arg(++receipts).arg(label);
        writeFile(prefix + ".stdout.bin", reply.standardOutput);
        writeFile(prefix + ".stderr.bin", reply.standardError);
        QJsonObject object{{"label", label}, {"program", reply.program}, {"argv", QJsonArray::fromStringList(reply.arguments)}, {"cwd", reply.workingDirectory}, {"pid", reply.processId}, {"exit", reply.exitCode}, {"normalExit", reply.normalExit}, {"outcome", static_cast<int>(reply.outcome)}, {"diagnostic", reply.diagnostic}, {"stale", reply.stale}, {"requestId", static_cast<qint64>(reply.requestId)}, {"jobId", reply.selection.jobId}, {"runId", reply.selection.runId}, {"generation", reply.selection.generation}, {"stdoutBytes", reply.stdoutBytes}, {"stderrBytes", reply.stderrBytes}, {"timerTicksWhileChildRunning", ticks}, {"report", reply.report}, {"directChildExited", reply.processId > 0}, {"classification", label.startsWith("real-") ? "real-candidate-CLI; software job; no solver" : "software process fixture; no solver"}};
        object.insert("startedSignalUtc", births.value(reply.processId));
        object.insert("originalProcessPinned", reply.originalProcessPinned);
        object.insert("originalExitObserved", reply.originalExitObserved);
        object.insert("originalExitObservation", reply.originalExitObservation);
        writeFile(prefix + ".json", QJsonDocument(object).toJson());
    }
    CfdJobReply invoke(const QString& label, const CfdJobSelection& selection, CfdJobAction action,
                       const CfdJobClientOptions& config) {
        CfdJobClient client(config);
        check(client.selectJob(selection), "select absolute job identity");
        CfdJobReply result;
        bool received = false, running = false, closed = false;
        int starts = 0, settles = 0, ticks = 0;
        QTimer heartbeat;
        heartbeat.setInterval(1);
        QObject::connect(&heartbeat, &QTimer::timeout, &client, [&] {
            if (running)
                ++ticks;
        });
        QObject::connect(&client, &CfdJobClient::requestStarted, &client, [&](CfdJobReply reply) {
            ++starts;
            running = reply.processId > 0;
            births.insert(reply.processId, QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs));
        });
        QObject::connect(&client, &CfdJobClient::requestSettled, &client, [&](CfdJobReply) { ++settles; running = false; });
        QObject::connect(&client, &CfdJobClient::replyReady, &client, [&](CfdJobReply reply) {
            result = std::move(reply);
            received = true;
        });
        QObject::connect(&client, &CfdJobClient::closed, &client, [&] { closed = true; });
        heartbeat.start();
        const auto id = client.request(action);
        check(id != 0, "request accepted asynchronously");
        waitUntil([&] { return received; });
        check(result.requestId == id && result.selection == selection && !result.stale, "reply invocation association");
        check(settles == 1 && client.pendingRequests() == 0, "exactly one terminal observation per request");
        if (result.outcome != Outcome::FailedToStart)
            check(starts == 1 && ticks > 0, "event-loop timer responded while actual child was running");
        client.close();
        waitUntil([&] { return closed; });
        drainOperations();
        record(label, result, ticks);
        return result;
    }
    CfdJobSelection selection(const QString& path) {
        const auto value = QJsonDocument::fromJson(readFile(path)).object();
        return {path, value["jobId"].toString(), value["runId"].toString(), value["generation"].toInteger(-1)};
    }
    void makeJobs() {
        // Existing stdlib fixture factory, in an owned directory. This is an
        // assumed contract fixture, never native CFD or scientific evidence.
        const QString script = QStringLiteral(
            "from pathlib import Path\n"
            "import json,sys\n"
            "from tools.cfd.tests.test_job_contract import fixture\n"
            "root=Path(sys.argv[1])\n"
            "for name in ('valid','unverified'):\n"
            " p=root/name;p.mkdir()\n"
            " path,value=fixture(p)\n"
            " if name=='unverified':\n"
            "  value.update(execution='complete',recording='sealed')\n"
            "  path.write_text(json.dumps(value),encoding='utf-8')\n"
            "print(json.dumps({'moduleFile':str((Path.cwd()/'tools/cfd/job.py').resolve())}))\n");
        QProcess process;
        process.setProcessEnvironment(options.environment);
        process.setWorkingDirectory(source);
        process.setProgram(python);
        process.setArguments({"-B", "-c", script, root});
        bool done = false;
        qint64 factoryPid = 0;
        QObject::connect(&process, &QProcess::started, &process, [&] {
            factoryPid = process.processId();
            births.insert(factoryPid, QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs));
        });
        QObject::connect(&process, &QProcess::finished, &process, [&] { done = true; });
        QObject::connect(&process, &QProcess::errorOccurred, &process, [&](QProcess::ProcessError error) {
            if (error == QProcess::FailedToStart)
                done = true;
        });
        QTimer limit;
        limit.setSingleShot(true);
        QObject::connect(&limit, &QTimer::timeout, &process, &QProcess::kill);
        limit.start(10000);
        process.start();
        waitUntil([&] { return done; }, 15000);
        const auto factoryOutput = process.readAllStandardOutput();
        writeFile(root + "/factory.stdout.bin", factoryOutput);
        writeFile(root + "/factory.stderr.bin", process.readAllStandardError());
        writeFile(root + "/factory-process.json", QJsonDocument(QJsonObject{{"pid", factoryPid},
                                                                            {"startedSignalUtc", births.value(factoryPid)},
                                                                            {"program", python},
                                                                            {"cwd", source},
                                                                            {"argv", QJsonArray::fromStringList(process.arguments())},
                                                                            {"exit", process.exitCode()},
                                                                            {"normalExit", process.exitStatus() == QProcess::NormalExit}})
                                                      .toJson());
        check(process.exitStatus() == QProcess::NormalExit && process.exitCode() == 0, "real stdlib fixture factory exited successfully");
        expectedModule = QJsonDocument::fromJson(factoryOutput).object()["moduleFile"].toString();
        check(!expectedModule.isEmpty(), "factory reports source path resolved from fixed cwd");
        writeFile(root + "/malformed.json", "{not json");
    }
    void realCli() {
        const auto valid = selection(root + "/valid/job.json");
        const auto before = readFile(valid.jobFile);
        auto reply = invoke("real-preflight", valid, CfdJobAction::Preflight, options);
        check(reply.outcome == Outcome::Report && reply.exitCode == 3 && reply.report["status"] == "blocked",
              "valid missing-environment preflight stays blocked");
        check(reply.report["contractValid"].toBool() && !reply.report["blockers"].toArray().empty() &&
                  reply.report["solverLaunches"].toInt(-1) == 0,
              "real capability blockers, zero solver launches");
        check(reply.report["moduleFile"].toString() == expectedModule &&
                  QCryptographicHash::hash(readFile(expectedModule), QCryptographicHash::Sha256) ==
                      QCryptographicHash::hash(readFile(source + "/tools/cfd/job.py"), QCryptographicHash::Sha256),
              "actual candidate service module");
        const QStringList expected{"-B", "-m", "tools.cfd.job", "preflight", "--job", valid.jobFile};
        check(reply.arguments == expected && reply.program == python && reply.workingDirectory == source, "fixed argv/interpreter/cwd");
        reply = invoke("real-start", valid, CfdJobAction::Start, options);
        check(reply.outcome == Outcome::Report && reply.exitCode == 3 && reply.report["status"] == "blocked", "start cannot bypass authority gate");
        reply = invoke("real-status", selection(root + "/unverified/job.json"), CfdJobAction::Status, options);
        check(reply.outcome == Outcome::Report && reply.exitCode == 8 && reply.report["execution"] == "unknown" &&
                  reply.report["recording"] == "unknown" && reply.report["reportedExecution"] == "complete",
              "unverified complete reopens unknown");
        reply = invoke("real-cancel", valid, CfdJobAction::Cancel, options);
        check(reply.outcome == Outcome::Report && reply.exitCode == 8 && reply.report["execution"] == "unknown" &&
                  reply.report["signalsSent"].toInt(-1) == 0 && !reply.report.contains("cleanupConfirmed"),
              "cancel needs owned cleanup proof");
        reply = invoke("real-continue", valid, CfdJobAction::Continue, options);
        check(reply.outcome == Outcome::Report && reply.exitCode == 3 && reply.report["status"] == "blocked" &&
                  reply.report["newRunCreated"].isBool() && !reply.report["newRunCreated"].toBool(),
              "continue does not create an unauthorized run");
        check(readFile(valid.jobFile) == before, "real actions preserve frozen input job bytes");
        auto bad = valid;
        bad.jobFile = root + "/malformed.json";
        reply = invoke("real-malformed-job", bad, CfdJobAction::Preflight, options);
        check(reply.outcome == Outcome::Report && reply.exitCode == 2 && reply.report["code"].isString() &&
                  !reply.report["reason"].toString().isEmpty(),
              "real malformed input produces explicit contract error");
    }
    QString makeSoftwareModule() {
        const auto dir = root + "/software-process-fixture";
        require(QDir().mkpath(dir + "/tools/cfd"), "create owned software module");
        writeFile(dir + "/tools/__init__.py", "");
        writeFile(dir + "/tools/cfd/__init__.py", "");
        writeFile(dir + "/tools/cfd/job.py", R"PY(
# Software-only child fixture: exercises QProcess, never a CFD backend.
import json,os,pathlib,sys,time
mode=pathlib.Path(sys.argv[-1]).stem
action=sys.argv[1]
print('software fixture pid='+str(os.getpid()),file=sys.stderr,flush=True)
if mode=='timeout': time.sleep(2)
else: time.sleep(.15)
if mode=='stdout-overflow': sys.stdout.write('x'*1048576);sys.stdout.flush()
elif mode=='stderr-overflow': sys.stderr.write('e'*1048576);sys.stderr.flush()
elif mode=='malformed': print('{bad')
elif mode=='duplicate': print('{"execution":"complete","execution":"unknown"}')
elif mode=='empty': print('{}')
elif mode=='wrong-type': print('{"execution":true}')
else:
 r={'action':action,'execution':'unknown','reason':'software fixture only; no cleanup proof'}
 if mode=='wrong-run': r['runId']='different-run'
 if mode=='wrong-job': r['jobId']='different-job'
 if mode=='wrong-generation': r['generation']=42
 if mode=='wrong-action': r['action']='start'
 if mode=='ack': r={'accepted':True}
 if mode=='query-exit-zero': r.update(contractExit=6,recording='partial',execution='failed')
 if mode=='forged-full': r.update(execution='complete',executionVerified=True,exitConfirmed=True)
 if mode=='cancelled': r['execution']='cancelled'
 if mode=='failure': r['execution']='complete'
 print(json.dumps(r),flush=True)
 if mode=='failure': sys.exit(7)
 if mode=='cancelled': sys.exit(4)
)PY");
        return dir;
    }
    void software(const QString& dir) {
        auto config = options;
        config.serviceDirectory = dir;
        auto selected = selection(root + "/valid/job.json");
        const auto call = [&](const QString& mode, const CfdJobClientOptions& current) {
            auto value = selected;
            value.jobFile = root + "/" + mode + ".json";
            return invoke("fixture-" + mode, value, CfdJobAction::Status, current);
        };
        auto reply = call("delayed", config);
        check(reply.outcome == Outcome::Report && reply.report["execution"] == "unknown", "delayed subprocess report");
        for (const auto* mode : {"malformed", "duplicate", "empty", "wrong-type"})
            check(call(mode, config).outcome == Outcome::MalformedProtocol, "malformed/ambiguous report rejected");
        for (const auto* mode : {"wrong-run", "wrong-job", "wrong-generation", "wrong-action"})
            check(call(mode, config).outcome == Outcome::IdentityMismatch, "service identity mismatch diagnosed");
        reply = call("failure", config);
        check(reply.outcome == Outcome::ProcessFailure && reply.exitCode == 7, "success-looking stdout cannot hide child failure");
        auto ack = selected;
        ack.jobFile = root + "/ack.json";
        reply = invoke("fixture-ack", ack, CfdJobAction::Cancel, config);
        check(reply.outcome == Outcome::Report && reply.report["accepted"].isBool() &&
                  reply.report["accepted"].toBool() && !reply.report.contains("cleanupConfirmed") &&
                  !reply.report.contains("execution"),
              "actual Boolean ACK shape is not cleanup or completion");
        reply = call("query-exit-zero", config);
        check(reply.exitCode == 0 && reply.report["contractExit"].toInt() == 6 && reply.report["execution"] == "failed" &&
                  reply.report["recording"] == "partial",
              "query exit zero preserves original run failure");
#ifdef Q_OS_WIN
        check(reply.originalProcessPinned && reply.originalExitObserved &&
                  reply.originalExitObservation["signalled"].toBool() &&
                  reply.originalExitObservation["pid"].toInteger() == reply.processId,
              "actual original child handle/birth is retained through signalled exit");
#endif
        reply = call("forged-full", config);
        check(reply.outcome == Outcome::Report && reply.report["execution"] == "unknown" &&
                  !reply.report["executionVerified"].toBool() && reply.report["contractExit"].toInt() == 8,
              "JSON full/self-exit fields never create full original closure");
        reply = call("cancelled", config);
        check(reply.outcome == Outcome::Report && reply.exitCode == 4 && reply.report["execution"] == "cancelled" &&
                  !reply.report.contains("cleanupConfirmed"),
              "documented cancellation exit is a report, not cleanup proof");
        config.stdoutLimitBytes = 2048;
        config.stderrLimitBytes = 1024;
        for (const auto* mode : {"stdout-overflow", "stderr-overflow"}) {
            reply = call(mode, config);
            check(reply.outcome == Outcome::OutputLimit && reply.standardOutput.size() <= config.stdoutLimitBytes &&
                      reply.standardError.size() <= config.stderrLimitBytes && reply.report.isEmpty(),
                  "both channels bounded and truncation fails explicitly");
            check(reply.stdoutBytes > config.stdoutLimitBytes || reply.stderrBytes > config.stderrLimitBytes, "actual child exceeded bound");
        }
        config.requestTimeoutMs = 200;
        reply = call("timeout", config);
        check(reply.outcome == Outcome::Timeout && !reply.diagnostic.isEmpty() && reply.report.isEmpty(), "child timeout leaves cleanup unknown");
        config = options;
        config.pythonExecutable = root + "/missing-python.exe";
        reply = invoke("fixture-missing-python", selected, CfdJobAction::Status, config);
        check(reply.outcome == Outcome::FailedToStart && !reply.diagnostic.isEmpty() && reply.processId == 0, "missing fixed interpreter diagnosed");
    }
    void lifecycle(const QString& dir) {
        auto config = options;
        config.serviceDirectory = dir;
        auto selected = selection(root + "/valid/job.json");
        selected.jobFile = root + "/delayed.json";
        CfdJobClient client(config);
        QString invalidReason;
        check(client.request(CfdJobAction::Start, &invalidReason) == 0 && !invalidReason.isEmpty(), "missing selection cannot become a default job");
        auto invalid = selected;
        invalid.jobFile = "relative.json";
        check(!client.selectJob(invalid, &invalidReason), "reject relative job path before launching a child");
        invalid = selected;
        invalid.generation = -1;
        check(!client.selectJob(invalid, &invalidReason), "missing generation cannot silently become zero");
        check(client.selectJob(selected), "select first run");
        std::vector<CfdJobReply> settled, delivered;
        QHash<quint64, bool> startedStale;
        QHash<quint64, bool> expectedStartedStale;
        auto latestRequestedAction = CfdJobAction::Status;
        int starts = 0;
        bool closed = false;
        QObject::connect(&client, &CfdJobClient::requestStarted, &client, [&](CfdJobReply reply) {
            ++starts;
            startedStale.insert(reply.requestId, reply.stale);
            expectedStartedStale.insert(reply.requestId, reply.action != latestRequestedAction);
            births.insert(reply.processId, QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs));
        });
        QObject::connect(&client, &CfdJobClient::requestSettled, &client, [&](CfdJobReply reply) { settled.push_back(std::move(reply)); });
        QObject::connect(&client, &CfdJobClient::replyReady, &client, [&](CfdJobReply reply) { delivered.push_back(std::move(reply)); });
        QObject::connect(&client, &CfdJobClient::closed, &client, [&] { closed = true; });
        const auto first = client.request(CfdJobAction::Status);
        waitUntil([&] { return starts == 1; });
        ++selected.generation;
        selected.jobId = "new-job";
        selected.runId = "new-run";
        check(client.selectJob(selected), "rapid job/run/generation switch");
        const auto second = client.request(CfdJobAction::Status);
        QString why;
        check(client.request(CfdJobAction::Cancel, &why) == 0 && !why.isEmpty(), "in-flight resource cap rejects third subprocess");
        waitUntil([&] { return settled.size() == 2; });
        check(first != second && delivered.size() == 1 && delivered[0].requestId == second && delivered[0].selection == selected,
              "old run cannot deliver into newly selected run");
        int stale = 0;
        for (const auto& reply : settled) {
            stale += reply.stale;
            record("fixture-run-switch", reply, 0);
        }
        check(stale == 1, "one old request discarded");
        // Same run, newer request must also suppress an older observation.
        settled.clear();
        delivered.clear();
        const auto status = client.request(CfdJobAction::Status);
        latestRequestedAction = CfdJobAction::Cancel;
        const auto cancel = client.request(CfdJobAction::Cancel);
        check(status != 0 && cancel != 0, "rapid same-run status/cancel");
        waitUntil([&] { return settled.size() == 2; });
        check(delivered.size() == 1 && delivered[0].action == CfdJobAction::Cancel, "latest request association wins within one run");
        QJsonArray startAudit;
        for (const auto& reply : settled) {
            record("fixture-request-switch", reply, 0);
            startAudit.append(QJsonObject{{"requestId", static_cast<qint64>(reply.requestId)},
                                          {"startedObserved", startedStale.contains(reply.requestId)},
                                          {"startedStale", startedStale.value(reply.requestId)},
                                          {"expectedStaleAtStart", expectedStartedStale.value(reply.requestId)},
                                          {"settledStale", reply.stale}});
        }
        writeFile(root + "/same-run-start-audit.json", QJsonDocument(startAudit).toJson());
        check(startedStale.contains(status) && startedStale.contains(cancel) &&
                  startedStale.value(status) == expectedStartedStale.value(status) &&
                  startedStale.value(cancel) == expectedStartedStale.value(cancel) && !startedStale.value(cancel),
              "start audit snapshots match the latest submitted action at emission");
        for (const auto& reply : settled)
            check(reply.stale == (reply.requestId == status), "superseded same-run reply is stale only at settlement");
        check(delivered[0].requestId == cancel, "superseded status request never reaches UI");
        settled.clear();
        delivered.clear();
        check(client.request(CfdJobAction::Status) != 0, "close with active command");
        client.close();
        check(!closed && client.request(CfdJobAction::Start, &why) == 0, "close is async and prevents new requests");
        waitUntil([&] { return closed; });
        check(delivered.empty() && settled.size() == 1 && settled[0].stale && client.pendingRequests() == 0,
              "close drains child without delivery or cleanup claim");
        record("fixture-close", settled[0], 0);
        drainOperations();

        auto* doomed = new CfdJobClient(config);
        check(doomed->selectJob(selected), "destruction selected identity");
        bool born = false;
        int callbacks = 0;
        CfdJobReply birth;
        QObject::connect(doomed, &CfdJobClient::requestStarted, QCoreApplication::instance(), [&](CfdJobReply reply) {
            born = true;
            birth = reply;
            births.insert(reply.processId, QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs));
        });
        QObject::connect(doomed, &CfdJobClient::replyReady, QCoreApplication::instance(), [&](CfdJobReply) { ++callbacks; });
        check(doomed->request(CfdJobAction::Status) != 0, "destruction request accepted");
        waitUntil([&] { return born; });
        const auto operations = QCoreApplication::instance()->findChildren<QObject*>("cfd-cli-operation");
        check(operations.size() == 1, "one independent child lifetime owner");
        QPointer<QObject> operation = operations[0];
        auto* child = operation->findChild<QProcess*>("cfd-cli-process");
        check(child && child->processId() == birth.processId, "actual owned QProcess identified before consumer destruction");
        bool childExited = false;
        int childExit = -1;
        QObject::connect(child, &QProcess::finished, QCoreApplication::instance(), [&](int code, QProcess::ExitStatus status) {
            childExited = status == QProcess::NormalExit;
            childExit = code;
        });
        QElapsedTimer elapsed;
        elapsed.start();
        delete doomed;
        const auto destructorMs = elapsed.elapsed();
        check(operation && callbacks == 0, "destroying consumer leaves active operation owned and guarded");
        drainOperations();
        check(!operation && callbacks == 0 && childExited && childExit == 0,
              "child finishes and lifetime owner destroyed with no stale consumer call");
        writeFile(root + "/destruction.json", QJsonDocument(QJsonObject{{"pid", birth.processId},
                                                                        {"program", birth.program},
                                                                        {"argv", QJsonArray::fromStringList(birth.arguments)},
                                                                        {"cwd", birth.workingDirectory},
                                                                        {"startedSignalUtc", births.value(birth.processId)},
                                                                        {"destructorMs", destructorMs},
                                                                        {"operationDestroyedAfterDrain", operation.isNull()},
                                                                        {"consumerCallbacks", callbacks},
                                                                        {"directChildExited", childExited},
                                                                        {"exit", childExit},
                                                                        {"cleanupClaimed", false}})
                                                  .toJson());
        // A receiver can delete the client directly from its observation signal.
        auto* reentrant = new CfdJobClient(config);
        reentrant->selectJob(selected);
        QPointer<CfdJobClient> guard = reentrant;
        QObject::connect(reentrant, &CfdJobClient::requestStarted, QCoreApplication::instance(), [&](CfdJobReply reply) {
            births.insert(reply.processId, QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs));
        });
        QObject::connect(reentrant, &CfdJobClient::requestSettled, QCoreApplication::instance(), [this, reentrant](CfdJobReply reply) {
            record("fixture-reentrant-destruction", reply, 0);
            delete reentrant;
        });
        check(reentrant->request(CfdJobAction::Status) != 0, "reentrant destruction accepted");
        waitUntil([&] { return !guard; });
        drainOperations();
        check(!guard, "settled receiver can safely destroy client");
    }
};
} // namespace

int main(int argc, char** argv) {
    QCoreApplication app(argc, argv);
    try {
        require(argc == 4, "arguments: explicit-python source-root owned-evidence-root");
        Harness h;
        h.python = app.arguments().at(1);
        h.source = app.arguments().at(2);
        const auto evidence = app.arguments().at(3);
        h.root = evidence + "/run-" + QUuid::createUuid().toString(QUuid::WithoutBraces);
        require(QDir().mkpath(h.root + "/tmp"), "create unique owned evidence and temp directory");
        auto environment = QProcessEnvironment::systemEnvironment();
        for (const auto* key : {"TMP", "TEMP", "TMPDIR"})
            environment.insert(key, h.root + "/tmp");
        environment.insert("PYTHONDONTWRITEBYTECODE", "1");
        environment.insert("PYTHONIOENCODING", "utf-8");
        // Do not inherit Python module overrides from an editor/test host.
        environment.remove("PYTHONPATH");
        environment.remove("PYTHONHOME");
        h.options = {h.python, h.source, environment, 10000, 65536, 16384};
        h.makeJobs();
        h.realCli();
        const auto software = h.makeSoftwareModule();
        h.software(software);
        h.lifecycle(software);
        drainOperations();
        QJsonObject hashes;
        for (const auto& path : {h.python, h.source + "/tools/cfd/job.py", h.source + "/src/cfd_job_client.cpp",
                                 h.source + "/src/cfd_job_client.hpp", h.source + "/tests/cfd_job_client_tests.cpp", QCoreApplication::applicationFilePath()})
            hashes.insert(path, QString::fromLatin1(QCryptographicHash::hash(readFile(path), QCryptographicHash::Sha256).toHex()));
        writeFile(h.root + "/summary.json", QJsonDocument(QJsonObject{{"assertions", h.assertions}, {"processReceipts", h.receipts}, {"remainingOperationObjects", 0}, {"sourceAndBinarySha256", hashes}, {"scientificValidation", "NOT_RUN"}, {"independentReview", "PENDING; both planned gates DeepSeek family"}}).toJson());
        std::cout << "PASS cfd.qt_client assertions=" << h.assertions << " processReceipts=" << h.receipts
                  << " evidence=" << h.root.toUtf8().constData() << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "FAIL cfd.qt_client: " << error.what() << '\n';
        drainOperations();
        return 1;
    }
}
