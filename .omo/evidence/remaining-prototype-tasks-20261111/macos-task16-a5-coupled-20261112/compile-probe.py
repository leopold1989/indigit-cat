"""Reuse CMake compile/link flags to build a stand-alone production session witness."""
import json
import shlex
import subprocess
from pathlib import Path
from sys import argv

root, build, work, ninja = map(Path, argv[1:])
compilation, = (item for item in json.loads((build / "compile_commands.json").read_text())
                if Path(item["file"]).name == "prototype_session_tests.cpp")
compile_args = shlex.split(compilation["command"])
compile_args[compile_args.index("-o") + 1] = str(work / "joint_probe.o")
compile_args[compile_args.index("-c") + 1] = str(work / "joint_probe.cpp")
compile_args += ["-I", str(root / "tests")]
marker = " -o vehicle_prototype_session_tests "
link, = (line for line in subprocess.check_output(
    [str(ninja), "-C", str(build), "-t", "commands", "vehicle_prototype_session_tests"],
    text=True).splitlines() if marker in line)
before, after = link.split(marker)
link_args = [str(work / "joint_probe.o") if word == compilation["output"] else word
             for word in shlex.split(before.removeprefix(": && "))]
inputs = shlex.split(after)
link_args += ["-o", str(work / "joint_probe"), *inputs[:inputs.index("&&")]]
commands = (compile_args, link_args)
(work / "formal-compile-argv.json").write_text(json.dumps(commands, indent=2) + "\n")
for command in commands:
    subprocess.run(command, cwd=build, check=True)
