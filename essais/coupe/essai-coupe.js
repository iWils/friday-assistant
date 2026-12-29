// vrai chatbot v2.9.16 + modules ecoute et coupe ; Claude, voix et texte reconnu sont simulés
const fs=require("fs"),{spawnSync}=require("child_process");const T=process.env.T;
const t0=Date.now();const J=(m)=>fs.appendFileSync(T+"/journal",`${(Date.now()/1000).toFixed(2)} ${m}\n`);
const srv=require("./cloud-api/server");let n=0;
const S=fs.readdirSync(process.env.SARAH).sort();
const poser=()=>{srv.ttsProcessor=tts;require("./cloud-api/llm").chatWithLLMStream=llm;srv.recognizeAudio=asr};const tts=async()=>{const src=process.env.SARAH+"/"+S[n%S.length],o=`${T}/tts${n++}.wav`;await new Promise(f=>setTimeout(f,300));spawnSync("/usr/bin/sox",["-v","0.9",src,"-r","48000","-c","2","-b","16",o]);return{filePath:o,duration:(fs.statSync(o).size-44)/192}};
const llm=async(p,partial,fin)=>{for(let i=0;i<Number(process.env.PHRASES||5);i++){partial((process.env.DIT||"Voici la phrase numéro un de ma réponse.").split("|")[i%(process.env.DIT||"").split("|").length]+" ");await new Promise(f=>setTimeout(f,100))}fin()};
const textes=(process.env.TEXTES||"").split("|");
const asr=async f=>{if(!fs.existsSync(f)){J("asr: rien");return ""}fs.copyFileSync(f,T+`/recu${Date.now()}.wav`);const t=textes.shift()||"";J(`asr: ${((fs.statSync(f).size-44)/32000).toFixed(1)} s -> « ${t} »`);return t};
const {FlowStateMachine}=require("./core/chat-flow/stateMachine");const o=FlowStateMachine.prototype.transitionTo;
FlowStateMachine.prototype.transitionTo=function(e){J("ETAT "+e);global.flux=this.ctx;return o.call(this,e)};
poser();const C=require("./core/ChatFlow").default;const c=new C({});
setTimeout(()=>{poser();c.asrText="raconte";c.wakeSessionActive=process.env.SESSION!=="0";if(process.env.EXTERNE){c.pendingExternalReply="Rappel : appeler le garage. C'est important. Ne tarde pas trop.";c.transitionTo("external_answer")}else c.transitionTo("answer");
 const v=()=>{if(process.env.VOIX_A)setTimeout(()=>{fs.writeFileSync(T+"/voix.quand",String(Date.now()/1000));J("UTILISATEUR PARLE")},Number(process.env.VOIX_A)*1000)};v();
 if(process.env.BOUTON_A)setTimeout(()=>{J("BOUTON");c.answerAbort?.abort();c.streamResponser.stop();c.startWakeSession(false)},process.env.BOUTON_A*1000);
},Number(process.env.DEPART||1500));
setTimeout(()=>{J("fin, état "+c.currentFlowName);process.exit()},Number(process.env.DUREE||25)*1000);
