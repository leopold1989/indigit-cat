import test from 'node:test';
import assert from 'node:assert/strict';
import {commandAvailability} from '../src/ui/run-controls.ts';
import type {Lifecycle,NativeCommand} from '../src/native-client.ts';
const states:readonly Lifecycle[]=['queued','ready','running','paused','completed','cancelled','failed','unknown'];
const actions:readonly NativeCommand[]=['start','pause','resume','singleStep','cancel','reset'];

test('a queued service job can be cancelled before a native session exists',()=>{
  // Given a queued job waiting for the occupied native slot.
  // When the user requests its only supported mutation.
  assert.equal(commandAvailability('queued','cancel').enabled,true);
  // Then native-only actions remain unavailable with a reason.
  for(const action of ['start','pause','resume','singleStep','reset'] as const){
    const result=commandAvailability('queued',action);assert.equal(result.enabled,false);assert.ok(result.reason);
  }
});
test('closed and unknown sessions cannot dispatch native commands',()=>{
  // Given sessions with no live native command owner.
  // When availability is requested.
  for(const state of ['completed','cancelled','failed','unknown'] as const)for(const action of actions){
    const result=commandAvailability(state,action);
    // Then no mutation is offered and its disabled reason is visible.
    assert.equal(result.enabled,false);assert.ok(result.reason);
  }
});
test('a pending command suppresses every mutation including a duplicate step',()=>{
  // Given a Ready/Paused command already in flight.
  for(const action of actions){
    // When the user attempts another mutation.
    const result=commandAvailability('paused',action,true);
    // Then it is disabled before any transport call.
    assert.equal(result.enabled,false);assert.ok(result.reason);}
});
test('uncertain outcomes require readback instead of an automatic retry',()=>{
  // Given a transport failure with confirmed history retained.
  for(const action of actions){
    // When controls derive available commands.
    const result=commandAvailability('paused',action,false,true);
    // Then no mutation is enabled.
    assert.equal(result.enabled,false);assert.ok(result.reason);}
});
test('historical views disable every current-generation mutation',()=>{
    for(const state of states)for(const action of actions){
      const result=commandAvailability(state,action,false,false,true);
      assert.equal(result.enabled,false);assert.match(result.reason,/历史代只读/);
    }
    assert.equal(commandAvailability('paused','singleStep').enabled,true);
    assert.equal(commandAvailability('paused','reset').enabled,true);
});
test('reset requires an explicit stable boundary and cannot reset a closed session',()=>{
  // Given every lifecycle exposed by the service.
  for(const state of states){
    // When reset eligibility is evaluated.
    const result=commandAvailability(state,'reset');
    // Then only ready and paused sessions permit an explicit reset.
    assert.equal(result.enabled,state==='ready'||state==='paused');if(!result.enabled)assert.ok(result.reason);}
});
