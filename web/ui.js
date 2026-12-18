(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const form=$('boot'),engine=$('engine'),archive=$('archive'),status=$('status'),trace=$('trace'),save=$('save');
  let active=null,timer,lastReport;
  function setState(state,text){status.dataset.state=state;status.textContent=text;}
  function end(){clearTimeout(timer);active?.terminate();active=null;$('run').disabled=false;$('stop').disabled=true;engine.disabled=archive.disabled=false;}
  $('stop').onclick=()=>{end();setState('stopped','Boot stopped.');};
  save.onclick=()=>{
    const a=document.createElement('a');a.download='pes2011-boot-report.json';
    a.href=URL.createObjectURL(new Blob([JSON.stringify(lastReport,null,2)+'\n'],{type:'application/json'}));
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  form.addEventListener('submit',async ev=>{
    ev.preventDefault();if(active||!engine.files.length)return;
    trace.hidden=save.hidden=true;trace.textContent='';lastReport=null;
    if(!window.isSecureContext){setState('error','Open this page at http://127.0.0.1, using the supplied start script.');return;}
    const e=engine.files[0],p=archive.files[0];
    if(e.size!==812632 || (p&&p.size!==37338999)){
      setState('error','Wrong file size. Use the matching PES2011.s3e and, optionally, package.dz.');return;
    }
    $('run').disabled=true;$('stop').disabled=false;engine.disabled=archive.disabled=true;
    setState('running','Reading and verifying local files…');
    let worker;
    try{
      active=worker=new Worker('worker.js');
      timer=setTimeout(()=>{if(active===worker){end();setState('error','Boot exceeded the 30-second limit. The worker was stopped.');}},30000);
      worker.onerror=()=>{if(active===worker){end();setState('error','Could not start the WebAssembly worker. Relaunch using start.py.');}};
      worker.onmessage=({data})=>{
        if(active!==worker)return;
        if(data.kind==='phase'){setState('running',data.text);return;}
        end();
        if(data.kind==='error'){setState('error',data.text);return;}
        lastReport=data.result;trace.textContent=JSON.stringify(lastReport,null,2);trace.hidden=save.hidden=false;
        const {status:reason, name, calls, openedArchive}=lastReport;
        if(reason==='unimplemented-import'){
          setState('result',`${openedArchive?'Archive read test ran. ':''}Stopped at unimplemented ${name} after ${calls.toLocaleString()} Airplay calls.`);
        }else setState(reason==='runtime-error'?'error':'result',`Boot ended: ${reason}. See the report below.`);
      };
      const [eb,pb]=await Promise.all([e.arrayBuffer(),p?.arrayBuffer()]);
      if(active===worker)worker.postMessage({engine:eb,archive:pb},pb?[eb,pb]:[eb]);
    }catch(err){if(!worker||active===worker){end();setState('error',err?.message||String(err));}}
  });
})();
