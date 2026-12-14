// Dependency-free test runner for the Gerber import embedded in page.html.
// stdin: {"gerber": "...", "options": {...gerberSegments options}, "spacing": 0.1, "segments": [...optional plain input]}
const fs=require('fs'),vm=require('vm'),path=require('path');
const root=path.join(__dirname,'..');
const html=fs.readFileSync(path.join(root,'src/laserca/page.html'),'utf8');
const start=html.indexOf('/* Gerber RS-274X import'),end=html.indexOf('/* End of Gerber import */',start);
const hatchStart=html.indexOf('function buildHatchPaths('),hatchEnd=html.indexOf('\n',hatchStart);
if(start<0||end<0||hatchStart<0)throw Error('Gerber import not found in page.html');
const scope={num:(v,d=0)=>Number.isFinite(Number(v))?Number(v):d};
vm.createContext(scope);
vm.runInContext(html.slice(start,end)+'\n'+html.slice(hatchStart,hatchEnd),scope,{timeout:20000});
const job=JSON.parse(fs.readFileSync(0,'utf8'));
try{
  const t0=Date.now();
  let parsed=null,segments=job.segments||[];
  if(job.gerber!=null){parsed=scope.parseGerber(job.gerber);segments=scope.gerberSegments(parsed,job.options||{});}
  const rows=job.options&&job.options.mode==='lines'?[]:scope.buildHatchPaths(segments,job.spacing||0.1);
  const ms=Date.now()-t0;
  const summary=parsed&&{stats:parsed.stats,warnings:parsed.warnings,bounds:parsed.bounds,lineBounds:parsed.lineBounds,
    negative:parsed.negative,groups:parsed.groups.map(g=>({clear:g.clear,contours:g.contours.length})),paths:parsed.paths.length,outlines:parsed.outlines.length};
  process.stdout.write(JSON.stringify({parsed:summary,segments,rows,ms}));
}catch(e){process.stdout.write(JSON.stringify({error:String(e&&e.message||e)}));}
