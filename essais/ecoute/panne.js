const Module=require("module"),load=Module._load,fs=require("fs");
Module._load=function(n,...r){if(/device\/display$/.test(n))return {display:(s)=>console.log("ECRAN",s.text)};return load.call(this,n,...r)};
const p=require("../plugins/ecoute").activate({env:{ECOUTE_SANS_MICRO:"1",ECOUTE_DOSSIER:process.env.T}});
(async()=>{for(let i=0;i<Number(process.env.N||1);i++){const d=Date.now();const r=await p.recognizeAudio("/tmp/tr/4.wav");console.log(process.env.CAS,JSON.stringify(r),((Date.now()-d)/1000).toFixed(1)+" s");if(process.env.P)await new Promise(f=>setTimeout(f,+process.env.P))}process.exit()})()
