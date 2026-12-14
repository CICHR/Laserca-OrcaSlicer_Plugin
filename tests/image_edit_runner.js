// Dependency-free test runner for the picture engraving and vector edit code embedded in page.html.
// stdin: [{"fn": "<function name>", "args": [...]}, ...]; pictures are passed as {"w", "h", "gray": [0..255, ...]}.
const fs=require('fs'),vm=require('vm'),path=require('path');
const root=path.join(__dirname,'..');
const html=fs.readFileSync(path.join(root,'src/laserca/page.html'),'utf8');
const block=(a,b)=>{const s=html.indexOf(a),e=html.indexOf(b,s);if(s<0||e<0)throw Error(`${a} not found in page.html`);return html.slice(s,e);};
const scope={clamp:(v,a,b)=>Math.max(a,Math.min(b,v)),num:(v,d=0)=>Number.isFinite(Number(v))?Number(v):d,
  fmt:v=>Number(v).toFixed(3).replace(/\.?0+$/,''),btoa:s=>Buffer.from(s,'binary').toString('base64'),atob:s=>Buffer.from(s,'base64').toString('binary')};
vm.createContext(scope);
vm.runInContext(block('/* Raster images','/* End of raster images */')+'\n'+block('/* Vector editing','/* End of vector editing */'),scope,{timeout:20000});
const ALLOWED=new Set(['defaultImageSettings','normalizeImageSettings','rgbaToGray','imageToneTable','imageFrame','frameUV','imageRasterRows',
  'imagePreviewPixels','grayToBase64','base64ToGray','nodeKey','editNodes','editInsertNode','editDeleteNode','editDeleteSegment','editComponents',
  'editWeldNodes','editMergeNodes','editSeparateEnds','editCleanSegs','editOpenEnds','editClosePaths','editNearestSegment','editChain','editTrim']);
const picture=v=>v&&typeof v==='object'&&Array.isArray(v.gray)?{...v,gray:Uint8Array.from(v.gray)}:v;
const plain=v=>v instanceof Map?[...v.values()]:ArrayBuffer.isView(v)?Array.from(v):v;
const out=[];
for(const job of JSON.parse(fs.readFileSync(0,'utf8'))){
  try{if(!ALLOWED.has(job.fn))throw Error(`unknown function ${job.fn}`);const args=(job.args||[]).map(picture);
    if((job.fn==='editComponents'||job.fn==='editSeparateEnds')&&Array.isArray(args[1]))args[1]=new Set(args[1]);if(job.fn==='editWeldNodes'&&Array.isArray(args[2]))args[2]=new Set(args[2]);if(job.fn==='grayToBase64')args[0]=Uint8Array.from(args[0]);out.push({result:plain(scope[job.fn](...args))});}
  catch(e){out.push({error:String(e&&e.message||e)});}
}
process.stdout.write(JSON.stringify(out,(k,v)=>plain(v)));
