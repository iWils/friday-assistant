const Module=require("module"),load=Module._load,fs=require("fs"),{execSync}=require("child_process");
Module._load=function(n,...r){if(/device\/display$/.test(n))return {display:(s)=>console.log("ECRAN",s.text)};return load.call(this,n,...r)};
const T=process.env.T,p=require("../plugins/ecoute").activate({env:{ECOUTE_SANS_MICRO:"1",ECOUTE_DOSSIER:T,ANTHROPIC_BASE_URL:process.env.CLAUDE}});
const w=(s)=>new Promise(f=>setTimeout(f,s*1000)),vit=()=>{try{return execSync(`pgrep -fc "${T}/kroko/secours.p[y]"`)+""}catch{return "0"}};
(async()=>{for(const a of process.env.PAS.split(" ")){
 if(a==="up")fs.writeFileSync("/tmp/tr/marche","");else if(a==="down")fs.rmSync("/tmp/tr/marche",{force:true});else if(/^\d/.test(a))await w(+a);
 else if(a==="deux"){const d=Date.now();console.log(process.env.CAS,await Promise.all([0,1].map(()=>p.recognizeAudio("/tmp/tr/4.wav"))),(Date.now()-d)/1000)}
 else{const d=Date.now(),r=await p.recognizeAudio("/tmp/tr/4.wav");console.log(process.env.CAS,JSON.stringify(r),((Date.now()-d)/1000).toFixed(1)+" s, kroko en mémoire :",vit().trim())}
}process.exit()})()
