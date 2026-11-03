# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B scope_audit.py R2_CANDIDATE R3_CANDIDATE OUTPUT
from pathlib import Path
import ast
import hashlib
import json
import sys

before, after, output = (Path(value) for value in sys.argv[1:])
original = ast.parse(before.read_bytes())
changed = ast.parse(after.read_bytes())
compile(after.read_bytes(), str(after), 'exec')
helper = next(node for node in changed.body if isinstance(node, ast.FunctionDef) and node.name == 'require_task15_native_sources')
changed.body.remove(helper)

class CollapseDispatch(ast.NodeTransformer):
    count = 0
    def visit_If(self, node):
        self.generic_visit(node)
        if (len(node.body) == 1 and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Call) and isinstance(node.body[0].value.func, ast.Name)
                and node.body[0].value.func.id == 'require_task15_native_sources'):
            expected = ast.parse("self.report['task'] == 15", mode='eval').body
            assert ast.dump(node.test) == ast.dump(expected)
            assert len(node.orelse) == 1
            self.count += 1
            return node.orelse[0]
        return node

collapse = CollapseDispatch()
restored = collapse.visit(changed)
assert collapse.count == 2
assert ast.dump(restored, include_attributes=False) == ast.dump(original, include_attributes=False)
record = {'scenario': 'Only one new helper and two exact Task15-only dispatches; entire remaining AST unchanged',
    'binaryObservable': {'newHelpers': 1, 'exactTask15Dispatches': collapse.count, 'remainingAstIdentical': True,
        'nonTask15GuardUnchanged': True, 'syntaxCompiledWithoutExecution': True},
    'beforeSha256': hashlib.sha256(before.read_bytes()).hexdigest(), 'afterSha256': hashlib.sha256(after.read_bytes()).hexdigest(),
    'runtimeLaunches': 0, 'passed': True}
output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record))
