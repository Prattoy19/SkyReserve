(function () {
  'use strict';
  const toggle=document.getElementById('skyChatToggle'),panel=document.getElementById('skyChatPanel');
  const log=document.getElementById('skyChatLog'),form=document.getElementById('skyChatForm'),input=document.getElementById('skyChatInput');
  if(!toggle||!panel||!log||!form||!input)return;
  const intents=[
    {id:'book',keys:['book a flight','booking','book flight','reserve','reservation','buy ticket','purchase ticket','choose seat'],answer:'To book: sign in, search your route and date, choose a flight and available seat, select or create a traveler, then create the booking. SkyReserve records a demo payment only; no real money is processed.'},
    {id:'payment',keys:['payment','pay','credit card','charge','money','refund','demo payment'],answer:'SkyReserve currently uses simulated payments for this project demonstration. It does not process real card charges. A cancellation may mark a completed demo payment as refunded in the database ledger; that is not a real bank refund.'},
    {id:'baggage',keys:['baggage','luggage','carry on','checked bag','bag allowance'],answer:'SkyReserve does not currently publish an airline-specific baggage allowance. Please check the details provided by your actual airline or contact SkyReserve Customer Support before traveling.'},
    {id:'disruption',keys:['delayed','delay','cancelled flight','canceled flight','flight disruption','flight recovery','missed flight','rebook','alternative flight'],answer:'If an administrator records a delay or cancellation, affected bookings appear under Flight Recovery. The demo searches direct alternatives on the same route, checks available seats in the original fare class, and lets you request a rebooking. Sign in and open Flight Recovery.'},
    {id:'visa',keys:['visa','passport','visa expired','visa validity','destination visa','travel document','immigration'],answer:'The optional demo visa check uses local OCR to read a printed validity date and destination-country text. It can return valid, expired, destination mismatch, or manual review. It is not an official immigration decision and does not replace government or airline document checks. If uncertain, contact support and consult the destination government.'},
    {id:'pass',keys:['boarding pass','qr code','e boarding','electronic pass','e-pass','check in'],answer:'After the simulated payment is confirmed, SkyReserve can issue a demo electronic boarding pass with a QR verification token, flight number, route, departure/arrival times, passenger name and seat. It is a project demo pass, not an official airline boarding pass or airport check-in.'},
    {id:'discount',keys:['discount','ai discount','offer','cheaper fare','price recommendation'],answer:'The AI Smart Discount feature provides a demonstration discount recommendation from the project model. The offer is optional and the server checks its validity when you book. It is not a real airline fare guarantee.'},
    {id:'account',keys:['login','log in','sign in','password','register','verify email','account'],answer:'Use the account controls in the top navigation to sign in or register. If your email needs verification, open the Verify Email tab. For password recovery, use Reset Password.'},
    {id:'schedule',keys:['flight time','schedule','departure time','arrival time','flight status','available flight','flight search'],answer:'Use Flights to search the current demonstration schedule by departure airport, destination and optional date. The schedule is seeded demo data, not a verified real-world airline timetable.'},
    {id:'support',keys:['support','human','contact','problem','complaint','help me'],answer:'For account-specific or unresolved issues, open Help & Support and submit a support request. The support team can review your details after you sign in.'}
  ];
  function findAnswer(question){
    const q=question.toLowerCase().replace(/[^a-z0-9\s-]/g,' ').replace(/\s+/g,' ').trim();
    let best=null,score=0;
    for(const intent of intents){
      let current=0;
      for(const key of intent.keys)if(q.includes(key))current+=key.includes(' ')?3:1;
      if(current>score){score=current;best=intent;}
    }
    if(/^(hi|hello|hey|good morning|good afternoon)$/.test(q))return 'Hello! I am the SkyReserve automated travel assistant. Ask me about bookings, demo payments, flight recovery, visa screening, or boarding passes.';
    return best&&score>0?best.answer:'I could not confidently match that question to the SkyReserve help topics. I do not want to guess. Please open Help & Support to submit your question to the team.';
  }
  function addMessage(text,who){
    const item=document.createElement('div');item.className='sky-chat-message '+who;item.textContent=text;log.appendChild(item);log.scrollTop=log.scrollHeight;
  }
  function send(text){
    const question=String(text||'').trim();if(!question)return;
    addMessage(question,'user');input.value='';
    window.setTimeout(()=>addMessage(findAnswer(question),'bot'),120);
  }
  toggle.addEventListener('click',()=>{
    const opened=panel.hidden;panel.hidden=!opened;toggle.setAttribute('aria-expanded',String(opened));
    if(opened)input.focus();
  });
  form.addEventListener('submit',event=>{event.preventDefault();send(input.value);});
  panel.addEventListener('click',event=>{
    const chip=event.target.closest('[data-chat-prompt]');if(chip)send(chip.dataset.chatPrompt);
  });
  document.getElementById('skyChatSupport')?.addEventListener('click',()=>{window.location.href='/customer/support';});
})();
