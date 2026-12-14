// Runs the printer refresh, binary DXF and wheel helpers embedded in page.html.
// stdin: {"call": name, ...}; stdout: JSON result.
const fs=require('fs'),vm=require('vm'),path=require('path');
const html=fs.readFileSync(path.join(__dirname,'..','src/laserca/page.html'),'utf8').replace(/\r\n/g,'\n');
function extract(name){
  const start=html.indexOf(`function ${name}(`);if(start<0)throw Error(`${name} not found in page.html`);
  let depth=0,i=html.indexOf('){',start)+1;
  for(;i<html.length;i++){const c=html[i];if(c==='{')depth++;else if(c==='}'&&--depth===0)break;}
  return html.slice(start,i+1);
}
const names=['printerSignature','updatePrinters','syncFromOrcaSelection','resolvePrinter','normalizePrinterToken','activePrinter',
  'normalizeMachineBundle','normalizeLaserModuleSettings','normalizeQuickCommands','laserLibraryKey','mergeLaserLibrariesFromBundle',
  'ensureDefaultLaserLibrary','isBinaryDxf','bytesToBase64','wheelZoom'];
const job=JSON.parse(fs.readFileSync(0,'utf8')),log=[];
const step=name=>(...args)=>{log.push([name,...args].join(' '));};
const scope={state:job.state||{},post:step('post'),snapshotActiveMachine:step('snapshot'),applyActiveMachine:step('apply'),
  persistMachines:step('save'),syncMachineSelect(){},clamp:(v,a,b)=>Math.max(a,Math.min(b,v)),btoa};
vm.createContext(scope);
vm.runInContext(html.match(/^const BINARY_DXF=.*$/m)[0]+'\n'+names.map(extract).join('\n'),scope);
let result;
if(job.call==='refresh')for(const [printers,current] of job.refreshes)scope.updatePrinters(printers,current);
else if(job.call==='select')for(const name of job.names)scope.syncFromOrcaSelection(name);
else if(job.call==='binary'){const bytes=new Uint8Array(Buffer.from(job.data,'base64'));result={binary:scope.isBinaryDxf(bytes),base64:scope.bytesToBase64(bytes)};}
else if(job.call==='wheel')result=job.events.map(e=>scope.wheelZoom(e));
process.stdout.write(JSON.stringify(result||{log,state:scope.state}));
