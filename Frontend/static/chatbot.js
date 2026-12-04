(function(){
 'use strict';
 const toggle=document.getElementById('skyChatToggle'),panel=document.getElementById('skyChatPanel');
 const log=document.getElementById('skyChatLog'),form=document.getElementById('skyChatForm'),input=document.getElementById('skyChatInput');
 if(!toggle||!panel||!log||!form||!input)return;
 function addMessage(text,who){
  const item=document.createElement('div');item.className='sky-chat-message '+who;item.textContent=text;log.appendChild(item);log.scrollTop=log.scrollHeight;
 }
 async function send(question){
  question=String(question||'').trim();if(!question)return;
  addMessage(question,'user');input.value='';
  const button=form.querySelector('button[type="submit"]');if(button)button.disabled=true;
  try{
   const result=await api('/api/chatbot/answer',{method:'POST',body:JSON.stringify({question})},{auth:false});
   addMessage(result.answer,'bot');
  }catch(error){
   addMessage('The FAQ assistant is temporarily unavailable. Please open Help & Support for assistance.','bot');
  }finally{if(button)button.disabled=false;input.focus();}
 }
 toggle.addEventListener('click',()=>{
  const opened=panel.hidden;panel.hidden=!opened;toggle.setAttribute('aria-expanded',String(opened));if(opened)input.focus();
 });
 form.addEventListener('submit',event=>{event.preventDefault();send(input.value);});
 panel.addEventListener('click',event=>{
  const chip=event.target.closest('[data-chat-prompt]');if(chip)send(chip.dataset.chatPrompt);
 });
 document.getElementById('skyChatSupport')?.addEventListener('click',()=>{window.location.href='/customer/support';});
})();
