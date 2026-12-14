// Runs the fill, overscan, overcut, layer-settings and copy-pattern helpers embedded in page.html.
// stdin: {"call": name, "args": [...]}; stdout: JSON result. Copy-pattern calls return the copied points.
const fs=require('fs'),vm=require('vm'),path=require('path');
const html=fs.readFileSync(path.join(__dirname,'..','src/laserca/page.html'),'utf8');
function extract(name){
  const start=html.indexOf(`function ${name}(`);if(start<0)throw Error(`${name} not found in page.html`);
  let depth=0,i=html.indexOf('{',start);
  for(;i<html.length;i++){const c=html[i];if(c==='{')depth++;else if(c==='}'&&--depth===0)break;}
  return html.slice(start,i+1);
}
const names=['buildHatchPaths','buildScanPaths','overscanRun','overcutPath','layerOptions','layerSettingsFrom','patternPitch','patternTransforms','anchorPoints','patternSnap'];
const scope={num:(v,d=0)=>Number.isFinite(Number(v))?Number(v):d,clamp:(v,a,b)=>Math.max(a,Math.min(b,v)),
  dist:(a,b)=>Math.hypot(a.x-b.x,a.y-b.y),buildFillGroupHatch:()=>{throw Error('fill groups are not used here');}};
vm.createContext(scope);vm.runInContext(names.map(extract).join('\n'),scope);
const job=JSON.parse(fs.readFileSync(0,'utf8'));
let result;
if(job.call==='patternTransforms'){
  const r=scope.patternTransforms(...job.args);
  result={error:r.error,copies:r.fns.map(f=>job.points.map(p=>{const q=f(p);return[+q.x.toFixed(6),+q.y.toFixed(6)];}))};
}else if(job.call==='anchorPoints')result=scope.anchorPoints(job.args[0],new Set(job.args[1]),job.args[2],job.args[3]);
else result=scope[job.call](...job.args);
process.stdout.write(JSON.stringify(result));
