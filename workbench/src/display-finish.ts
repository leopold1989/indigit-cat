import * as THREE from 'three';
import type {DisplayBatch} from './display-loader.ts';

/** Producer bytes are sRGB. Convert once into the working linear space. */
export function producerColor(r: number, g: number, b: number): THREE.Color {
  return new THREE.Color().setRGB(r, g, b, THREE.SRGBColorSpace);
}

export const STUDIO_PAINT = Object.freeze({
  metalness: 0.08,
  roughness: 0.46,
  clearcoat: 1,
  clearcoatRoughness: 0.14,
  envMapIntensity: 0.62,
});

export type FinishKind = 'paint' | 'glass' | 'rubber' | 'rim' | 'disc' | 'caliper' | 'lamp' | 'fixed';

export function finishKind(batch: DisplayBatch): FinishKind {
  const part = batch.nativeMaterial?.materialPart ?? '';
  const role = batch.nativeMaterial?.assemblyRole ?? '';
  if (batch.materialClass === 'body-paint') return 'paint';
  if (batch.component === 'glass' || part.includes('window-glass') || part.includes('/glass')) return 'glass';
  if (part.includes('lamp-lens') || part.includes('lamp-guide')) return 'lamp';
  if (role === 'wheel-tyre' || role === 'wheel-tread' || part.includes('tyre') || part.includes('tread')) return 'rubber';
  if (part.includes('brake-disc') || part.includes('rotor') || (role === 'wheel-rotor' && part.includes('brake'))) return 'disc';
  if (role === 'wheel-caliper' || part.includes('caliper')) return 'caliper';
  if (role === 'wheel-rotor' || part.includes('/rim') || part.includes('spoke') || part.includes('hub') || part.includes('bolt')) return 'rim';
  if (part.includes('lamp')) return 'lamp';
  return 'fixed';
}

function phong(batch: DisplayBatch, specular: THREE.Color, shininess: number): THREE.MeshPhongMaterial {
  const [r, g, b, a] = batch.rgba;
  if (r === undefined || g === undefined || b === undefined || a === undefined) throw new Error('显示材质不完整。');
  const transparent = batch.blend || a < 1;
  const material = new THREE.MeshPhongMaterial({
    color: producerColor(r, g, b),
    specular,
    shininess,
    opacity: a,
    transparent,
    side: THREE.DoubleSide,
    depthWrite: !transparent,
  });
  material.userData.materialClass = batch.materialClass;
  material.userData.finish = finishKind(batch);
  return material;
}

/** Native faithful path. Paint stays on the producer specular and shininess. */
export function makeFaithfulMaterial(batch: DisplayBatch): THREE.Material {
  const [r, g, b, a] = batch.rgba;
  const [sr, sg, sb] = batch.specular;
  if (r === undefined || g === undefined || b === undefined || a === undefined || sr === undefined || sg === undefined || sb === undefined)
    throw new Error('显示材质不完整。');
  const color = producerColor(r, g, b);
  const transparent = batch.blend || a < 1;
  if (batch.primitive === 'points') return new THREE.PointsMaterial({color, opacity: a, transparent, size: batch.pointSize, sizeAttenuation: false});
  if (batch.primitive === 'lines' || batch.primitive === 'line-strip') return new THREE.LineBasicMaterial({color, opacity: a, transparent, linewidth: batch.lineWidth});
  if (!batch.lighting) return new THREE.MeshBasicMaterial({color, opacity: a, transparent, side: THREE.DoubleSide, depthWrite: !transparent});
  const material = new THREE.MeshPhongMaterial({
    color, opacity: a, transparent, side: THREE.DoubleSide, depthWrite: !transparent,
    specular: producerColor(sr, sg, sb), shininess: batch.shininess,
  });
  material.userData.materialClass = batch.materialClass;
  material.userData.finish = 'faithful';
  return material;
}

/** Studio path. Only explicit body paint becomes a clearcoat finish. */
export function makeStudioMaterial(batch: DisplayBatch): THREE.Material {
  const [r, g, b, a] = batch.rgba;
  const [sr, sg, sb] = batch.specular;
  if (r === undefined || g === undefined || b === undefined || a === undefined || sr === undefined || sg === undefined || sb === undefined)
    throw new Error('显示材质不完整。');
  const transparent = batch.blend || a < 1;
  if (batch.primitive === 'points') return new THREE.PointsMaterial({color: producerColor(r, g, b), opacity: a, transparent, size: batch.pointSize, sizeAttenuation: false});
  if (batch.primitive === 'lines' || batch.primitive === 'line-strip') return new THREE.LineBasicMaterial({color: producerColor(r, g, b), opacity: a, transparent, linewidth: batch.lineWidth});
  if (!batch.lighting) return new THREE.MeshBasicMaterial({color: producerColor(r, g, b), opacity: a, transparent, side: THREE.DoubleSide, depthWrite: !transparent});
  const kind = finishKind(batch);
  if (kind === 'paint') {
    const material = new THREE.MeshPhysicalMaterial({
      color: producerColor(r, g, b), opacity: a, transparent, side: THREE.DoubleSide, depthWrite: !transparent,
      metalness: STUDIO_PAINT.metalness, roughness: STUDIO_PAINT.roughness,
      clearcoat: STUDIO_PAINT.clearcoat, clearcoatRoughness: STUDIO_PAINT.clearcoatRoughness,
      envMapIntensity: STUDIO_PAINT.envMapIntensity,
    });
    material.userData.materialClass = 'body-paint';
    material.userData.finish = 'paint';
    material.userData.reviewPaint = {
      color: material.color.getHex(), metalness: material.metalness, roughness: material.roughness,
      clearcoat: material.clearcoat, clearcoatRoughness: material.clearcoatRoughness,
      opacity: material.opacity, transparent: material.transparent, depthWrite: material.depthWrite,
    };
    return material;
  }
  if (kind === 'glass') return phong(batch, producerColor(0.18, 0.22, 0.24), 72);
  if (kind === 'rubber') return phong(batch, producerColor(0.04, 0.04, 0.04), 6);
  if (kind === 'rim') return phong(batch, producerColor(0.72, 0.74, 0.76), 88);
  if (kind === 'disc') return phong(batch, producerColor(0.42, 0.43, 0.44), 36);
  if (kind === 'caliper') return phong(batch, producerColor(sr, sg, sb), Math.max(batch.shininess, 48));
  if (kind === 'lamp') return phong(batch, producerColor(0.35, 0.38, 0.40), 64);
  return phong(batch, producerColor(sr, sg, sb), batch.shininess);
}
