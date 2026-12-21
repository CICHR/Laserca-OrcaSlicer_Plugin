// Dependency-free test runner for the exact parser embedded in page.html.
const fs=require('fs'),vm=require('vm'),path=require('path');
const root=path.join(__dirname,'..');
const html=fs.readFileSync(path.join(root,'src/laserca/page.html'),'utf8');
const start=html.indexOf('function flattenDxfSpline('),end=html.indexOf('function objectIds(){',start);
if(start<0||end<0)throw Error('DXF parser not found in installed page');
let counter=0;
const scope={
  uid:()=>String(++counter),
  defaultLayer:(name,color)=>({name,color,visible:true,output:true,speed:1000,power:100,order:0}),
  aciColor:n=>({1:'#ff0000',2:'#ffff00',3:'#00ff00',7:'#ffffff'})[n]||'#ffffff',
  trueColor:n=>'#'+(n&0xffffff).toString(16).padStart(6,'0'),
  colorToRgbHex:s=>s.toLowerCase(),
};
vm.createContext(scope);vm.runInContext(html.slice(start,end),scope,{timeout:12000});
const dxf=fs.readFileSync(0,'utf8');
const opts=process.env.LASERCA_DXF_OPTS?JSON.parse(process.env.LASERCA_DXF_OPTS):{};
try{const result=scope.parseDXF(dxf,opts);process.stdout.write(JSON.stringify(result));}
catch(e){process.stdout.write(JSON.stringify({error:String(e)}));process.exitCode=1;}
