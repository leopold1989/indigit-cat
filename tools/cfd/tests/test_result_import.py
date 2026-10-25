"""v2606 FORMAT fixtures, not solver outputs or scientific acceptance.

The independent oracle is the divergence theorem on a 2 x 3 x 4 m box:
F_p=-V grad(p), M_p=(centre-Q) cross F_p. A specified tangential traction
on the +X face has F_v=A*t and M_v=(face-centre-Q) cross F_v.
The fluid mesh is a real 26-cell structured shell with 48 internal faces;
the missing central cell is the body. No importer math generates the oracle.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

from tools.cfd import contracts as c
from tools.cfd import result_import as importer


# SIZE_OK: all test writes must stay in the two-file task14 ownership boundary.
ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / 'docs/design/cfd-contract-examples/valid-fixed-node.json'
Q = (.25, -.5, 1.25)
RHO = 2.
GRADIENT = (2., 3., 5.)
BODY_CENTRE = (2., 3.5, 5.)
SHEAR_CENTRE = (3., 3.5, 5.)
TRACTION = (0., 2., -3.)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(value) -> bytes:
    return (json.dumps(value, allow_nan=False, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8')


def xyz(value) -> str:
    return '(' + ' '.join(format(v, '.17g') for v in value) + ')'


def foam_header(kind: str, name: str, location: str = 'constant/polyMesh') -> str:
    # Real v2606 solver writers emit 'Version:  2606' in the standard banner;
    # user-authored dictionaries may spell it 'v2606'. Both normalize to 2606.
    banner = ('/*--------------------------------*- C++ -*----------------------------------*\\\n'
              '| =========                 |                                                 |\n'
              '| \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox           |\n'
              '|  \\\\    /   O peration     | Version:  2606                                  |\n'
              '|   \\\\  /    A nd           | Website:  www.openfoam.com                      |\n'
              '|    \\\\/     M anipulation  |                                                 |\n'
              '\\*---------------------------------------------------------------------------*/\n')
    return banner + f'FoamFile {{ version 2.0; format ascii; class {kind}; location "{location}"; object {name}; }}\n'


def oracle() -> dict:
    # Analytic continuum integrals, independent of topology, parser and quadrature.
    volume = 2 * 3 * 4
    area = 3 * 4
    fp = [-volume*g for g in GRADIENT]
    fv = [area*t for t in TRACTION]
    moments = []
    for centre, f in ((BODY_CENTRE, fp), (SHEAR_CENTRE, fv)):
        x, y, z = [a-b for a, b in zip(centre, Q)]
        moments.append([y*f[2]-z*f[1], z*f[0]-x*f[2], x*f[1]-y*f[0]])
    return {'pressure': {'force': fp, 'moment': moments[0]},
            'viscous': {'force': fv, 'moment': moments[1]},
            'porous': {'force': [0., 0., 0.], 'moment': [0., 0., 0.]},
            'total': {'force': [a+b for a, b in zip(fp, fv)],
                      'moment': [a+b for a, b in zip(*moments)]}}


class Fixture:
    """Writes original software-generated files, with no solver execution claim."""

    def __init__(self, root: Path, pressure: str = 'Pa', shear: str | None = None):
        self.root = root
        root.mkdir(parents=True)
        self.pressure_kind = pressure
        self.shear_kind = pressure if shear is None else shear
        self.files: dict[str, tuple[str, str]] = {}
        self.record = json.loads(EXAMPLE.read_text('utf-8'))['nodes'][0]['evidence']
        self.job_id, self.run_id = str(uuid.uuid4()), str(uuid.uuid4())
        self.analytic = oracle()
        self.write_mesh()
        self.record.update(id='software-box-v2606', geometryId='', configId='',
                           synthetic=True, provenance='assumed', sourceType='synthetic_fixture')
        self.record['condition'] = dict(U=10., beta=0., h=.2, theta=0., phi=0., alpha=0.)
        self.record['reference'].update(referencePointBodyFromO_m=list(Q), referenceArea_m2=12., referenceLength_m=2.)
        self.record['fluid'].update(rho_kg_m3=RHO, nu_m2_s=1.5e-5, provenance='assumed', sourceRef='normalization')
        self.record['source'].update(organization='Original software fixture; NO CFD SOLVER RUN',
            revision='task14-box-format-fixture-1', url='urn:synthetic:task14-box', licenseRef='license',
            rawRef='force', provenance='assumed', frame='BODY_X_FORWARD_Y_LEFT_Z_UP',
            rotationBodyFromSource=[[1, 0, 0], [0, 1, 0], [0, 0, 1]], originOffsetBody_m=[0, 0, 0],
            momentReferenceSource_m=list(Q), normalizationRef='normalization')
        self.record['run'].update(jobId=self.job_id, runId=self.run_id, caseId='box-format-case',
            gridId='structured-shell', generation=0, execution='partial', recording='unsealed',
            flowRegime='steady', solverVersion='OpenCFD-v2606', solverReceiptRef='receipt',
            settingsRef='settings', meshRef='faces', historyRef='force', residualRef='notrun', massFluxRef='notrun')
        self.record['boundary'].update(ground='fixed', wheels='absent', cooling='sealed original analytic box',
            turbulenceModel='kOmegaSST', wallTreatment='software fixture only', geometryRef='geometry',
            configRef='settings', surfaceSet=sorted(n for n in self.patch_faces if n != 'farfield'),
            coverage='closed_declared_body')
        dimensions = '[1 -1 -2 0 0 0 0]' if pressure == 'Pa' else '[0 2 -2 0 0 0 0]'
        self.record['pressure'].update(representation=pressure, dimensions=dimensions,
            referencePressure_Pa=50., density_kg_m3=RHO, qRef_Pa=None, hydrostatic='not_applicable',
            conversion='identity' if pressure == 'Pa' else 'multiply_rho_once', evidenceRef='normalization')
        self.record['fields'] = dict(associationRef='association', pRef='p', uRef='U', wallShearRef='shear', volumeRef='owner')
        # Valid declaration scaffolding, deliberately unrelated to the observations.
        # The importer must replace EVERY load and canonical component from files.
        self.record['loads'] = {'forceUnit': 'N', 'momentUnit': 'N*m', 'authority': 'raw_forces',
            'forceCoeffsRef': None, **{n: {'force': [0, 0, 0], 'moment': [0, 0, 0]} for n in self.analytic}}
        self.record['canonical'] = dict(forceBody_N=[0, 0, 0], momentAtQBody_Nm=[0, 0, 0],
                                       coefficients=[0]*6, conversionRef='normalization')
        self.record['qualityProfile'] = dict(profileId='software-format-only', status='fixture_only', approvalRef=None,
                                             reason='No solver, native version run or scientific admission')
        self.record['quality'] = {n: dict(state='unknown', evidenceRefs=[], reason='Not run in software fixture')
                                  for n in c.QUALITY_LAYERS}
        self.put('geometry', 'geometry.txt', b'Original 2 x 3 x 4 m analytic box; not CAD or measured vehicle\n', 'original_geometry')
        self.put('license', 'LICENSE.txt', b'Original software fixture; local test and redistribution permitted.\n', 'license')
        self.put('notrun', 'NOT_RUN.txt', b'NO SOLVER RUN. No residual/mass-flux/scientific validation evidence.\n', 'fixture_limitations')
        self.put('receipt', 'receipt.json', dump({'kind': 'software_fixture', 'nativeVersionRun': 'NOT_RUN'}), 'fixture_receipt')
        self.put('normalization', 'normalization.json', dump(dict(lengthUnit='m', forceUnit='N', momentUnit='N*m',
            solverVersion='OpenCFD-v2606', wallShearStressConvention='OpenCFD-v2606')), 'source_normalization')
        self.write_settings()
        self.write_fields()
        self.write_loads()
        self.freeze()
        (root / 'analytic-oracle.json').write_bytes(dump({'method': 'divergence theorem + single-face uniform traction',
            'boxDimensions_m': [2, 3, 4], 'bodyCentre_m': BODY_CENTRE, 'pressureGradient_Pa_m': GRADIENT,
            'Q_m': Q, 'traction_Pa': TRACTION, 'shearFaceCentre_m': SHEAR_CENTRE, 'expected': self.analytic,
            'nativeVersionRun': 'NOT_RUN', 'scientificState': 'unvalidated'}))

    def put(self, name: str, path: str, raw: bytes, role: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        self.files[name] = (path, role)

    def write_mesh(self) -> None:
        axes = ([0., 1., 3., 4.], [0., 2., 5., 7.], [0., 3., 7., 10.])
        coordinates = list(itertools.product(range(4), repeat=3))
        self.points = [tuple(axes[d][i[d]] for d in range(3)) for i in coordinates]
        point_ids = {p: i for i, p in enumerate(coordinates)}
        faces: dict[tuple, dict] = {}
        self.cell_centres = []
        for cell in itertools.product(range(3), repeat=3):
            if cell == (1, 1, 1):
                continue
            self.cell_centres.append(tuple((axes[d][cell[d]]+axes[d][cell[d]+1])/2 for d in range(3)))
            v = [point_ids[tuple(cell[d]+offset[d] for d in range(3))]
                 for offset in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                                (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))]
            for indices in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
                            (3, 7, 6, 2), (0, 4, 7, 3), (1, 2, 6, 5)):
                face = tuple(v[i] for i in indices)
                key = tuple(sorted(face))
                if key in faces:
                    faces[key]['neighbour'] = len(self.cell_centres)-1
                else:
                    faces[key] = dict(vertices=face, owner=len(self.cell_centres)-1, neighbour=None)
        internal = [f for f in faces.values() if f['neighbour'] is not None]
        self.patch_faces: dict[str, list[dict]] = {'farfield': []}
        for f in faces.values():
            if f['neighbour'] is not None:
                continue
            pts = [self.points[i] for i in f['vertices']]
            centre = tuple(sum(p[d] for p in pts)/4 for d in range(3))
            f['centre'] = centre
            patch = 'farfield'
            for d, axis in enumerate(axes):
                if all(axes[k][1] <= centre[k] <= axes[k][2] for k in range(3)):
                    if centre[d] in (axis[1], axis[2]):
                        patch = f'body_{"xyz"[d]}{int(centre[d] == axis[2])}'
            self.patch_faces.setdefault(patch, []).append(f)
        self.ordered_faces = internal + [f for p in sorted(self.patch_faces) for f in self.patch_faces[p]]
        for name, values, kind in (
            ('points', [xyz(p) for p in self.points], 'vectorField'),
            ('faces', [str(len(f['vertices']))+xyz(f['vertices']) for f in self.ordered_faces], 'faceList'),
            ('owner', [str(f['owner']) for f in self.ordered_faces], 'labelList'),
            ('neighbour', [str(f['neighbour']) for f in internal], 'labelList')):
            raw = foam_header(kind, name) + str(len(values)) + '\n(\n' + '\n'.join(values) + '\n)\n'
            self.put(name, 'constant/polyMesh/' + name, raw.encode('ascii'), 'openfoam.' + name)
        start = len(internal)
        values = []
        for patch in sorted(self.patch_faces):
            count = len(self.patch_faces[patch])
            values.append(f'{patch} {{ type {"patch" if patch == "farfield" else "wall"}; nFaces {count}; startFace {start}; }}')
            start += count
        raw = foam_header('polyBoundaryMesh', 'boundary') + str(len(values)) + '\n(\n' + '\n'.join(values) + '\n)\n'
        self.put('boundary', 'constant/polyMesh/boundary', raw.encode('ascii'), 'openfoam.boundary')

    def write_settings(self, *, coefficients: bool = False, porous: bool = False, precision: int = 17) -> None:
        p_ref = 50 / (RHO if self.pressure_kind == 'kinematic' else 1)
        common = (f'p p; U U; rho rhoInf; rhoInf {RHO}; pRef {p_ref:g}; writePrecision {precision}; CofR {xyz(Q)}; '
                  f'patches ({" ".join(self.record["boundary"]["surfaceSet"])}); porosity {str(porous).lower()};')
        funcs = 'f { type forces; libs ("libforces.so"); ' + common + ' }'
        if coefficients:
            funcs += (' c { type forceCoeffs; libs ("libforces.so"); ' + common +
                      ' dragDir (1 0 0); liftDir (0 0 1); Aref 12; lRef 2; magUInf 10; }')
        raw = foam_header('dictionary', 'controlDict', 'system') + 'application simpleFoam; functions { ' + funcs + ' }\n'
        self.put('settings', 'system/controlDict', raw.encode('ascii'), 'case_settings')

    def write_fields(self) -> None:
        def pressure(centre):
            pa = 100 + sum(g*x for g, x in zip(GRADIENT, centre))
            return pa / (RHO if self.pressure_kind == 'kinematic' else 1)

        for name in ('p', 'U', 'wallShearStress', 'k', 'omega'):
            vector_field = name in ('U', 'wallShearStress')
            dimensions = {'p': self.record['pressure']['dimensions'], 'U': '[0 1 -1 0 0 0 0]',
                'wallShearStress': '[0 2 -2 0 0 0 0]' if self.shear_kind == 'kinematic' else '[1 -1 -2 0 0 0 0]',
                'k': '[0 2 -2 0 0 0 0]', 'omega': '[0 0 -1 0 0 0 0]'}[name]
            internal = {'p': [pressure(p) for p in self.cell_centres], 'U': [(-10., .1, .2)]*26,
                        'wallShearStress': [(0., 0., 0.)]*26, 'k': [.4]*26, 'omega': [3.]*26}[name]
            fmt = xyz if vector_field else lambda v: format(v, '.17g')
            kind = 'vector' if vector_field else 'scalar'
            raw = foam_header('volVectorField' if vector_field else 'volScalarField', name, '100')
            raw += f'dimensions {dimensions};\ninternalField nonuniform List<{kind}> 26 (\n'
            raw += '\n'.join(fmt(v) for v in internal) + '\n);\nboundaryField {\n'
            for patch, faces in sorted(self.patch_faces.items()):
                if name == 'U' and patch == 'farfield':
                    raw += patch + ' { type zeroGradient; }\n'
                    continue
                vals = []
                for f in faces:
                    target = TRACTION if patch == 'body_x1' else (0., 0., 0.)
                    # Official v2606 output has the opposite sign to force on body.
                    shear = tuple(-v/(RHO if self.shear_kind == 'kinematic' else 1) for v in target)
                    vals.append({'p': pressure(f['centre']), 'U': (0., 0., 0.),
                                 'wallShearStress': shear, 'k': .4, 'omega': 3.}[name])
                raw += f'{patch} {{ type calculated; value nonuniform List<{kind}> {len(vals)} ( '
                raw += ' '.join(fmt(v) for v in vals) + ' ); }\n'
            raw += '}\n'
            ref = 'shear' if name == 'wallShearStress' else name
            self.put(ref, '100/' + name, raw.encode('ascii'), 'openfoam.' + name)

    def write_loads(self, *, porous: bool = False, coefficients: bool = False, coefficient_bias: float = 0.,
                    precision: int = 17) -> None:
        loads = copy.deepcopy(self.analytic)
        if porous:
            loads['porous'] = {'force': [1., -2., 3.], 'moment': [.5, .75, -1.]}
            for kind in ('force', 'moment'):
                loads['total'][kind] = [a+b for a, b in zip(loads['total'][kind], loads['porous'][kind])]
        for kind in ('force', 'moment'):
            names = ('total', 'pressure', 'viscous', 'porous') if porous else ('total', 'pressure', 'viscous')
            columns = ['Time', *(n+'_'+a for n in names for a in 'xyz')]
            raw = f'# {kind.title()}\n# CofR : {xyz(Q)}\n# ' + ' '.join(columns) + '\n'
            for index, factor in ((99, .9), (100, 1.)):
                raw += str(index) + ' ' + ' '.join(format(v*factor, f'.{precision}g') for n in names for v in loads[n][kind]) + '\n'
            self.put(kind, 'postProcessing/forces/0/' + kind + '.dat', raw.encode('ascii'), 'openfoam.' + kind)
        if coefficients:
            columns = ('Cd', 'Cl', 'CmPitch', 'CmRoll', 'CmYaw', 'Cs')
            expected = dict(zip(('Cd', 'Cs', 'Cl', 'CmRoll', 'CmPitch', 'CmYaw'),
                [v/1200 for v in loads['total']['force']] + [v/2400 for v in loads['total']['moment']]))
            raw = '# Force and moment coefficients\n'
            for key, value in (('dragDir', (1, 0, 0)), ('sideDir', (0, 1, 0)), ('liftDir', (0, 0, 1)),
                               ('rollAxis', (1, 0, 0)), ('pitchAxis', (0, 1, 0)), ('yawAxis', (0, 0, 1)), ('CofR', Q)):
                raw += f'# {key} : {xyz(value)}\n'
            raw += '# magUInf : 10\n# lRef : 2\n# Aref : 12\n# Time ' + ' '.join(columns) + '\n'
            raw += '100 ' + ' '.join(format(expected[n]+coefficient_bias, '.17g') for n in columns) + '\n'
            self.put('coefficient', 'postProcessing/coefficients/0/coefficient.dat', raw.encode('ascii'), 'openfoam.coefficient')

    def artifact(self, name: str) -> dict:
        path, role = self.files[name]
        raw = (self.root / path).read_bytes()
        return dict(id=name, path=path, inlineUtf8=None, bytes=len(raw), sha256=sha(raw), role=role)

    def freeze(self) -> None:
        self.record['geometryId'] = self.artifact('geometry')['sha256']
        self.record['configId'] = self.artifact('settings')['sha256']
        association = dict(runId=self.run_id, caseId='box-format-case', gridId='structured-shell',
            geometryId=self.record['geometryId'], configId=self.record['configId'], interval=[100, 100], nature='volume_fields',
            units={'p': 'Pa' if self.pressure_kind == 'Pa' else 'm2/s2', 'U': 'm/s',
                   'wallShear': 'Pa' if self.shear_kind == 'Pa' else 'm2/s2', 'volume': 'm3'})
        self.put('association', 'association.json', dump(association), 'field_association')
        self.record['artifacts'] = [self.artifact(name) for name in self.files if name != 'declaration']
        self.put('declaration', 'declaration.json', dump(self.record), 'result_import_declaration')
        self.job = dict(schema='cfd-job-2', jobId=self.job_id, runId=self.run_id, parentRunId=None, generation=0,
            studyId='task14-software-format-fixture', inputArtifacts=[self.artifact(name) for name in self.files],
            outputArtifacts=[], budget=dict(policyId='cfd-offline-budget-1', wall_s=60, solverWall_s=0, solverCalls=0,
                modelCalls=0, cpuWorkers=1, memory_bytes=1073741824, output_bytes=2097152, log_bytes=67108864,
                cancelGrace_s=1, cumulativeWall_s=0, cumulativeSolverCalls=0),
            stages=[dict(name='preflight', state='not_run', argv=['NOT_RUN-software-format-fixture'], cwd='case',
                exitCode=None, stdoutRef=None, stderrRef=None, inputRefs=['settings'], outputRefs=[])],
            execution='partial', recording='unsealed', qualityRef=None)
        (self.root / 'job.json').write_bytes(dump(self.job))
        (self.root / 'frozen-input-hashes.json').write_bytes(dump({
            self.files[name][0]: self.artifact(name)['sha256'] for name in self.files}))

    def replace(self, name: str, old: str, new: str) -> None:
        path = self.root / self.files[name][0]
        raw = path.read_text('ascii')
        if old not in raw:
            raise AssertionError('Fixture mutation failed: ' + old)
        path.write_text(raw.replace(old, new, 1), encoding='ascii')


class ResultImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(os.environ['CFD_TEST_EVIDENCE']) / (self._testMethodName + '-' + uuid.uuid4().hex)
        self.root.mkdir(parents=True)
        self.calls = []

    def tearDown(self) -> None:
        (self.root / 'cli-receipts.json').write_bytes(dump(self.calls))
        (self.root / 'cleanup-receipt.json').write_bytes(dump(dict(childProcesses='all synchronous and exited',
            deleted=[], preserved='all originals, diagnostics and outputs; no solver or temporary OS resources created')))

    def make(self, **kwargs) -> Fixture:
        return Fixture(self.root / 'input', **kwargs)

    def cli(self, fixture: Fixture, output: Path | None = None) -> subprocess.CompletedProcess:
        output = output or self.root / ('result-' + uuid.uuid4().hex + '.json')
        argv = [sys.executable, '-B', '-m', 'tools.cfd.result_import', '--job', str(fixture.root / 'job.json'), '--output', str(output)]
        start = datetime.now(timezone.utc).isoformat()
        result = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=30, env=os.environ.copy())
        name = 'cli-' + str(len(self.calls))
        (self.root / (name+'.stdout')).write_bytes(result.stdout)
        (self.root / (name+'.stderr')).write_bytes(result.stderr)
        self.calls.append(dict(argv=argv, cwd=str(ROOT), startUtc=start, endUtc=datetime.now(timezone.utc).isoformat(),
            exitCode=result.returncode, stdout=name+'.stdout', stderr=name+'.stderr',
            stdoutSha256=sha(result.stdout), stderrSha256=sha(result.stderr),
            jobSha256=sha((fixture.root/'job.json').read_bytes()), outputSha256=sha(output.read_bytes()) if output.exists() else None,
            sourceSha256=sha((ROOT/'tools/cfd/result_import.py').read_bytes()),
            testSha256=sha(Path(__file__).read_bytes())))
        return result

    def assert_vec(self, actual, expected) -> None:
        self.assertEqual(len(actual), len(expected))
        for a, b in zip(actual, expected):
            self.assertLessEqual(abs(a-b)/max(1, abs(b)), 1e-10)

    def assert_rejected(self, fixture: Fixture, code: str) -> None:
        output = self.root / 'rejected.json'
        response = self.cli(fixture, output)
        self.assertNotEqual(response.returncode, 0)
        diagnostic = json.loads(response.stderr)
        self.assertEqual(set(diagnostic), {'code', 'pointer', 'recordId', 'reason', 'requiredEvidence'})
        self.assertEqual(diagnostic['code'], code, diagnostic)
        self.assertTrue(diagnostic['reason'])
        self.assertFalse(output.exists())

    def test_closed_box_independent_force_moment_oracle_and_actual_cli(self) -> None:
        fixture = self.make()
        parsed_job = c.parse_document((fixture.root/'job.json').read_bytes(), fixture.root)
        self.assertEqual(parsed_job['budget']['cumulativeSolverCalls'], 0)
        result = importer.import_job(fixture.root/'job.json')
        self.assertEqual(len(result.volume['points']), 64)
        self.assertEqual(len(result.volume['owner']), 108)
        self.assertEqual(len(result.volume['neighbour']), 48)
        self.assertEqual(len(result.volume['cellVolumes_m3']), 26)
        self.assertAlmostEqual(math.fsum(result.volume['cellVolumes_m3']), 4*7*10-2*3*4)
        self.assertAlmostEqual(result.integration['bodyVolume_m3'], 2*3*4)
        self.assertTrue(result.integration['closed'])
        for name in ('pressure', 'viscous'):
            for kind in ('force', 'moment'):
                self.assert_vec(result.integration[name][kind], fixture.analytic[name][kind])
                self.assert_vec(result.record['loads'][name][kind], fixture.analytic[name][kind])
        self.assert_vec(result.record['canonical']['forceBody_N'], fixture.analytic['total']['force'])
        self.assert_vec(result.record['canonical']['momentAtQBody_Nm'], fixture.analytic['total']['moment'])
        self.assertEqual(result.record['run']['statistics']['count'], 1)
        self.assertEqual(result.record['run']['statistics']['first'], 100)
        self.assertTrue(all(v is None for v in result.volume['fields']['U']['boundary']['farfield']))
        self.assertTrue(all(v is False for v in result.volume['fields']['U']['boundaryValid']['farfield']))
        self.assertGreater(sum(result.volume['fields']['k']['internal']), 0)
        output = self.root/'actual-cli-result.json'
        response = self.cli(fixture, output)
        self.assertEqual(response.returncode, 0, response.stderr)
        status = json.loads(response.stdout)
        self.assertFalse(status['wholeVehicleEligible'])
        self.assertEqual(status['nativeVersionRun'], 'NOT_RUN')
        self.assertEqual(status['scientificState'], 'unvalidated')
        document = c.parse_document(output.read_bytes(), output.parent)
        self.assertEqual(document['schema'], 'cfd-sixwrench-evidence-1')
        self.assertEqual(document['sourceType'], 'synthetic_fixture')
        self.assertEqual(document['run']['execution'], 'partial')
        self.assertEqual(document['quality']['grid_qualified']['state'], 'unknown')
        for art in document['artifacts']:
            raw = (output.parent/art['path']).read_bytes()
            self.assertEqual(sha(raw), art['sha256'])
        for art in fixture.record['artifacts']:
            published = next(a for a in document['artifacts'] if a['id'] == art['id'])
            self.assertEqual(published['sha256'], art['sha256'])

    def test_kinematic_pressure_and_shear_each_convert_once(self) -> None:
        fixture = self.make(pressure='kinematic')
        imported = importer.import_job(fixture.root/'job.json')
        for name in ('pressure', 'viscous'):
            for kind in ('force', 'moment'):
                self.assert_vec(imported.integration[name][kind], fixture.analytic[name][kind])
        self.assert_vec(imported.record['loads']['total']['force'], fixture.analytic['total']['force'])

    def test_kinematic_reference_pressure_on_one_face_converts_to_pa(self) -> None:
        # Given: rho=2, source pRef=25 m2/s2, physical reference=50 Pa.
        fixture = self.make(pressure='kinematic')
        fixture.record['boundary']['surfaceSet'] = ['body_x1']
        fixture.write_settings()
        fixture.freeze()
        # When: integrate an open face, where reference pressure cannot cancel.
        result = importer.import_job(fixture.root/'job.json')
        # Then: p=141.5 Pa at x=3, area vector=(-12,0,0), Q=(.25,-.5,1.25).
        self.assertFalse(result.integration['closed'])
        self.assert_vec(result.integration['pressure']['force'], [-1098., 0., 0.])
        self.assert_vec(result.integration['pressure']['moment'], [0., -4117.5, 4392.])
        response = self.cli(fixture)
        self.assertEqual(response.returncode, 0, response.stderr)

    def test_kinematic_reference_pressure_wrong_source_units_rejected(self) -> None:
        fixture = self.make(pressure='kinematic')
        fixture.replace('settings', 'pRef 25;', 'pRef 50;')
        fixture.freeze()
        self.assert_rejected(fixture, 'MissingWrenchMetadata')

    def test_six_digit_load_writer_rejected_before_frozen_identity(self) -> None:
        # Given: independently rounded components whose sum differs by 1e-5.
        fixture = self.make()
        fixture.analytic['pressure']['force'][0] = 1.234567891234567
        fixture.analytic['viscous']['force'][0] = 2.345678912345678
        fixture.analytic['total']['force'][0] = 3.580246803580245
        fixture.write_settings(precision=6)
        fixture.write_loads(precision=6)
        fixture.freeze()
        # When/Then: identify the inadequate source precision, not a physics failure.
        self.assert_rejected(fixture, 'InsufficientSourcePrecision')
        diagnostic = json.loads((self.root/'cli-0.stderr').read_bytes())
        self.assertIn('6', diagnostic['reason'])
        self.assertIn('17', diagnostic['reason'])

    def test_seventeen_digit_load_writer_preserves_frozen_identity(self) -> None:
        fixture = self.make()
        fixture.analytic['pressure']['force'][0] = 1.234567891234567
        fixture.analytic['viscous']['force'][0] = 2.345678912345678
        fixture.analytic['total']['force'][0] = 3.580246803580245
        fixture.write_loads()
        fixture.freeze()
        result = importer.import_job(fixture.root/'job.json')
        self.assert_vec(result.record['loads']['total']['force'], fixture.analytic['total']['force'])

    def test_load_writer_missing_precision_rejected(self) -> None:
        fixture = self.make()
        fixture.replace('settings', 'writePrecision 17;', '')
        fixture.freeze()
        self.assert_rejected(fixture, 'InsufficientSourcePrecision')

    def test_sae_rotation_origin_and_q_are_applied_once(self) -> None:
        fixture = self.make()
        fixture.record['source'].update(frame='SAE_X_FORWARD_Y_RIGHT_Z_DOWN',
            rotationBodyFromSource=[[1, 0, 0], [0, -1, 0], [0, 0, -1]], originOffsetBody_m=[7, 8, 9])
        fixture.record['reference']['referencePointBodyFromO_m'] = [7+Q[0], 8-Q[1], 9-Q[2]]
        fixture.freeze()
        imported = importer.import_job(fixture.root/'job.json')
        for kind, field in (('force', 'forceBody_N'), ('moment', 'momentAtQBody_Nm')):
            x, y, z = fixture.analytic['total'][kind]
            self.assert_vec(imported.record['canonical'][field], [x, -y, -z])
        # No shift to O/CG: the expected moment is already about transformed Q.
        self.assert_vec(imported.integration['pressure']['moment'], fixture.analytic['pressure']['moment'])

    def test_porous_raw_authority_is_preserved_separately(self) -> None:
        fixture = self.make()
        fixture.write_settings(porous=True)
        fixture.write_loads(porous=True)
        fixture.freeze()
        imported = importer.import_job(fixture.root/'job.json')
        self.assertEqual(imported.record['loads']['porous']['force'], [1, -2, 3])
        self.assert_vec(imported.record['loads']['total']['force'],
                        [a+b for a, b in zip(fixture.analytic['total']['force'], [1, -2, 3])])
        self.assertIsNone(imported.integration['porous'])
        self.assert_vec(imported.integration['pressure']['force'], fixture.analytic['pressure']['force'])

    def test_coefficients_are_diagnostic_and_never_overwrite_raw_forces(self) -> None:
        fixture = self.make()
        fixture.write_settings(coefficients=True)
        fixture.write_loads(coefficients=True, coefficient_bias=.02)
        fixture.freeze()
        imported = importer.import_job(fixture.root/'job.json')
        self.assert_vec(imported.conversion['forceCoeffs']['difference'], [.02]*6)
        self.assert_vec(imported.record['canonical']['forceBody_N'], fixture.analytic['total']['force'])
        self.assertEqual(imported.record['loads']['forceCoeffsRef'], 'coefficient')

    def test_changed_aref_rejects_coefficient_comparison(self) -> None:
        fixture = self.make()
        fixture.write_settings(coefficients=True)
        fixture.write_loads(coefficients=True)
        fixture.replace('coefficient', '# Aref : 12', '# Aref : 13')
        fixture.freeze()
        self.assert_rejected(fixture, 'MissingWrenchMetadata')

    def test_wrong_density_q_or_axis_in_coefficient_settings_rejected(self) -> None:
        for old, new in (('rhoInf 2.0', 'rhoInf 3.0'), ('CofR (0.25 -0.5 1.25)', 'CofR (0 0 0)'),
                         ('dragDir (1 0 0)', 'dragDir (-1 0 0)')):
            with self.subTest(new=new):
                fixture = Fixture(self.root/uuid.uuid4().hex)
                fixture.write_settings(coefficients=True)
                fixture.write_loads(coefficients=True)
                # Modify only the second function's duplicated reference, where applicable.
                path = fixture.root/fixture.files['settings'][0]
                raw = path.read_text('ascii')
                pos = raw.rfind(old)
                self.assertGreaterEqual(pos, 0)
                path.write_text(raw[:pos]+raw[pos:].replace(old, new, 1), encoding='ascii')
                fixture.freeze()
                self.assert_rejected(fixture, 'UnknownFrame' if old.startswith('dragDir') else 'MissingWrenchMetadata')

    def test_partial_surface_is_explicit_display_only(self) -> None:
        fixture = self.make()
        fixture.record['boundary']['surfaceSet'] = ['body_x1']
        fixture.write_settings()
        fixture.freeze()
        output = self.root/'partial.json'
        response = self.cli(fixture, output)
        self.assertEqual(response.returncode, 0, response.stderr)
        result = c.parse_document(output.read_bytes(), output.parent)
        self.assertEqual(result['boundary']['coverage'], 'partial')
        self.assertEqual(result['quality']['consumer_compatible']['state'], 'fail')
        self.assertIn('whole_vehicle rejected', result['quality']['consumer_compatible']['reason'])
        self.assertFalse(json.loads(response.stdout)['wholeVehicleEligible'])

    def test_missing_shear_value_is_incomplete_and_no_valid_node(self) -> None:
        fixture = self.make()
        fixture.replace('shear', 'body_x1 { type calculated; value nonuniform List<vector> 1 ( (-0 -2 3) ); }',
                        'body_x1 { type calculated; }')
        fixture.freeze()
        self.assert_rejected(fixture, 'MissingField')

    def test_kinematic_pressure_missing_density_is_not_defaulted(self) -> None:
        fixture = self.make(pressure='kinematic')
        del fixture.record['pressure']['density_kg_m3']
        fixture.freeze()
        self.assert_rejected(fixture, 'MissingField')

    def test_bad_face_index_rejected(self) -> None:
        fixture = self.make()
        face = fixture.ordered_faces[0]['vertices']
        fixture.replace('faces', '4'+xyz(face), '4'+xyz((199999, *face[1:])))
        fixture.freeze()
        self.assert_rejected(fixture, 'BadTopology')

    def test_reversed_face_and_owner_neighbour_rejected(self) -> None:
        for name in ('faces', 'neighbour'):
            with self.subTest(name=name):
                fixture = Fixture(self.root/uuid.uuid4().hex)
                path = fixture.root/fixture.files[name][0]
                raw = path.read_text('ascii')
                if name == 'faces':
                    face = fixture.ordered_faces[0]['vertices']
                    raw = raw.replace('4'+xyz(face), '4'+xyz(face[::-1]), 1)
                else:
                    first = str(fixture.ordered_faces[0]['neighbour'])
                    raw = raw.replace('\n48\n(\n'+first+'\n', '\n48\n(\n0\n', 1)
                path.write_text(raw, encoding='ascii')
                fixture.freeze()
                self.assert_rejected(fixture, 'BadTopology')

    def test_patch_hole_and_duplicate_identity_rejected(self) -> None:
        fixture = self.make()
        fixture.replace('boundary', 'startFace 48', 'startFace 49')
        fixture.freeze()
        self.assert_rejected(fixture, 'BadTopology')

    def test_pressure_dimensions_and_nonfinite_values_rejected(self) -> None:
        for old, new, code in (('dimensions [1 -1 -2 0 0 0 0]', 'dimensions [0 1 -1 0 0 0 0]', 'BadUnit'),
                               ('\n111.5\n', '\nNaN\n', 'NonFinite')):
            with self.subTest(new=new):
                fixture = Fixture(self.root/uuid.uuid4().hex)
                if code == 'NonFinite':
                    path = fixture.root/fixture.files['p'][0]
                    raw = path.read_text('ascii')
                    raw = raw.replace('List<scalar> 26 (\n', 'List<scalar> 26 (\nNaN\n', 1)
                    # Keep the count correct while replacing the first value.
                    lines = raw.splitlines()
                    index = lines.index('NaN')
                    del lines[index+1]
                    path.write_text('\n'.join(lines)+'\n', encoding='ascii')
                else:
                    fixture.replace('p', old, new)
                fixture.freeze()
                self.assert_rejected(fixture, code)

    def test_wrong_run_or_2d_association_cannot_manufacture_volume(self) -> None:
        for key, value in (('runId', 'some-other-run'), ('nature', '2D_point_Cp')):
            with self.subTest(key=key):
                fixture = Fixture(self.root/uuid.uuid4().hex)
                fixture.freeze()
                path = fixture.root/'association.json'
                note = json.loads(path.read_bytes())
                note[key] = value
                path.write_bytes(dump(note))
                # Refresh only frozen byte declarations, preserving the bad association.
                fixture.record['artifacts'] = [fixture.artifact(n) for n in fixture.files if n != 'declaration']
                (fixture.root/'declaration.json').write_bytes(dump(fixture.record))
                fixture.job['inputArtifacts'] = [fixture.artifact(n) for n in fixture.files]
                (fixture.root/'job.json').write_bytes(dump(fixture.job))
                self.assert_rejected(fixture, 'IdentityMismatch')

    def test_measurement_source_and_empty_2d_mesh_rejected(self) -> None:
        fixture = self.make()
        fixture.replace('boundary', 'type patch;', 'type empty;')
        fixture.freeze()
        self.assert_rejected(fixture, 'UnsupportedFormat')
        fixture = Fixture(self.root/'measurement')
        fixture.record.update(sourceType='measurement', synthetic=False, provenance='measured')
        fixture.record['source']['provenance'] = 'measured'
        fixture.freeze()
        self.assert_rejected(fixture, 'UnsupportedFormat')

    def test_binary_compressed_stream_and_release_versions_rejected(self) -> None:
        for mode in ('binary', 'compressed-bytes', 'compressed-name', 'stream-version', 'release'):
            with self.subTest(mode=mode):
                fixture = Fixture(self.root/mode)
                if mode == 'compressed-bytes':
                    (fixture.root/fixture.files['points'][0]).write_bytes(b'\x1f\x8bcompressed')
                elif mode == 'compressed-name':
                    path, role = fixture.files['points']
                    fixture.put('points', path+'.gz', (fixture.root/path).read_bytes(), role)
                else:
                    old, new = {'binary': ('format ascii;', 'format binary;'),
                        'stream-version': ('version 2.0;', 'version 9.0;'),
                        'release': ('Version:  2606', 'Version:  v1912')}[mode]
                    fixture.replace('points', old, new)
                fixture.freeze()
                self.assert_rejected(fixture, 'UnsupportedFormat')

    def test_source_bytes_changed_after_freeze_rejected_and_original_preserved(self) -> None:
        fixture = self.make()
        original = (fixture.root/'100/p').read_bytes()
        (fixture.root/'100/p').write_bytes(original+b'\n// modified after freeze\n')
        self.assert_rejected(fixture, 'HashMismatch')
        self.assertEqual((fixture.root/'100/p').read_bytes(), original+b'\n// modified after freeze\n')

    def test_fresh_output_refuses_existing_result_and_artifact_directory(self) -> None:
        fixture = self.make()
        output = self.root/'existing.json'
        output.write_bytes(b'original user data\n')
        response = self.cli(fixture, output)
        self.assertNotEqual(response.returncode, 0)
        self.assertEqual(json.loads(response.stderr)['code'], 'OutputExists')
        self.assertEqual(output.read_bytes(), b'original user data\n')
        fresh = self.root/'reserved.json'
        child = self.root/'reserved.json.artifacts'
        child.mkdir()
        (child/'original.txt').write_bytes(b'preserve\n')
        response = self.cli(fixture, fresh)
        self.assertNotEqual(response.returncode, 0)
        self.assertFalse(fresh.exists())
        self.assertEqual((child/'original.txt').read_bytes(), b'preserve\n')

    def test_reference_point_mismatch_and_reflection_rejected(self) -> None:
        for mode in ('Q', 'reflection'):
            with self.subTest(mode=mode):
                fixture = Fixture(self.root/mode)
                if mode == 'Q':
                    fixture.record['reference']['referencePointBodyFromO_m'] = [0, 0, 0]
                else:
                    fixture.record['source']['rotationBodyFromSource'] = [[1, 0, 0], [0, 1, 0], [0, 0, -1]]
                fixture.freeze()
                self.assert_rejected(fixture, 'MissingWrenchMetadata' if mode == 'Q' else 'IdentityMismatch')

    def test_truncated_field_count_and_duplicate_dictionary_rejected(self) -> None:
        for old, new, code in (('List<vector> 26', 'List<vector> 25', 'InvalidType'),
                               ('format ascii;', 'format ascii; format ascii;', 'DuplicateKey')):
            with self.subTest(code=code):
                fixture = Fixture(self.root/uuid.uuid4().hex)
                fixture.replace('U', old, new)
                fixture.freeze()
                self.assert_rejected(fixture, code)

    def test_wrong_time_and_raw_total_are_not_repaired(self) -> None:
        for mode in ('time', 'total'):
            with self.subTest(mode=mode):
                fixture = Fixture(self.root/mode)
                if mode == 'time':
                    fixture.replace('U', 'location "100"', 'location "99"')
                else:
                    fixture.replace('force', '100 -48 -48 -156', '100 -47 -48 -156')
                fixture.freeze()
                self.assert_rejected(fixture, 'IdentityMismatch')

    def test_uniform_scalar_and_vector_values_preserve_association(self) -> None:
        fixture = self.make()
        for name, literal in (('p', '123'), ('U', '(-10 0.1 0.2)'), ('k', '0.4'), ('omega', '3')):
            path = fixture.root/fixture.files[name][0]
            raw = path.read_text('ascii')
            first = raw.index('internalField ')
            last = raw.index(';', first)
            path.write_text(raw[:first]+'internalField uniform '+literal+raw[last:], encoding='ascii')
        fixture.freeze()
        result = importer.import_job(fixture.root/'job.json')
        self.assertEqual(result.volume['fields']['p']['internal'], [123.]*26)
        self.assertEqual(result.volume['fields']['U']['internal'], [[-10., .1, .2]]*26)
        self.assert_vec(result.integration['pressure']['force'], fixture.analytic['pressure']['force'])

    def test_missing_required_omega_rejected(self) -> None:
        fixture = self.make()
        path, _ = fixture.files['omega']
        fixture.files['omega'] = path, 'unassociated_field'
        fixture.freeze()
        self.assert_rejected(fixture, 'MissingField')

    def test_macros_and_finite_coordinate_overflow_rejected(self) -> None:
        for name, old, new, code in (('U', 'internalField nonuniform', 'internalField $other nonuniform', 'UnsupportedFormat'),
                                     ('points', '(0 0 0)', '(1e308 1e308 1e308)', 'NonFinite')):
            with self.subTest(code=code):
                fixture = Fixture(self.root/uuid.uuid4().hex)
                fixture.replace(name, old, new)
                fixture.freeze()
                self.assert_rejected(fixture, code)

    def test_fixture_receipt_cannot_be_promoted_to_native_cfd(self) -> None:
        fixture = self.make()
        fixture.record.update(sourceType='CFD', synthetic=False, provenance='estimated')
        fixture.record['source']['provenance'] = 'estimated'
        fixture.freeze()
        self.assert_rejected(fixture, 'ProvenanceMismatch')

    def test_renamed_fixture_receipt_cannot_be_promoted_to_cfd(self) -> None:
        # Given: the original receipt bytes with only the artifact role changed.
        fixture = self.make()
        path, _ = fixture.files['receipt']
        fixture.files['receipt'] = path, 'solver_log'
        fixture.record.update(sourceType='CFD', synthetic=False, provenance='estimated')
        fixture.record['source']['provenance'] = 'estimated'
        fixture.freeze()
        # When/Then: role renaming cannot create solver identity or output evidence.
        self.assert_rejected(fixture, 'ProvenanceMismatch')

    def test_mixed_pressure_shear_representation_rejected(self) -> None:
        for pressure, shear in (('kinematic', 'Pa'), ('Pa', 'kinematic')):
            with self.subTest(pressure=pressure):
                fixture = Fixture(self.root/pressure, pressure=pressure, shear=shear)
                self.assert_rejected(fixture, 'BadUnit')

    def test_missing_release_banner_rejected(self) -> None:
        fixture = self.make()
        fixture.replace('points', 'Version:  2606', '')
        fixture.freeze()
        self.assert_rejected(fixture, 'UnsupportedFormat')

    def test_v_prefixed_release_banner_accepted(self) -> None:
        # Real v2606 user dictionaries may spell the release as 'v2606'.
        fixture = self.make()
        fixture.replace('points', 'Version:  2606', 'Version:  v2606')
        fixture.freeze()
        result = importer.import_job(fixture.root/'job.json')
        self.assert_vec(result.record['loads']['total']['force'], fixture.analytic['total']['force'])

    def test_zero_face_selected_patch_cannot_manufacture_zero_integral(self) -> None:
        fixture = self.make()
        path = fixture.root/fixture.files['boundary'][0]
        raw = path.read_text('ascii').replace('\n7\n(\n', '\n8\n(\n', 1)
        end = raw.rfind(')')
        raw = raw[:end]+'empty_body { type wall; nFaces 0; startFace 108; }\n'+raw[end:]
        path.write_text(raw, encoding='ascii')
        fixture.patch_faces['empty_body'] = []
        fixture.record['boundary']['surfaceSet'] = ['empty_body']
        fixture.write_fields()
        fixture.write_settings()
        fixture.freeze()
        self.assert_rejected(fixture, 'MissingField')


if __name__ == '__main__':
    unittest.main()
