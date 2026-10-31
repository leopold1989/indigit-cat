import {evaluate,initialState,step,validateConfig} from './model.ts';
import type {Config,PairSample,State} from './model.ts';
type Command={type:'start';config:Config;runId:string;generation:number}|{type:'pause'|'resume'|'cancel'};
let config:Config, a:State,b:State,index=0,generation=0,runId='',running=false,ended=false;
let timer:ReturnType<typeof setTimeout>|undefined;
function send(type:string,extra:Record<string,unknown>={}){self.postMessage({type,generation,runId,clientIdentity:'legacy-ts-demo',...extra});}
function snapshot():PairSample{return {A:evaluate(config,config.A,a,index*config.sampleDt),B:evaluate(config,config.B,b,index*config.sampleDt)};}
function tick(){
  if(!running||ended)return;
  try {
    for(let i=0;i<Math.round(config.sampleDt/config.dt);i++){a=step(config,config.A,a);b=step(config,config.B,b);}
    index++;send('sample',{sample:snapshot()});
    if(index>=Math.round(config.duration/config.sampleDt)){running=false;ended=true;send('completed');return;}
    timer=setTimeout(tick,25); // Wall-clock pacing only; fixed solver steps own simulation time.
  }catch(e){running=false;ended=true;send('error',{message:e instanceof Error?e.message:String(e)});}
}
self.onmessage=(event:MessageEvent<Command>)=>{
  const c=event.data;
  if(c.type==='start'){
    try{validateConfig(c.config);clearTimeout(timer);config=c.config;runId=c.runId;generation=c.generation;index=0;a=initialState(config);b=initialState(config);ended=false;running=true;send('started',{sample:snapshot()});timer=setTimeout(tick,25);}catch(e){send('error',{message:String(e)});}
  }else if(c.type==='pause'&&running){clearTimeout(timer);running=false;send('paused');}
  else if(c.type==='resume'&&!running&&!ended){running=true;send('resumed');timer=setTimeout(tick,25);}
  else if(c.type==='cancel'&&!ended){clearTimeout(timer);running=false;ended=true;send('cancelled');}
};
