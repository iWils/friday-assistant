const {enregistrer}=require("../src/micro"),fs=require("fs"),{spawn,execSync}=require("child_process");
const T=process.env.T, o={entree:"FAUXMIC",sortie:"HP",silence:1.5};
const libre=()=>{try{execSync(`flock -n ${T}/verrou true`);return true}catch{return false}};
const eveil=()=>new Promise(f=>{const p=spawn(process.env.P,[],{env:{...process.env,FRIDAY_SUITE:"1"}});p.stdout.on("data",d=>/WAKE/.test(d)&&setTimeout(f,100));p.stderr.on("data",d=>console.log("err",""+d))});
(async()=>{
 fs.writeFileSync(T+"/t0",""+Date.now()/1000);fs.writeFileSync(T+"/appel","1.5");
 await eveil(); console.log("relais tient le micro",!libre());
 const c=new AbortController();setTimeout(()=>c.abort(new Error("bouton")),400);
 await enregistrer(T+"/user-1.wav",20,c.signal,o).catch(e=>console.log("abandon:",e.message,"micro libre",libre(),fs.readdirSync(T+"/me").join()));
 // sans chatbot : rendu seul après 6 s
 fs.writeFileSync(T+"/t0",""+Date.now()/1000);
 await eveil(); await new Promise(f=>setTimeout(f,7000)); console.log("sans client, micro libre",libre(),fs.readdirSync(T+"/me").join());
 // relais orphelin puis relance de l'écoute : reprend le micro
 fs.writeFileSync(T+"/t0",""+Date.now()/1000);
 await eveil(); fs.writeFileSync(T+"/t0",""+Date.now()/1000); await eveil(); console.log("reprise après orphelin ok, busy:",fs.existsSync(T+"/busy"));
 execSync(`kill $(cat ${T}/me/suite.sock.pid)`); await new Promise(f=>setTimeout(f,400));
 // relance directe sans relais, puis panne de micro
 const x=await enregistrer(T+"/user-2.wav",1,undefined,o); console.log("sans relais:",x.slice(-10),libre());
 process.exit()})()
