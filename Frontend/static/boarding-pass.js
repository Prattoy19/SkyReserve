(function(){
 'use strict';
 const status=document.getElementById('boardingPassStatus'),list=document.getElementById('boardingPassList'),print=document.getElementById('printBoardingPass');
 if(!status||!list)return;
 const esc=value=>escapeHtml(value==null?'':String(value));
 const fmt=value=>{if(!value)return '—';const d=new Date(value);return Number.isNaN(d.getTime())?'—':d.toLocaleString([], {dateStyle:'medium',timeStyle:'short'});};
 async function load(){
  const ref=new URLSearchParams(window.location.search).get('booking');
  if(!ref){status.textContent='Choose a confirmed paid booking from My Bookings to view its boarding pass.';return;}
  try{
   if(!state.accessToken)await refreshAccessToken();
   if(!state.accessToken){status.textContent='Please sign in to view your boarding pass.';return;}
   const data=await api('/api/bookings/'+encodeURIComponent(ref)+'/boarding-passes');
   const passes=Array.isArray(data.boarding_passes)?data.boarding_passes:[];
   if(!passes.length){status.textContent='No active boarding pass is available for this booking.';return;}
   status.textContent='Demo boarding pass issued for booking '+esc(data.booking_reference)+'.';
   list.innerHTML=passes.map(p=>'<article class="boarding-pass-card"><div class="boarding-pass-top"><div class="boarding-pass-brand"><span class="boarding-pass-mark">✈</span><div><strong>'+esc(p.carrier_name)+'</strong><small>ELECTRONIC BOARDING PASS · DEMO</small></div></div><span class="boarding-pass-state">CONFIRMED</span></div>'+
    '<div class="boarding-pass-route"><div><span>FROM</span><strong>'+esc(p.departure_airport)+'</strong><small>'+esc(fmt(p.scheduled_departure))+'</small></div><div class="boarding-pass-route-arrow">→</div><div><span>TO</span><strong>'+esc(p.arrival_airport)+'</strong><small>'+esc(fmt(p.scheduled_arrival))+'</small></div></div>'+
    '<div class="boarding-pass-details"><div><span>Passenger</span><strong>'+esc((p.first_name||'')+' '+(p.last_name||''))+'</strong></div><div><span>Flight name</span><strong>'+esc(p.flight_name)+'</strong></div><div><span>Flight number</span><strong>'+esc(p.flight_number)+'</strong></div><div><span>Seat / Class</span><strong>'+esc(p.seat_number)+' / '+esc(p.fare_class)+'</strong></div><div><span>Booking reference</span><strong>'+esc(data.booking_reference)+'</strong></div><div><span>Aircraft</span><strong>'+esc(p.model_name||'—')+'</strong></div></div>'+
    '<div class="boarding-pass-bottom"><div class="boarding-pass-qr"><img src="'+esc(p.qr_data_uri)+'" alt="QR code for demo boarding pass verification"><small>Scan to verify demo pass</small></div><div class="boarding-pass-qr-note"><strong>Ticket verified</strong><p>Payment and active ticket were checked by SkyReserve. QR contains a signed demo verification token, not your passport or visa information.</p><small>Issued '+esc(fmt(p.issued_at))+'</small></div></div></article>').join('');
   print.disabled=false;
  }catch(error){status.textContent=error.message||'Unable to load boarding pass.';}
 }
 print?.addEventListener('click',()=>window.print());
 load();
})();
