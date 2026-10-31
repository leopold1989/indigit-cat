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
        self.assertEqual(manifest['engine720SolidCollision'],'UNKNOWN')
        self.assertEqual(manifest['hoodPowerPackaging'],'UNKNOWN')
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
        self.assertEqual(len(report['captures']),67)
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

    def test_failure_admission_missing_geometry_and_native_rpm_rejections(self) -> None:
        # Given actual assembly rejection rows and native CLI decoder failures;
        # When auditing the selected failure case; Then no fake geometry or config promotion.
        with (self.native/'failure/rejections.csv').open(encoding='utf-8',newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows),20)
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
        cases = json.loads(Path(os.environ['THREE_STUDIO_RPM']).read_bytes())
        self.assertEqual({(c['rpm'],c['field']) for c in cases},{(rpm,field) for rpm in [5,15,30] for field in ['teachingRpm','engineRPM']})
        for c in cases:
            self.assertEqual(c['exitCode'],2)
            self.assertIn('unknown field: '+c['field'],Path(c['stderr']).read_text(encoding='utf-8'))
            self.assertFalse(Path(c['output']).exists())
            self.assertEqual(c['physicalBefore'],qa.identity(self.root/'tests/data/dynamic-d1.json')['sha256'])
