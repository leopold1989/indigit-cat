"""Assertions over fresh native geometry and actual Qt submission artifacts."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run through tools/three-qa.ps1 -Task 7 with a bound context.
from __future__ import annotations
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import unittest
from tools import three_qa as qa

class GeometryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.native = Path(os.environ['THREE_STUDIO_NATIVE'])
        self.happy = self.native / 'happy'
        self.qt = Path(os.environ['THREE_STUDIO_QT'])
        self.root = Path(os.environ['THREE_STUDIO_ROOT'])

    def test_happy_deterministic_domains_and_current_source(self) -> None:
        # Given two fresh producer exports; When comparing identity domains;
        # Then actual payloads and current source bind independently.
        h = self.happy
        self.assertEqual((h/'geometry.float64.json').read_bytes(), (h/'geometry-repeat.float64.json').read_bytes())
        self.assertEqual((h/'manifest.json').read_bytes(), (h/'manifest-repeat.json').read_bytes())
        manifest = json.loads((h/'manifest.json').read_bytes())
        for domain, field in [('assembly','assemblyHash'),('scientific','scientificGeometryHash'),('appearance','appearanceHash'),('package','packageHash')]:
            expected = hashlib.sha256(('studio-'+domain+'-1').encode()+b'\0'+(h/(domain+'.canonical.json')).read_bytes()).hexdigest()
            self.assertEqual(manifest[field], expected)
        package = json.loads((h/'package.canonical.json').read_bytes())
        for item in package['files']:
            raw = (h/item['path']).read_bytes()
            self.assertEqual(len(raw), item['byteLength'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), item['sha256'])
        files = ['include/vehicle/studio_geometry.hpp','src/studio_geometry.cpp','include/vehicle/studio_model.hpp']
        expected = hashlib.sha256(':'.join(qa.identity(self.root/f)['sha256'] for f in files).encode()).hexdigest()
        self.assertEqual(manifest['source']['inputSha256'], expected)
        recolored = json.loads((h/'recolored.manifest.json').read_bytes())
        for field in ['scientificGeometryHash','assemblyHash']:
            self.assertEqual(manifest[field], recolored[field])
        for field in ['appearanceHash','packageHash']:
            self.assertNotEqual(manifest[field], recolored[field])
        self.assertFalse(manifest['solverReady'])
        self.assertFalse(manifest['mapEligible'])

    def test_happy_closed_oriented_positive_components_from_buffers(self) -> None:
        # Given actual indexed master; When reconstructing edges and volumes;
        # Then every component closes with opposite edge incidences and positive volume.
        data = json.loads((self.happy/'geometry.float64.json').read_bytes())
        vertices, faces = data['verticesFloat64'], data['indexedTriangles']
        self.assertEqual(len(vertices), 19002)
        self.assertEqual(len(faces), 38000)
        vb, ib = (self.happy/'vertices.f64le').read_bytes(), (self.happy/'triangles.u32le').read_bytes()
        self.assertEqual(struct.unpack('<Q',vb[:8])[0],len(vertices))
        self.assertEqual(struct.unpack('<Q',ib[:8])[0],len(faces))
        self.assertEqual(list(struct.iter_unpack('<ddd',vb[8:])), [tuple(p) for p in vertices])
        self.assertEqual(list(struct.iter_unpack('<IIIII',ib[8:])), [tuple(f) for f in faces])
        edges = Counter()
        directions = Counter()
        volumes = defaultdict(float)
        for a,b,c,component,patch in faces:
            for i,j in [(a,b),(b,c),(c,a)]:
                key = (component,min(i,j),max(i,j))
                edges[key] += 1
                directions[key] += 1 if i < j else -1
            p,q,r = vertices[a],vertices[b],vertices[c]
            volumes[component] += (p[0]*(q[1]*r[2]-q[2]*r[1])+p[1]*(q[2]*r[0]-q[0]*r[2])+p[2]*(q[0]*r[1]-q[1]*r[0]))/6
        self.assertTrue(edges)
        self.assertEqual(set(edges.values()),{2})
        self.assertEqual(set(directions.values()),{0})
        self.assertEqual(set(volumes),set(range(5)))
        self.assertTrue(all(v>0 for v in volumes.values()))
        audit = json.loads((self.happy/'audit.json').read_bytes())
        checks = {c['name']:c['status'] for c in audit['checks']}
        self.assertEqual({k for k,v in checks.items() if v=='PASS'}, {'finiteIndicesComponents','closedOrientedManifold','degenerateDuplicate','outwardPositiveVolume','selfAndBoundaryIntersection','wheelSweep','definedStaticClearanceContainment'})
        self.assertEqual({k for k,v in checks.items() if v=='UNKNOWN'}, {'fullSteeringSuspension','hoodPowerPackaging','engine720Cycle','scientificValidation'})
        self.assertFalse(audit['solverReady'])

    def test_happy_qt_uses_exact_master_and_complete_submitted_coordinates(self) -> None:
        # Given the current Qt process export; When reconstructing submitted triangles;
        # Then all 114000 triples match the Float64 master exactly.
        h,q = self.happy,self.qt
        self.assertEqual((q/'engineering-manifest.json').read_bytes(),(h/'manifest.json').read_bytes())
        self.assertEqual((q/'engineering-coordinates.float64.json').read_bytes(),(h/'geometry.float64.json').read_bytes())
        data = json.loads((h/'geometry.float64.json').read_bytes())
        assembly = json.loads((h/'assembly.canonical.json').read_bytes())
        expected = defaultdict(list)
        for a,b,c,component,patch in data['indexedTriangles']:
            if component not in (0,1):
                continue
            components = [assembly['components'][0]] if component==0 else assembly['components'][1:]
            for part in components:
                key = ('body-part-'+str(2 if patch==2 else 1 if patch==1 else 0)) if component==0 else part['id']
                translation = [struct.unpack('<d',bytes.fromhex(x))[0] for x in part['translationM']]
                expected[key].extend([[x+y for x,y in zip(data['verticesFloat64'][i],translation)] for i in (a,b,c)])
        submitted = json.loads((q/'qt-submitted-coordinates.float64.json').read_bytes())
        self.assertEqual(submitted,dict(expected))
        self.assertEqual(sum(map(len,submitted.values())),114000)
        report = json.loads((q/'studio-qa.json').read_bytes())
        self.assertTrue(report['passed'])
        self.assertFalse(report['scientificValidation'])
        self.assertEqual(len(report['captures']),67)
        for shot in report['captures']:
            self.assertFalse(shot['state']['glError'])
            self.assertTrue(shot['overlayTextFits'])
            for suffix in ['.png','-ui.png']:
                raw = (q/(shot['name']+suffix)).read_bytes()
                self.assertTrue(qa.png_valid(raw))
                self.assertGreater(len(raw),1000)
        progress = json.loads((q/'qa-progress.json').read_bytes())
        self.assertEqual(progress['stage'],'completed')

    def test_failure_each_native_negative_is_rejected_without_unknown_promotion(self) -> None:
        # Given actual native mutations; When reading their distinct audit witnesses;
        # Then each required predicate fails with admission closed.
        failures = {'missing-face':'closedOrientedManifold','flipped-face':'closedOrientedManifold','duplicate-reversed':'degenerateDuplicate','self-intersection':'selfAndBoundaryIntersection','wheel-sweep-witness':'wheelSweep','inward-shells':'outwardPositiveVolume','contained-tyre':'definedStaticClearanceContainment','contained-ray-edge-vertex':'definedStaticClearanceContainment'}
        for name,check in failures.items():
            audit = json.loads((self.native/'failure'/(name+'.audit.json')).read_bytes())
            statuses = {c['name']:c['status'] for c in audit['checks']}
            self.assertEqual(statuses[check],'FAIL')
            self.assertFalse(audit['solverReady'])
            if name.startswith('contained'):
                self.assertEqual(statuses['selfAndBoundaryIntersection'],'PASS')
                self.assertEqual(statuses['wheelSweep'],'PASS')
        good = json.loads((self.happy/'manifest.json').read_bytes())
        for name in failures.keys()-{'contained-ray-edge-vertex'}:
            bad = json.loads((self.native/'failure'/(name+'.manifest.json')).read_bytes())
            self.assertNotEqual(bad['scientificGeometryHash'],good['scientificGeometryHash'])
        moved = json.loads((self.native/'failure/contained-tyre.manifest.json').read_bytes())
        self.assertNotEqual(moved['assemblyHash'],good['assemblyHash'])
