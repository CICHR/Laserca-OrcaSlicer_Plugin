// Runs the work-offset helpers embedded in page.html. stdin: {"call": "shift"|"parse", ...}; stdout: JSON result.
const fs=require('fs'),vm=require('vm'),path=require('path');
const html=fs.readFileSync(path.join(__dirname,'..','src/laserca/page.html'),'utf8');
const start=html.indexOf('function workOffsetQuery(){'),end=html.indexOf('function startPreparedJob(',start);
if(start<0||end<0)throw Error('work offset helpers not found in page.html');
const job=JSON.parse(fs.readFileSync(0,'utf8'));
const scope={num:(v,d=0)=>Number.isFinite(Number(v))?Number(v):d,fmt:v=>Number(v).toFixed(3).replace(/\.?0+$/,''),
  state:{settings:{gcodeFlavor:job.flavor||'marlin2'},grblFirmware:!!job.grbl},posted:[],lines:[],
  post:(c,p)=>scope.posted.push([c,p]),consoleLine:t=>scope.lines.push(t),setTimeout,clearTimeout};
vm.createContext(scope);vm.runInContext(html.slice(start,end),scope);
let result;
if(job.call==='shift')result=scope.shiftGcodeXY(job.text,job.dx,job.dy);
else if(job.call==='place')result={gcode:scope.placeAtMachineZero(job.text,job.off,job.asked),lines:scope.lines};
else{const q=scope.workOffsetQuery();result=q?{lines:q.lines,done:q.done(job.text),offset:q.parse(job.text)}:null;}
process.stdout.write(JSON.stringify(result));
