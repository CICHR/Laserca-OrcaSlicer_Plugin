// Dependency-free test runner for the SVG import embedded in page.html.
// stdin: {"svg": "...", "options": {...parseSvg options}, "hatch": 0.1 (optional line spacing in mm)}
// With "hatch", fill items become segments the way the editor stores them (one winding group per nonzero shape)
// and are scanned with the fill engraving code of the page.
const fs=require('fs'),vm=require('vm'),path=require('path');
const root=path.join(__dirname,'..');
const html=fs.readFileSync(path.join(root,'src/laserca/page.html'),'utf8');
const block=(a,b)=>{const s=html.indexOf(a),e=html.indexOf(b,s);if(s<0||e<0)throw Error(`${a} not found in page.html`);return html.slice(s,e);};
const hatchStart=html.indexOf('function buildHatchPaths('),hatchEnd=html.indexOf('\n',hatchStart);
if(hatchStart<0)throw Error('buildHatchPaths not found in page.html');
const scope={num:(v,d=0)=>Number.isFinite(Number(v))?Number(v):d};
vm.createContext(scope);
vm.runInContext(block('/* SVG import','/* End of SVG import */')+'\n'+block('/* Gerber RS-274X import','/* End of Gerber import */')+'\n'+html.slice(hatchStart,hatchEnd),scope,{timeout:20000});
const job=JSON.parse(fs.readFileSync(0,'utf8'));
try{
  const t0=Date.now(),result=scope.parseSvg(job.svg,job.options||{}),ms=Date.now()-t0;let rows=null;
  if(job.hatch){const segs=[];result.items.forEach((it,index)=>{if(it.kind!=='fill')return;for(const p of it.paths){const n=p.pts.length;for(let k=0;k<n;k++){const a=p.pts[k],b=p.pts[(k+1)%n],s={x1:a.x,y1:a.y,x2:b.x,y2:b.y};if(it.rule==='nonzero'){s.fillGroup=index;s.fillClear=false;}segs.push(s);}}});rows=scope.buildHatchPaths(segs,job.hatch);}
  process.stdout.write(JSON.stringify({result,rows,ms}));
}catch(e){process.stdout.write(JSON.stringify({error:String(e&&e.message||e)}));}
