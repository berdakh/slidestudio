// Exercise the exact player script with a simulated SCORM 1.2 host.
const vm=require("node:vm"),assert=require("node:assert/strict"),fs=require("node:fs");
const script=fs.readFileSync(process.argv[2],"utf8");
for(const mode of ["offline","not attempted","completed","failure"]){
 let current=mode,commits=0,finished=0,exit;
 const nodes={done:{disabled:false},status:{}};
 const API={LMSInitialize:()=>"true",LMSGetValue:()=>current,
 LMSSetValue:(k,v)=>{assert.equal(k,"cmi.core.lesson_status");current=v;return "true"},
 LMSCommit:()=>{commits++;return mode==="failure"?"false":"true"},LMSFinish:()=>{finished++;return "true"}};
 const window={parent:mode==="offline"?null:{API},addEventListener:(key,f)=>{assert.equal(key,"pagehide");exit=f}};
 vm.runInNewContext(script,{window,document:{getElementById:id=>nodes[id]}});
 if(mode==="not attempted")assert.equal(current,"incomplete");
 if(mode==="completed")assert(nodes.done.disabled);
 if(!nodes.done.disabled)nodes.done.onclick();
 if(mode==="failure")assert.match(nodes.status.textContent,/Could not save/);
 else if(mode==="offline")assert.match(nodes.status.textContent,/not saved/);
 else {assert.equal(current,"completed");assert(nodes.done.disabled)}
 exit();assert.equal(finished,Number(mode!=="offline"));
 if(mode==="not attempted")assert.equal(commits,2);
 console.log(mode,"passed")
}
