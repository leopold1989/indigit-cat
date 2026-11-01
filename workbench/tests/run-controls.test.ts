import test from 'node:test';
import assert from 'node:assert/strict';
import {commandAvailability,RESET_UNAVAILABLE} from '../src/ui/run-controls.ts';
import type {Lifecycle,NativeCommand} from '../src/native-client.ts';
const states:readonly Lifecycle[]=['queued','ready','running','paused','completed','cancelled','failed','unknown'];
const actions:readonly NativeCommand[]=['start','pause','resume','singleStep','cancel'];

test('commands expose exactly the native lifecycle transitions',()=>{
  // Given all public lifecycle states and explicit permitted transitions.
  const expected={start:['ready'],pause:['running'],resume:['paused'],singleStep:['ready','paused'],cancel:['ready','running','paused']};
  // When availability is requested at each native boundary.
  for(const action of actions)for(const state of states){const result=commandAvailability(state,action);
    // Then illegal commands are disabled with a visible reason.
    assert.equal(result.enabled,expected[action].includes(state),action+'/'+state);if(!result.enabled)assert.ok(result.reason);}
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
test('reset is explicitly unavailable for every lifecycle and never a reconnect alias',()=>{
  // Given no public durable reset capability.
  for(const state of states){
    // When reset availability is requested.
    const result=commandAvailability(state,'reset');
    // Then it remains disabled with the concrete dependency reason.
    assert.equal(result.enabled,false);assert.equal(result.reason,RESET_UNAVAILABLE);}
});
