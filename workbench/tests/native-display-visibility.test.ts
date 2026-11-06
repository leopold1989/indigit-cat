import test from 'node:test';
import assert from 'node:assert/strict';
import type {Object3D} from 'three';
import {NativeDisplay} from '../src/native-display.ts';
import type {DisplayBatch, DisplayGroup, DisplayGroupId, NativeDisplayPacket} from '../src/display-loader.ts';

const groups:readonly DisplayGroup[] = [
  {id:'body',owner:'body',status:'separable',reason:'fixture'},
  {id:'cabin',owner:'body',status:'merged',reason:'fixture'},
  {id:'engine',owner:'engine',status:'separable',reason:'fixture'},
  {id:'drivetrain',owner:'drivetrain',status:'separable',reason:'fixture'},
  {id:'suspension',owner:'suspension',status:'separable',reason:'fixture'},
];
function batch(component:DisplayBatch['component'],canonicalPart:DisplayGroupId,owner:DisplayGroupId,visible:boolean):DisplayBatch {
  return {component,canonicalPart,owner,visible,instance:'',source:'fixture',nativeMaterial:null,
    primitive:'triangles',glPrimitive:4,vertexStart:0,vertexCount:3,indexStart:0,indexCount:3,
    matrix:[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],rgba:[.5,.5,.5,1],specular:[0,0,0,1],
    materialClass:'native-fixed',shininess:0,lighting:true,blend:false,lineWidth:1,pointSize:1,
    positions:[0,0,0,1,0,0,0,1,0],normals:[0,0,1,0,0,1,0,0,1],indices:[0,1,2]};
}
function packet(showStructure:boolean):NativeDisplayPacket {
  return {identity:{manifestSha256:'a',displayAssetHash:'b',sourceInputSha256:'c',displayGeometryHash:'d',
      displayAssemblyHash:'e',displayAppearanceHash:'f'},
    surface:'sculpted-scene',object:'body',mode:0,crankRadians:0,hoodDegrees:0,electric:false,awd:false,
    neutralTrack:true,showStructure,effects:false,appearance:'A',engineeringBodyId:'fixture',
    groups,wheelInstances:[],batches:[
      batch('body-shell','body','body',true),
      batch('glass','cabin','body',false),
      batch('scene-engine','engine','engine',showStructure),
      batch('scene-drivetrain','drivetrain','drivetrain',showStructure),
      batch('scene-suspension','suspension','suspension',showStructure),
    ],boundsM:{min:[0,0,0],max:[1,1,0]},solverReady:false,mapEligible:false,
    scientificStatus:'UNKNOWN',completeCollision:'UNKNOWN',sweepStatus:'UNKNOWN'};
}
function visible(object:Object3D|undefined):boolean {
  assert.ok(object);
  for(let current:Object3D|null=object;current;current=current.parent)if(!current.visible)return false;
  return true;
}

test('default-hidden sculpted structure can be shown and hidden without changing packet visibility',()=>{
  const input=packet(false),before=JSON.stringify(input),display=new NativeDisplay(input);
  try{
    assert.deepEqual(display.objects.map(visible),input.batches.map(value=>value.visible));
    for(const [id,index] of [['engine',2],['drivetrain',3],['suspension',4]] as const){
      const ownerInitiallyVisible=display.state().groups.find(group=>group.id===id)?.ownerVisible;
      display.setVisibility(id,true);
      assert.equal(visible(display.objects[index]),true,id+' must reveal its actual batch');
      assert.equal(ownerInitiallyVisible,false);
      assert.equal(visible(display.objects[1]),false,'unrelated hidden body batch stays hidden');
      display.setVisibility(id,false);
      assert.equal(visible(display.objects[index]),false);
      display.setVisibility(id,true);
      assert.equal(visible(display.objects[index]),true);
    }
    assert.equal(JSON.stringify(input),before,'display state must not mutate producer evidence');
  }finally{display.dispose();}
});

test('producer-visible structure retains its original initial visibility',()=>{
  const input=packet(true),display=new NativeDisplay(input);
  try{
    assert.deepEqual(display.objects.map(visible),input.batches.map(value=>value.visible));
    display.setVisibility('engine',false);
    assert.equal(visible(display.objects[2]),false);
    display.setVisibility('engine',true);
    assert.equal(visible(display.objects[2]),true);
    assert.equal(visible(display.objects[1]),false);
  }finally{display.dispose();}
});

test('mixed and non-scene hidden batches are not promoted to visible',()=>{
  const original=packet(false),engine=batch('scene-engine','engine','engine',true);
  const mixed:NativeDisplayPacket={...original,batches:[...original.batches,engine]};
  const display=new NativeDisplay(mixed);
  const studio:NativeDisplayPacket={...original,surface:'model-studio',
    batches:[batch('engine-bay','engine','engine',false)]};
  const other=new NativeDisplay(studio);
  try{
    display.setVisibility('engine',true);
    assert.equal(visible(display.objects[2]),false);
    assert.equal(visible(display.objects[5]),true);
    other.setVisibility('engine',true);
    assert.equal(visible(other.objects[0]),false);
  }finally{display.dispose();other.dispose();}
});

test('unavailable structure never acquires placeholder geometry',()=>{
  const original=packet(false);
  const input:NativeDisplayPacket={...original,groups:original.groups.map(group=>group.id==='engine'
      ? {...group,owner:'',status:'unavailable'} : group),
    batches:original.batches.filter(value=>value.owner!=='engine')};
  const display=new NativeDisplay(input);
  try{
    assert.equal(display.root.getObjectByName('engine'),undefined);
    assert.throws(()=>display.setVisibility('engine',true),{code:'Component'});
    assert.equal(display.objects.length,original.batches.length-1);
  }finally{display.dispose();}
});
