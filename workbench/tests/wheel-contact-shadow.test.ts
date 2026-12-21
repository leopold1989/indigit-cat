import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdir, writeFile} from 'node:fs/promises';
import * as THREE from 'three';
import {assembleStudio, disposeAssembly} from '../src/studio-assemble.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {applyWheelContactVisibility, createWheelContacts} from '../src/studio-view.ts';

const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

function wheel(instance: 'FL' | 'FR' | 'RL' | 'RR', role: string, part: string, rgba: readonly [number, number, number, number]): DisplayBatch {
  return {
    nativeMaterial: {assemblyRole: role, materialPart: part, materialSolid: 1, constructionInstance: '', constructionCell: ''},
    component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance, source: 'src/model_studio.cpp#wheel',
    primitive: 'triangles', glPrimitive: 4, visible: true, vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3,
    matrix: identity, rgba, specular: [0, 0, 0, 1], materialClass: 'native-fixed', shininess: 8,
    lighting: true, blend: false, lineWidth: 1, pointSize: 1,
    positions: [0, 0, 0, 0.2, 0, 0, 0, 0.2, 0], normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
  };
}

function visibleNames(contacts: readonly THREE.Mesh[]): string[] {
  return contacts.filter(mesh => mesh.visible && mesh.parent).map(mesh => mesh.name).sort();
}

test('contact shadows follow wheel instances and are not rebuilt or revived', async () => {
  const packet = {batches: [
    wheel('FL', 'wheel-tyre', 'engineering-tyre', [0.1, 0.1, 0.1, 1]), wheel('FL', 'wheel-tread', 'original-sculpted-fastback-visual-v1/tread-groove', [0.2, 0.1, 0.1, 1]),
    wheel('FR', 'wheel-tyre', 'engineering-tyre', [0.1, 0.2, 0.1, 1]), wheel('FR', 'wheel-tread', 'original-sculpted-fastback-visual-v1/tread-groove', [0.4, 0.1, 0.1, 1]), wheel('FR', 'wheel-rotor', 'original-sculpted-fastback-visual-v1/rim', [0.1, 0.1, 0.2, 1]),
    wheel('RL', 'wheel-tyre', 'engineering-tyre', [0.3, 0.1, 0.1, 1]), wheel('RR', 'wheel-tyre', 'engineering-tyre', [0.1, 0.3, 0.1, 1]),
  ]} as unknown as NativeDisplayPacket;
  const assembly = assembleStudio(packet);
  const scene = new THREE.Scene();
  scene.add(assembly.root);
  const wheels = assembly.root.getObjectByName('wheels');
  assert.ok(wheels);
  const contacts = createWheelContacts([]);
  const reused = createWheelContacts(contacts);
  assert.deepEqual(reused, contacts);
  const geometry = contacts[0]?.geometry.uuid;
  const materials = contacts.map(mesh => (mesh.material as THREE.Material).uuid);
  assert.equal(new Set(contacts.map(mesh => mesh.geometry.uuid)).size, 1);
  assert.equal(new Set(materials).size, 4);
  const hiddenOwners = new Set<string>();
  const hiddenWheels = new Set<string>();
  const sync = (enabled = true) => {
    wheels.visible = !hiddenOwners.has('wheels');
    applyWheelContactVisibility(contacts, scene, wheels, hiddenOwners, hiddenWheels, enabled);
  };
  const mounted = () => scene.children.filter(child => child.name.startsWith('contact-')).length;
  sync();
  assert.deepEqual(visibleNames(contacts), ['contact-FL', 'contact-FR', 'contact-RL', 'contact-RR']);
  assert.equal(mounted(), 4);
  hiddenWheels.add('FR');
  sync();
  assert.deepEqual(visibleNames(contacts), ['contact-FL', 'contact-RL', 'contact-RR']);
  hiddenOwners.add('wheels');
  sync();
  assert.deepEqual(visibleNames(contacts), []);
  assert.equal(mounted(), 4);
  hiddenOwners.delete('wheels');
  sync();
  assert.deepEqual(visibleNames(contacts), ['contact-FL', 'contact-RL', 'contact-RR']);
  hiddenWheels.delete('FR');
  sync();
  assert.equal(visibleNames(contacts).length, 4);
  sync(false);
  assert.equal(mounted(), 0);
  assert.deepEqual(visibleNames(contacts), []);
  hiddenWheels.add('FR');
  sync(true);
  assert.equal(mounted(), 4);
  assert.deepEqual(visibleNames(contacts), ['contact-FL', 'contact-RL', 'contact-RR']);
  const signature = contacts.map(mesh => [mesh.geometry.uuid, (mesh.material as THREE.Material).uuid, mesh.position.toArray()]);
  for (let i = 0; i < 20; i++) {
    if (i % 2) hiddenWheels.add('FL');
    else hiddenWheels.delete('FL');
    sync(false);
    sync(true);
  }
  assert.equal(mounted(), 4);
  assert.deepEqual(contacts.map(mesh => [mesh.geometry.uuid, (mesh.material as THREE.Material).uuid, mesh.position.toArray()]), signature);
  assert.equal(contacts[0]?.geometry.uuid, geometry);
  const tread = wheels.children.find(child => child.userData.instance === 'FR' && child.userData.detail === 'near');
  const rim = wheels.children.find(child => child.userData.instance === 'FR' && child.userData.assemblyRole === 'wheel-rotor');
  assert.ok(tread && rim);
  hiddenWheels.add('FR');
  hiddenWheels.delete('FL');
  sync();
  tread.visible = true;
  rim.visible = true;
  (contacts.find(mesh => mesh.name === 'contact-FR')?.material as THREE.MeshBasicMaterial).wireframe = true;
  sync();
  assert.equal(contacts.find(mesh => mesh.name === 'contact-FR')?.visible, false);
  hiddenWheels.delete('FR');
  sync();
  tread.visible = false;
  sync();
  assert.equal(contacts.find(mesh => mesh.name === 'contact-FR')?.visible, true);
  assert.equal(mounted(), 4);
  for (const child of wheels.children.filter(child => child.userData.instance === 'RR')) child.removeFromParent();
  hiddenWheels.clear();
  hiddenOwners.clear();
  sync();
  assert.equal(contacts.find(mesh => mesh.name === 'contact-RR')?.visible, false);
  assert.equal(visibleNames(contacts).includes('contact-FL'), true);
  const evidence = process.env.GT405_S01_EVIDENCE;
  if (evidence) {
    await mkdir(evidence, {recursive: true});
    await writeFile(evidence + '/wheel-contact-shadows.json', JSON.stringify({
      status: 'PASS',
      visual: 'NOT_RUN',
      visualReason: 'DISPLAY is unset and Node WebGLRenderer reports Error creating WebGL context. No screenshot was invented.',
      camera: {positionM: [3.2, -4.75, 1.95], targetM: [0, 0, 0.71], fovDeg: 28, size: [1280, 720]},
      assertions: {
        initialVisible: 4, hideFR: 3, hideWheelGroup: 0, restoreGroupKeepFR: 3, restoreAll: 4,
        independentI4: 0, returnWithFRHidden: 3, repeats: 20, mountsAfterRepeats: mounted(),
        nearOrWireframeRevivesFR: false, unmappedRR: false,
      },
    }, null, 2));
  }
  disposeAssembly(assembly);
  contacts[0]?.geometry.dispose();
  for (const mesh of contacts) (mesh.material as THREE.Material).dispose();
});
