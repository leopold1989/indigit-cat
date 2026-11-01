import test from 'node:test';
import assert from 'node:assert/strict';
import {nativeInspectionComponent} from '../src/scene-tools.ts';

test('native wheel instances resolve to their distinct canonical engineering owners',()=>{
  // Given the four IDs actually admitted by the native packet contract.
  const instances=['FL','FR','RL','RR'] as const;
  // When display instances enter the existing inspection API.
  const owners=instances.map(instance=>nativeInspectionComponent({instance}));
  // Then the native local-to-body matrix is not replaced by another wheel translation.
  assert.deepEqual(owners,['tyre_FL','tyre_FR','tyre_RL','tyre_RR']);
});

test('non-wheel native parts retain the canonical body owner',()=>{
  // Given a part whose separate native part ID lives alongside its engineering owner.
  // When that part has no wheel instance.
  const owner=nativeInspectionComponent({instance:''});
  // Then display interior/powertrain geometry does not invent an engineering component.
  assert.equal(owner,'closed_body');
});

test('unknown wheel instance cannot acquire a canonical identity',()=>{
  // Given an invalid runtime instance, independently of the compile-time union.
  // When the mapping is invoked from an untyped boundary.
  const invoke=(instance:string)=>Reflect.apply(nativeInspectionComponent,null,[{instance}]);
  // Then no default wheel/body identity is fabricated.
  assert.throws(()=>invoke('XX'),{code:'Component'});
});
