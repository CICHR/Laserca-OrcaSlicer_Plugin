// Evaluates an editable spline definition with the exact math embedded in page.html.
const fs=require('fs'),vm=require('vm'),path=require('path');
const html=fs.readFileSync(path.join(__dirname,'..','src/laserca/page.html'),'utf8');
const start=html.indexOf('function makeNurbsEvaluator('),end=html.indexOf('function parseDXF(',start);
if(start<0||end<0)throw Error('spline math not found in page.html');
const scope={};
vm.createContext(scope);vm.runInContext(html.slice(start,end),scope,{timeout:12000});
const definition=JSON.parse(fs.readFileSync(0,'utf8'));
try{process.stdout.write(JSON.stringify({samples:scope.splineSamples(definition),handles:definition.kind==='fit'?scope.fitSplineHandles(definition):null}));}
catch(e){process.stdout.write(JSON.stringify({error:String(e.message||e)}));process.exitCode=1;}
