"""Fresh native mechanism, Qt keyframe and physical-config boundary assertions."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run through tools/three-qa.ps1 -Task 8 with a bound context.
from __future__ import annotations
import csv
import hashlib
import json
import math
import os
import struct
from pathlib import Path
import unittest
from tools import three_qa as qa

class AssemblyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.native = Path(os.environ['THREE_STUDIO_NATIVE'])
        self.qt = Path(os.environ['THREE_STUDIO_QT'])
        self.root = Path(os.environ['THREE_STUDIO_ROOT'])

    def test_happy_full_cycle_linkage_timing_and_hood(self) -> None:
        # Given the real four-mode trajectory; When independently computing joints;
        # Then the complete 0.25-degree cycle and rigid hood domain agree.
        with (self.native/'happy/trajectory.csv').open(encoding='utf-8',newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows),46096)
        modes = {m:0 for m in range(4)}
        for row in rows:
            modes[int(row['mode'])] += 1
            i = int(row['cylinder'])-1
            degree = float(row['crankDegrees'])
            phase = math.radians((degree-[0,540,180,360][i])%720)
            y,z = .045*math.sin(phase),.45+.045*math.cos(phase)
            expected = [([1.50,1.27,1.04,.81][i]), y,z,([1.50,1.27,1.04,.81][i]),0,z+math.sqrt(.16**2-y*y)]
            actual = [float(row[k]) for k in ['crankX','crankY','crankZ','wristX','wristY','wristZ']]
            self.assertLess(max(abs(a-b) for a,b in zip(actual,expected)),1e-12)
            if degree%180 > .01:
                self.assertEqual(row['stroke'],['power','exhaust','intake','compression'][int(phase/math.pi)])
            for field,start in [('intakeLiftM',2*math.pi),('exhaustLiftM',math.pi)]:
                lift = .009*math.sin(phase-start)**2 if start<phase<start+math.pi else 0
                self.assertAlmostEqual(float(row[field]),lift,delta=1e-12)
        self.assertEqual(set(modes.values()),{11524})
        with (self.native/'happy/hood.csv').open(encoding='utf-8',newline='') as stream:
            hood = list(csv.DictReader(stream))
        self.assertEqual([float(r['hoodDegrees']) for r in hood],[i/4 for i in range(261)])
        self.assertLess(max(float(r['maxRigidErrorM']) for r in hood),1e-12)
        self.assertLess(max(float(r['hingeErrorM']) for r in hood),1e-12)
        manifest = json.loads((self.native/'happy/engineering.manifest.json').read_bytes())
        files = ['include/vehicle/studio_assembly.hpp','src/studio_assembly.cpp','include/vehicle/studio_model.hpp']
        current = hashlib.sha256(':'.join(qa.identity(self.root/f)['sha256'] for f in files).encode()).hexdigest()
        self.assertEqual(manifest['sourceInputSha256'],current)
        bounds = {b['pair']:b['lowerBoundM'] for b in manifest['diagnosticClearances']}
        for name,expected in {'piston-to-valve':.029,'piston-to-bore':.0142,'rod-to-main-journal':.05,'adjacent-piston':.1044}.items():
            self.assertAlmostEqual(bounds[name],expected,delta=1e-12)
            self.assertGreater(bounds[name],.001)
        self.assertEqual(manifest['engine720SolidCollision'],'PASS')
        self.assertEqual(manifest['hoodPowerPackaging'],'PASS')
        self.assertEqual(manifest['nominalDomain'],'DES-056-task8-nominal-3')
        self.assertTrue(manifest['engineCycleAudit']['passed'])
        self.assertTrue(manifest['hoodPackagingAudit']['passed'])
        self.assertFalse(manifest['solverReady'])
        self.assertFalse(manifest['mapEligible'])
        teaching = json.loads((self.native/'happy/teaching.manifest.json').read_bytes())
        self.assertNotEqual(manifest['assemblyHash'],teaching['assemblyHash'])
        self.assertEqual(manifest['state'],'studio-closed-hood-assembled-v1')
        self.assertEqual(teaching['state'],'display-inspection-v1')

    def test_happy_qt_keyframes_match_trajectory_and_cycle_pixels(self) -> None:
        # Given twenty real Qt phase frames; When comparing with native trajectory;
        # Then all joints/valves/strokes and 0/720 images agree in every mode.
        with (self.native/'happy/trajectory.csv').open(encoding='utf-8',newline='') as stream:
            rows = {(int(r['mode']),float(r['crankDegrees']),int(r['cylinder'])):r for r in csv.DictReader(stream)}
        report = json.loads((self.qt/'studio-qa.json').read_bytes())
        self.assertTrue(report['passed'])
        self.assertEqual(len(report['captures']),69)
        for field in ['phaseDeterministic','pauseStable','assembledRotationPixels','playPauseControls','teachingRpmControls','singleStepPauses']:
            self.assertTrue(report[field])
        teaching = json.loads((self.native/'happy/teaching.manifest.json').read_bytes())
        for mode in range(4):
            for degree in [0,180,360,540,720]:
                name = 'assembly-'+str(mode)+'-phase-'+str(degree)
                state = json.loads((self.qt/(name+'.png.json')).read_bytes())
                self.assertEqual(state['engineMode'],mode)
                self.assertEqual(state['cycleDegrees'],degree)
                self.assertFalse(state['glError'])
                self.assertEqual(len(state['mechanismJoints']),4)
                self.assertEqual(state['mechanismAssembly']['sourceInputSha256'],teaching['sourceInputSha256'])
                self.assertFalse(state['mechanismAssembly']['solverReady'])
                for i,joint in enumerate(state['mechanismJoints'],1):
                    r = rows[(mode,float(degree),i)]
                    expected = [float(r[k]) for k in ['crankX','crankY','crankZ','wristX','wristY','wristZ','intakeLiftM','exhaustLiftM']]
                    actual = joint['crankPin']+joint['wristPin']+[joint['intakeLiftM'],joint['exhaustLiftM']]
                    self.assertEqual(actual,expected)
                    self.assertEqual(joint['stroke'],r['stroke'])
                self.assertTrue(qa.png_valid((self.qt/(name+'-ui.png')).read_bytes()))
            self.assertEqual((self.qt/('assembly-'+str(mode)+'-phase-0.png')).read_bytes(),(self.qt/('assembly-'+str(mode)+'-phase-720.png')).read_bytes())
        for rpm in [5,15,30]:
            state = json.loads((self.qt/('engine-speed-'+str(rpm)+'.png.json')).read_bytes())
            self.assertEqual(state['teachingRpm'],rpm)
        missing = json.loads((self.qt/'engine-missing-geometry.png.json').read_bytes())
        self.assertFalse(missing['mechanismAssembly']['mechanismGeometryAvailable'])
        self.assertEqual(missing['mechanismJoints'],[])
        self.assertEqual(missing['nativeDisplayBatches'],0)
        self.assertEqual(missing['nativeDisplayBufferSha256'],'')
        unavailable = json.loads((self.qt/'engine-missing-geometry.png.display.unavailable.json').read_bytes())
        self.assertEqual(unavailable['status'],'unavailable')
        self.assertEqual(unavailable['placeholderEntities'],0)
        self.assertFalse((self.qt/'engine-missing-geometry.png.display.bin').exists())
        electric = json.loads((self.qt/'ev-bay.png.json').read_bytes())
        self.assertEqual(electric['engineId'],'original-electric-bay-display-v1')
        self.assertFalse(electric['mechanismAssembly']['instantiated'])
        self.assertEqual(electric['mechanismJoints'],[])
        self.assertIsNone(electric['firingOrder'])

    def test_happy_continuous_material_and_complete_hood_domains(self) -> None:
        # Given actual all-phase material and canonical hood certificates;
        # When auditing their entire preregistered domains; Then no UNKNOWN passes.
        with (self.native/'happy/material-clearances.csv').open(encoding='utf-8',newline='') as stream:
            bounds = list(csv.DictReader(stream))
        self.assertEqual(len(bounds),68)
        self.assertEqual({int(row['mode']) for row in bounds},{0,1,2,3})
        self.assertTrue(all(math.isfinite(float(row['continuousLowerBoundM'])) and float(row['continuousLowerBoundM'])>=.001 for row in bounds))
        files = ['include/vehicle/studio_display.hpp','src/studio_display.cpp','src/studio_display_export.cpp',
                 'include/vehicle/display_parts.hpp','include/vehicle/studio_model.hpp','include/vehicle/studio_geometry.hpp','src/studio_geometry.cpp',
                 'include/vehicle/studio_assembly.hpp','src/studio_assembly.cpp','include/vehicle/neutral_body.hpp',
                 'src/model_studio.cpp','src/vehicle_scene.cpp','src/model_studio.hpp','src/vehicle_scene.hpp',
                 'include/vehicle/tunnel_presentation.hpp','CMakeLists.txt']
        fingerprint = hashlib.sha256(''.join(name+':'+qa.identity(self.root/name)['sha256']+';' for name in files).encode()).hexdigest()
        mechanism_files = ['include/vehicle/studio_assembly.hpp','src/studio_assembly.cpp','include/vehicle/studio_model.hpp']
        mechanism_source = hashlib.sha256(':'.join(qa.identity(self.root/name)['sha256'] for name in mechanism_files).encode()).hexdigest()
        mechanism_bytes = (b'original-i4-vehicle-assembly-v1\0'+mechanism_source.encode()+bytes([1,0,1])
                           +struct.pack('<12d',0,0,.045,.16,.45,0,0,0,1,0,0,0))
        mechanism_hash = hashlib.sha256(mechanism_bytes).hexdigest()
        whole_hash = hashlib.sha256(b'studio-nominal-vehicle-assembly-2\0'+mechanism_hash.encode()+fingerprint.encode()+bytes([0])).hexdigest()
        manifest = json.loads((self.native/'happy/engineering.manifest.json').read_bytes())
        self.assertEqual(manifest['mechanismHash'],mechanism_hash)
        self.assertEqual(manifest['assemblyHash'],whole_hash)
        for mode in range(4):
            report = json.loads((self.native/f'happy/engine-material-mode-{mode}.json').read_bytes())
            self.assertTrue(report['passed'])
            self.assertEqual(report['status'],'PASS')
            self.assertEqual(report['phaseDomainDegrees'],[0,720])
            self.assertEqual(report['sourceInputSha256'],fingerprint)
            self.assertGreater(report['certifiedCells'],0)
            self.assertGreater(report['fixedMaterialPairs'],0)
            self.assertGreater(report['fixedTriangleTests'],0)
            self.assertGreater(report['fixedContainmentTests'],0)
        for name in ['authored-local-union', 'fixed-separated', 'single-tetra-separated']:
            report = json.loads((self.native/f'happy/{name}.json').read_bytes())
            self.assertEqual(report['status'], 'PASS')
            self.assertFalse(report['canonicalGuardUsed'])
            self.assertGreater(report['pairs'], 0)
        for variant in ['ice','ev']:
            report = json.loads((self.native/f'happy/hood-{variant}-audit.json').read_bytes())
            self.assertTrue(report['passed'])
            self.assertEqual(report['status'],'PASS')
            self.assertEqual(report['hoodDomainDegrees'],[0,65])
            self.assertEqual(report['sourceInputSha256'],fingerprint)
            self.assertGreater(report['certifiedCells'],0)
            self.assertGreater(report['subdivisions'],0)
        topology = json.loads((self.native/'happy/hood-skin-topology.json').read_bytes())
        self.assertEqual(topology['boundaryOrNonmanifoldEdges'],0)
        self.assertEqual(topology['sameDirectionEdges'],0)
        self.assertGreater(topology['signedMaterialVolumeM3'],0)

    def test_failure_admission_missing_geometry_and_native_rpm_rejections(self) -> None:
        # Given actual assembly rejection rows and native CLI decoder failures;
        # When auditing the selected failure case; Then no fake geometry or config promotion.
        with (self.native/'failure/rejections.csv').open(encoding='utf-8',newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows),22)
        self.assertTrue(all(r['result']=='rejected' and r['diagnostic'] for r in rows))
        self.assertTrue({'invalid-rod-length','non-rigid-transform','non-finite-transform','engineering-open-hood','engineering-teaching-mode','missing-engineering-geometry','long-rod-engineering-admission'} <= {r['scenario'] for r in rows})
        missing = json.loads((self.native/'failure/missing.manifest.json').read_bytes())
        self.assertFalse(missing['mechanismGeometryAvailable'])
        self.assertEqual(missing['diagnosticClearances'],[])
        self.assertFalse(missing['solverReady'])
        receipt = json.loads((self.native/'failure/receipt.json').read_bytes())
        self.assertTrue(receipt['missingGeometryNoFakeSolids'])
        longrod = json.loads((self.native/'failure/long-rod.manifest.json').read_bytes())
        self.assertLess(longrod['diagnosticClearances'][0]['lowerBoundM'],0)
        for name in ['missing-bay-audit','penetration-audit']:
            audit = json.loads((self.native/f'failure/{name}.json').read_bytes())
            self.assertFalse(audit['passed'])
            self.assertEqual(audit['status'],'FAIL')
        for name in ['fixed-through-case', 'fixed-through-fixed', 'fixed-wholly-contained',
                     'intrusion-outside-local-union']:
            audit = json.loads((self.native/f'failure/{name}.json').read_bytes())
            self.assertEqual(audit['status'], 'FAIL')
            self.assertFalse(audit['canonicalGuardUsed'])
            self.assertGreater(audit['triangleTests'], 0)
            self.assertGreater(audit['pairs'], 0)
        contained = json.loads((self.native/'failure/fixed-wholly-contained.json').read_bytes())
        self.assertGreater(contained['containmentTests'], 0)
        detached = json.loads((self.native/'failure/detached-contact-region.json').read_bytes())
        self.assertEqual(detached['status'], 'FAIL')
        self.assertFalse(detached['canonicalGuardUsed'])
        opened = json.loads((self.native/'failure/open-fixed-material.json').read_bytes())
        self.assertEqual(opened['status'], 'UNKNOWN')
        pinched = json.loads((self.native/'failure/pinched-vertex-inventory.json').read_bytes())
        self.assertFalse(pinched['topologyValid'])
        self.assertEqual(pinched['visitedPairs'], 0)
        self.assertEqual(pinched['audit']['status'], 'FAIL')
        for name in ['duplicate-same-inventory', 'duplicate-opposite-inventory']:
            duplicate = json.loads((self.native/f'failure/{name}.json').read_bytes())
            self.assertIsNotNone(duplicate['audit']['firstWitness'])
            self.assertIsNotNone(duplicate['audit']['secondWitness'])
        cases = json.loads(Path(os.environ['THREE_STUDIO_RPM']).read_bytes())
        self.assertEqual({(c['rpm'],c['field']) for c in cases},{(rpm,field) for rpm in [5,15,30] for field in ['teachingRpm','engineRPM']})
        for c in cases:
            self.assertEqual(c['exitCode'],2)
            self.assertIn('unknown field: '+c['field'],Path(c['stderr']).read_text(encoding='utf-8'))
            self.assertFalse(Path(c['output']).exists())
            self.assertEqual(c['physicalBefore'],qa.identity(self.root/'tests/data/dynamic-d1.json')['sha256'])
