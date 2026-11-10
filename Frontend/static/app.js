/* SkyReserve frontend — integrated with airline_backend_v2.
 *
 * All API calls are same-origin (Flask serves both the UI and /api/*), so no
 * API base URL or CORS configuration is needed. Authentication:
 *   - the access token is kept in memory only (never localStorage)
 *   - the refresh token lives in an HttpOnly cookie
 *   - /api/auth/refresh is called with the airline_csrf cookie value in the
 *     X-CSRF-Token header, exactly as the backend requires
 */

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

const state = {
  flight: null, seats: [], selected: null,
  traveler: null, booking: null, user: null,
  accessToken: null, tokenExpiresAt: null, refreshInFlight: null,
  discountOffer: null, discountApplied: false,
};

const money = v => `$${Number(v || 0).toFixed(2)}`;
const dateTime = v => v ? new Date(v).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '—';
const toast = (msg, error = false) => {
  const el = $('#toast'); el.textContent = msg; el.className = `toast show${error ? ' error' : ''}`;
  setTimeout(() => el.classList.remove('show'), 3200);
};
function escapeHtml(v) { return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' }[c])); }
function scrollTo(id) { document.querySelector(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }

/* ----------------------------- API layer ----------------------------- */

async function api(url, options = {}, { auth = true, retry = true } = {}) {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
  if (auth && state.accessToken) headers['Authorization'] = `Bearer ${state.accessToken}`;
  const res = await fetch(url, { credentials: 'same-origin', headers, ...options });
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON error page */ }
  if (res.status === 401 && auth && state.accessToken && retry && url !== '/api/auth/refresh') {
    const refreshed = await refreshAccessToken();
    if (refreshed) return api(url, options, { auth, retry: false });
  }
  if (!res.ok) throw new Error(data?.error || `Request failed (${res.status})`);
  return data;
}

async function refreshAccessToken() {
  if (!state.refreshInFlight) {
    state.refreshInFlight = (async () => {
      try {
        const csrf = document.cookie.split('; ').find(c => c.startsWith('airline_csrf='))?.split('=')[1] || '';
        const res = await fetch('/api/auth/refresh', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': decodeURIComponent(csrf) },
        });
        if (!res.ok) { signOutLocal(); return false; }
        const data = await res.json();
        state.accessToken = data.access_token;
        state.tokenExpiresAt = data.expires_at;
        scheduleTokenRefresh();
        return true;
      } catch { signOutLocal(); return false; } finally { state.refreshInFlight = null; }
    })();
  }
  return state.refreshInFlight;
}

function scheduleTokenRefresh() {
  if (!state.tokenExpiresAt) return;
  const ms = new Date(state.tokenExpiresAt).getTime() - Date.now() - 60000;
  if (ms > 3000) setTimeout(() => { refreshAccessToken(); }, ms);
}

function signOutLocal() {
  state.accessToken = null; state.tokenExpiresAt = null; state.user = null;
  renderAuthArea();
}

/* ------------------------------ Auth UI ------------------------------ */

function renderAuthArea() {
  const area = $('#authArea');
  if (state.user) {
    area.innerHTML = `
      <div class="auth-chip"><b>${escapeHtml(state.user.username)}</b><span class="role-badge">${escapeHtml(state.user.role)}</span></div>
      <button class="ghost-btn danger" id="logoutBtn" type="button">Sign out</button>`;
    $('#logoutBtn').addEventListener('click', async () => {
      // Send the Authorization header so the backend revokes the whole token
      // family server-side (the cookie-only path requires a CSRF header).
      try { await api('/api/auth/logout', { method: 'POST' }); } catch { /* clear locally anyway */ }
      signOutLocal(); toast('Signed out.');
    });
  } else {
    area.innerHTML = `<button class="nav-cta" id="openAuth" type="button">Sign in</button>`;
    $('#openAuth').addEventListener('click', () => openModal('authModal'));
  }
}

function openModal(id) {
  $('#' + id).classList.add('open');
  $('#' + id).setAttribute('aria-hidden', 'false');
}
function closeModal(id) {
  $('#' + id).classList.remove('open');
  $('#' + id).setAttribute('aria-hidden', 'true');
}
$$('[data-close]').forEach(b => b.addEventListener('click', () => closeModal(b.dataset.close)));
$$('.modal-backdrop').forEach(m => m.addEventListener('click', e => { if (e.target === m) closeModal(m.id); }));

$$('#authTabs button').forEach(b => b.addEventListener('click', () => switchAuthPane(b.dataset.pane)));
function switchAuthPane(pane) {
  $$('#authTabs button').forEach(b => b.classList.toggle('active', b.dataset.pane === pane));
  $$('.auth-pane').forEach(p => p.classList.toggle('active', p.id === 'pane-' + pane));
}

/* --------------------------- Auth endpoints --------------------------- */

$('#loginForm').addEventListener('submit', async e => {
  e.preventDefault();
  const btn = e.target.querySelector('button');
  btn.disabled = true;
  try {
    const data = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ identifier: $('#loginIdentifier').value.trim().toLowerCase(), password: $('#loginPassword').value }),
    }, { auth: false });
    state.accessToken = data.access_token;
    state.tokenExpiresAt = data.expires_at;
    state.user = data.user;
    scheduleTokenRefresh();
    renderAuthArea();
    closeModal('authModal');
    toast(`Welcome back, ${data.user.username}.`);
    await loadMyBookings();
    await maybeLoadAdmin();
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; }
});

$('#registerForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ username: $('#regUsername').value.trim(), email: $('#regEmail').value.trim(), password: $('#regPassword').value }),
    }, { auth: false });
    toast('Account created. Check the API terminal for the verification code.');
    $('#verifyEmail').value = $('#regEmail').value.trim();
    switchAuthPane('verify');
  } catch (err) { toast(err.message, true); }
});

$('#verifyForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/auth/verify-email', {
      method: 'POST',
      body: JSON.stringify({ email: $('#verifyEmail').value.trim(), code: $('#verifyCode').value.trim() }),
    }, { auth: false });
    toast('Email verified. You can now sign in.');
    switchAuthPane('login');
    $('#loginIdentifier').value = $('#verifyEmail').value.trim();
  } catch (err) { toast(err.message, true); }
});

$('#resendCode').addEventListener('click', async () => {
  try {
    await api('/api/auth/resend-verification', { method: 'POST', body: JSON.stringify({ email: $('#verifyEmail').value.trim() }) }, { auth: false });
    toast('If verification is needed, a new code was printed to the API terminal.');
  } catch (err) { toast(err.message, true); }
});

$('#forgotForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/auth/password-reset/request', { method: 'POST', body: JSON.stringify({ email: $('#resetEmail').value.trim() }) }, { auth: false });
    toast('If that account exists, a reset token was printed to the API terminal.');
  } catch (err) { toast(err.message, true); }
});

$('#resetConfirmForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/auth/password-reset/confirm', {
      method: 'POST',
      body: JSON.stringify({ token: $('#resetToken').value.trim(), new_password: $('#resetNewPassword').value }),
    }, { auth: false });
    toast('Password changed. Sign in with your new password.');
    switchAuthPane('login');
  } catch (err) { toast(err.message, true); }
});

/* --------------------------- Flight search --------------------------- */

document.querySelectorAll('[data-scroll]').forEach(b => b.addEventListener('click', () => scrollTo(b.dataset.scroll)));

$('#swapAirports').addEventListener('click', () => {
  const a = $('#fromAirport'), b = $('#toAirport');
  [a.value, b.value] = [b.value, a.value];
});

$('#searchForm').addEventListener('submit', async e => {
  e.preventDefault();
  const from = $('#fromAirport').value, to = $('#toAirport').value, date = $('#flightDate').value;
  if (from === to) { toast('Departure and arrival airports must be different.', true); return; }
  const params = new URLSearchParams({ from, to });
  if (date) params.set('date', date);
  $('#flightResults').innerHTML = '<div class="empty-state"><div class="empty-icon">✈</div><h3>Searching...</h3><p>Checking scheduled inventory.</p></div>';
  try {
    const flights = await api(`/api/flights/search?${params}`, {}, { auth: false });
    renderFlights(flights);
    scrollTo('#resultsSection');
  } catch (err) {
    $('#flightResults').innerHTML = `<div class="empty-state"><h3>Could not load flights</h3><p>${escapeHtml(err.message)}</p></div>`;
    toast(err.message, true);
  }
});

function renderFlights(flights) {
  $('#resultCount').textContent = `${flights.length} flight${flights.length === 1 ? '' : 's'}`;
  if (!flights.length) {
    $('#flightResults').className = 'flight-list empty-state';
    $('#flightResults').innerHTML = '<div class="empty-icon">⌁</div><h3>No scheduled flights</h3><p>Try another route or date.</p>';
    return;
  }
  $('#flightResults').className = 'flight-list';
  $('#flightResults').innerHTML = flights.map(f => `
    <article class="flight-card glass">
      <div><div class="flight-no">${escapeHtml(f.flight_number)}</div><span class="status">${escapeHtml(f.status)}</span></div>
      <div class="route">
        <div class="airport"><b>${escapeHtml(f.departure_airport)}</b><small>${escapeHtml(f.origin_city)}</small></div>
        <div class="route-line"></div>
        <div class="airport"><b>${escapeHtml(f.arrival_airport)}</b><small>${escapeHtml(f.destination_city)}</small></div>
      </div>
      <div class="flight-meta"><span>${dateTime(f.scheduled_departure)}</span><span>${escapeHtml(f.model_name)} • ${f.seats_left} seats left</span></div>
      <div><div class="price">${money(f.base_price)} <small>from</small></div><button class="book-btn" data-flight="${encodeURIComponent(JSON.stringify(f))}">Select →</button></div>
    </article>`).join('');
  $$('.book-btn').forEach(btn => btn.addEventListener('click', () => openBooking(JSON.parse(decodeURIComponent(btn.dataset.flight)))));
}

/* ------------------------- Booking workflow ------------------------- */

async function openBooking(f) {
  if (!state.user) {
    toast('Please sign in to book a seat.', true);
    openModal('authModal');
    return;
  }
  state.flight = f; state.seats = []; state.selected = null; state.booking = null;
  clearDiscountOffer();
  $('#modalFlightTitle').textContent = `${f.flight_number} • ${f.origin_city} → ${f.destination_city}`;
  $('#modalFlightMeta').textContent = `${dateTime(f.scheduled_departure)} → ${dateTime(f.scheduled_arrival)} • ${f.model_name}`;
  $('#selectedSeat').textContent = '—'; $('#selectedFare').textContent = money(0);
  $('#paymentPanel').classList.add('hidden'); $('#bookingSuccess').textContent = '';
  $('#bookingModal').classList.add('open'); $('#bookingModal').setAttribute('aria-hidden', 'false');
  $('#seatGrid').innerHTML = '<p style="color:#777;font-size:12px">Loading seats…</p>';
  try {
    state.seats = await api(`/api/flights/${f.flight_id}/seats`, {}, { auth: false });
    renderSeats();
    await loadTravelers();
  } catch (err) {
    $('#seatGrid').innerHTML = `<p style="color:#ff9a9a;font-size:12px">${escapeHtml(err.message)}</p>`;
    toast(err.message, true);
  }
}

function renderSeats() {
  $('#seatGrid').innerHTML = state.seats.map(s => `
    <button class="seat ${s.seat_class}" data-seat="${s.seat_id}" title="${s.seat_class} • ${money(s.price)}">${escapeHtml(s.seat_number)}</button>
  `).join('');
  $$('.seat').forEach(btn => btn.addEventListener('click', () => {
    const seat = state.seats.find(s => String(s.seat_id) === btn.dataset.seat);
    clearDiscountOffer();
    state.selected = seat;
    $$('.seat').forEach(x => x.classList.remove('selected'));
    btn.classList.add('selected');
    $('#selectedSeat').textContent = `${seat.seat_number} • ${seat.seat_class}`;
    $('#selectedFare').textContent = money(seat.price);
  }));
}


function clearDiscountOffer() {
  state.discountOffer = null;
  state.discountApplied = false;

  const panel = $('#discountOfferPanel');
  if (panel) panel.classList.add('hidden');

  const requestBtn = $('#requestDiscountBtn');
  if (requestBtn) {
    requestBtn.disabled = false;
    requestBtn.textContent = 'Get AI discount offer';
  }

  const applyBtn = $('#applyDiscountBtn');
  if (applyBtn) {
    applyBtn.disabled = false;
    applyBtn.textContent = 'Apply offer';
  }
}

async function requestDiscountOffer() {
  if (!state.user) {
    toast('Please sign in first.', true);
    openModal('authModal');
    return;
  }

  if (!state.flight || !state.selected) {
    toast('Please choose a seat first.', true);
    return;
  }

  const requestBtn = $('#requestDiscountBtn');
  requestBtn.disabled = true;
  requestBtn.textContent = 'Getting offer?';

  try {
    const offer = await api('/api/discounts/recommendation', {
      method: 'POST',
      body: JSON.stringify({
        flight_id: state.flight.flight_id,
        seat_class: state.selected.seat_class,
      }),
    });

    state.discountOffer = offer;
    state.discountApplied = false;

    $('#discountOfferTitle').textContent =
      `Your AI discount offer: ${Number(offer.discount_percent)}% off`;

    $('#discountOfferMessage').textContent =
      offer.recommendation || 'Review the discounted fare and apply the offer if you want to use it.';

    $('#discountOriginalFare').textContent = money(offer.original_fare);
    $('#discountedFare').textContent = money(offer.offered_fare);
    $('#discountOfferExpiry').textContent =
      `Offer expires: ${dateTime(offer.expires_at)}`;

    $('#applyDiscountBtn').disabled = false;
    $('#applyDiscountBtn').textContent = 'Apply offer';
    $('#discountOfferPanel').classList.remove('hidden');

    toast('AI discount offer received.');
  } catch (err) {
    toast(err.message, true);
  } finally {
    requestBtn.disabled = false;
    requestBtn.textContent = 'Get AI discount offer';
  }
}

$('#requestDiscountBtn').addEventListener('click', requestDiscountOffer);

$('#applyDiscountBtn').addEventListener('click', () => {
  const offer = state.discountOffer;

  if (!offer) {
    toast('Please request a discount offer first.', true);
    return;
  }

  if (!offer.expires_at || new Date(offer.expires_at) <= new Date()) {
    clearDiscountOffer();
    toast('This offer has expired. Please request a new one.', true);
    return;
  }

  state.discountApplied = true;
  $('#discountOfferTitle').textContent =
    `AI discount selected: ${Number(offer.discount_percent)}% off`;
  $('#discountOfferMessage').textContent =
    'Offer selected. The server will verify it when you create your booking.';
  $('#applyDiscountBtn').disabled = true;
  $('#applyDiscountBtn').textContent = 'Offer applied';

  toast('Discount selected for your booking.');
});

$('#declineDiscountBtn').addEventListener('click', () => {
  clearDiscountOffer();
  toast('Discount offer declined.');
});

async function loadTravelers() {
  try {
    const travelers = await api('/api/passengers/me');
    const sel = $('#travelerSelect');
    const existing = state.traveler ? String(state.traveler.passenger_id) : '';
    sel.innerHTML = '<option value="">— Create a new traveler —</option>' +
      travelers.map(t => `<option value="${t.passenger_id}" data-t='${encodeURIComponent(JSON.stringify(t))}'>${escapeHtml(t.first_name)} ${escapeHtml(t.last_name)} — ${escapeHtml(t.passport_no)}</option>`).join('');
    if (existing && travelers.some(t => String(t.passenger_id) === existing)) {
      sel.value = existing;
      fillFormFromTraveler(state.traveler);
    }
  } catch { /* not signed in or endpoint unavailable */ }
}

function fillFormFromTraveler(t) {
  $('#firstName').value = t.first_name || '';
  $('#lastName').value = t.last_name || '';
  $('#email').value = t.email || '';
  $('#phone').value = t.phone || '';
  $('#passport').value = t.passport_no || '';
  $('#dob').value = t.date_of_birth || '';
}

$('#travelerSelect').addEventListener('change', e => {
  const opt = e.target.selectedOptions[0];
  if (!opt || !opt.dataset.t) { state.traveler = null; return; }
  state.traveler = JSON.parse(decodeURIComponent(opt.dataset.t));
  fillFormFromTraveler(state.traveler);
});

$('#passengerForm').addEventListener('submit', async e => {
  e.preventDefault();
  if (!state.selected) { toast('Please choose a seat first.', true); return; }
  if (!state.user) { toast('Please sign in first.', true); return; }
  const btn = $('#bookButton'); btn.disabled = true; btn.innerHTML = '<span>Creating booking…</span><span></span>';
  try {
    let passengerId;
    if (state.traveler) {
      passengerId = state.traveler.passenger_id;
    } else {
      const p = await api('/api/passengers', {
        method: `POST`,
        body: JSON.stringify({
          first_name: $('#firstName').value.trim(),
          last_name: $('#lastName').value.trim(),
          email: $('#email').value.trim(),
          phone: $('#phone').value.trim() || null,
          passport_no: $('#passport').value.trim(),
          date_of_birth: $('#dob').value,
        }),
      });
      state.traveler = p;
      passengerId = p.passenger_id;
    }
    const bookingPayload = {
      flight_id: state.flight.flight_id,
      passenger_id: passengerId,
      seat_id: state.selected.seat_id,
    };

    if (state.discountApplied && state.discountOffer) {
      bookingPayload.offer_id = state.discountOffer.offer_id;
    }

    const b = await api('/api/bookings', {
      method: 'POST',
      body: JSON.stringify(bookingPayload),
    });
    state.booking = b;
    $('#paymentAmount').textContent = money(b.total_amount);
    $('#paymentPanel').classList.remove('hidden');
    btn.textContent = 'Seat booked — continue to payment';
    btn.disabled = true;
    toast(`Booking ${b.booking_reference} created.`);
  } catch (err) {
    toast(err.message, true);
    btn.disabled = false; btn.innerHTML = '<span>Create booking</span><span>→</span>';
  }
});

$('#payButton').addEventListener('click', async () => {
  if (!state.booking) return;
  const btn = $('#payButton'); btn.disabled = true;
  try {
    const payment = await api(`/api/bookings/${encodeURIComponent(state.booking.booking_reference)}/payments/demo`, { method: 'POST' });
    $('#bookingSuccess').innerHTML = `Payment completed. <b>${money(payment.amount)}</b><br>Booking reference: <b>${escapeHtml(state.booking.booking_reference)}</b><br><small>${escapeHtml(payment.notice || '')}</small>`;
    toast('Payment recorded successfully.');
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; }
});

/* ------------------------- Manage bookings ------------------------- */

async function loadMyBookings() {
  try {
    const rows = await api('/api/bookings');
    $('#bookingsResult').innerHTML = rows.length
      ? rows.map(b => `
        <div class="booking-item">
          <div>
            <b>${escapeHtml(b.booking_reference)}</b><br>
            <small>${escapeHtml(b.flights || 'No active flights')} • ${b.ticket_count} ticket(s)</small>
          </div>
          <div>${money(b.total_amount)}<br><small>${escapeHtml(b.status)}</small></div>
        </div>`).join('')
      : '<p style="color:#666;font-size:12px">No bookings yet. Book your first flight above.</p>';
  } catch (err) {
    $('#bookingsResult').innerHTML = `<p style="color:#ff9a9a;font-size:12px">${escapeHtml(err.message)}</p>`;
  }
}

$('#loadBookings').addEventListener('click', async () => {
  if (!state.user) { toast('Sign in to load your bookings.', true); openModal('authModal'); return; }
  await loadMyBookings();
});

$('#cancelBooking').addEventListener('click', async () => {
  if (!state.user) { toast('Sign in first.', true); openModal('authModal'); return; }
  const ref = $('#cancelReference').value.trim();
  if (!ref) { toast('Enter a booking reference.', true); return; }
  try {
    const r = await api(`/api/bookings/${encodeURIComponent(ref)}/cancel`, { method: 'POST' });
    $('#cancelResult').innerHTML = `<p style="color:#9be4a5;font-size:12px">Booking <b>${escapeHtml(r.booking_reference)}</b> cancelled. Seats released.</p>`;
    toast('Booking cancelled.');
    await loadMyBookings();
  } catch (err) { toast(err.message, true); }
});

/* --------------------------- Admin section --------------------------- */

const ADMIN_AIRPORTS = [['KHI', 'Karachi'], ['JFK', 'New York'], ['DXB', 'Dubai'], ['LHR', 'London'], ['HKG', 'Hong Kong'], ['SIN', 'Singapore']];

async function maybeLoadAdmin() {
  if (!state.user || state.user.role !== 'admin') return;
  $('#adminGate').classList.add('hidden');
  $('#adminContent').classList.remove('hidden');
  $('#newDepAirport').innerHTML = ADMIN_AIRPORTS.map(([c, n]) => `<option value="${c}">${c} — ${n}</option>`).join('');
  $('#newArrAirport').innerHTML = ADMIN_AIRPORTS.map(([c, n]) => `<option value="${c}">${c} — ${n}</option>`).join('');
  await Promise.all([loadAdmin(), loadAirplanes()]);
}

async function loadAdmin() {
  try {
    const [occ, rev, audit] = await Promise.all([api('/api/admin/occupancy'), api('/api/admin/revenue'), api('/api/admin/audit?limit=50')]);
    const sold = occ.reduce((a, x) => a + Number(x.seats_sold || 0), 0);
    const avail = occ.reduce((a, x) => a + Number(x.seats_available || 0), 0);
    const revenue = occ.reduce((a, x) => a + Number(x.revenue || 0), 0);
    $('#metricFlights').textContent = occ.length;
    $('#metricSold').textContent = sold.toLocaleString();
    $('#metricAvailable').textContent = avail.toLocaleString();
    $('#metricRevenue').textContent = money(revenue);

    const transitions = { scheduled: ['delayed', 'boarding', 'cancelled'], delayed: ['scheduled', 'boarding', 'cancelled'], boarding: ['departed', 'cancelled'], departed: ['completed'], cancelled: [], completed: [] };
    $('#occupancyBody').innerHTML = occ.length ? occ.map(x => `
      <tr>
        <td><b>${escapeHtml(x.flight_number)}</b></td>
        <td>${escapeHtml(x.origin)} → ${escapeHtml(x.destination)}</td>
        <td>${dateTime(x.scheduled_departure)}</td>
        <td>${x.seats_sold}</td>
        <td>${x.seats_available}</td>
        <td><div style="display:flex;align-items:center;gap:7px"><div class="occupancy-bar"><i style="width:${Math.min(100, Number(x.occupancy_pct || 0))}%"></i></div>${x.occupancy_pct}%</div></td>
        <td>${money(x.revenue)}</td>
        <td><select class="status-select" data-id="${x.flight_id}" data-status="${escapeHtml(x.status)}">
            <option value="${escapeHtml(x.status)}">${escapeHtml(x.status)}</option>
            ${(transitions[x.status] || []).map(s => `<option value="${s}">${s}</option>`).join('')}
          </select></td>
        <td><button class="manifest-btn" data-id="${x.flight_id}">Manifest</button></td>
      </tr>`).join('') : '<tr><td colspan="9">No occupancy data.</td></tr>';

    $$('.status-select').forEach(sel => sel.addEventListener('change', async () => {
      try {
        await api(`/api/admin/flights/${sel.dataset.id}/status`, { method: 'PATCH', body: JSON.stringify({ status: sel.value }) });
        toast(`Flight status updated to ${sel.value}.`);
        await loadAdmin();
      } catch (err) { toast(err.message, true); sel.value = sel.dataset.status; }
    }));
    $$('.manifest-btn').forEach(b => b.addEventListener('click', () => loadManifest(b.dataset.id)));

    $('#revenueBody').innerHTML = rev.length ? rev.map(x => `<tr><td>${escapeHtml(String(x.day))}</td><td>${x.transactions}</td><td>${money(x.collected)}</td><td>${money(x.refunded)}</td></tr>`).join('') : '<tr><td colspan="4">No payment data.</td></tr>';
    $('#auditBody').innerHTML = audit.length ? audit.map(x => `<tr><td>${escapeHtml(x.table_name)}</td><td>${escapeHtml(x.operation)}</td><td>${escapeHtml(x.record_id)}</td><td>${dateTime(x.changed_at)}</td></tr>`).join('') : '<tr><td colspan="4">No audit events.</td></tr>';
  } catch (err) { toast(`Admin data: ${err.message}`, true); }
}

async function loadAirplanes() {
  try {
    const planes = await api('/api/admin/airplanes');
    $('#newAirplaneId').innerHTML = planes.map(p => `<option value="${p.airplane_id}">#${p.airplane_id} — ${escapeHtml(p.registration_no)} (${escapeHtml(p.model_name)}, ${p.seat_capacity} seats)</option>`).join('');
  } catch (err) { toast(`Airplanes: ${err.message}`, true); }
}

$('#scheduleForm').addEventListener('submit', async e => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=submit]');
  btn.disabled = true;
  try {
    const dep = $('#newDepTime').value ? new Date($('#newDepTime').value).toISOString() : '';
    const arr = $('#newArrTime').value ? new Date($('#newArrTime').value).toISOString() : '';
    const flight = await api('/api/admin/flights', {
      method: 'POST',
      body: JSON.stringify({
        flight_number: $('#newFlightNumber').value.trim(),
        airplane_id: Number($('#newAirplaneId').value),
        departure_airport: $('#newDepAirport').value,
        arrival_airport: $('#newArrAirport').value,
        scheduled_departure: dep,
        scheduled_arrival: arr,
        base_price: Number($('#newBasePrice').value),
      }),
    });
    $('#scheduleResult').innerHTML = `<p style="color:#9be4a5;font-size:12px">Flight <b>${escapeHtml(flight.flight_number)}</b> created (ID ${flight.flight_id}).</p>`;
    toast(`Flight ${flight.flight_number} scheduled.`);
    e.target.reset();
    await loadAdmin();
  } catch (err) { toast(err.message, true); $('#scheduleResult').innerHTML = `<p style="color:#ff9a9a;font-size:12px">${escapeHtml(err.message)}</p>`; } finally { btn.disabled = false; }
});

async function loadManifest(id) {
  try {
    const rows = await api(`/api/admin/flights/${id}/manifest`);
    $('#manifestBody').innerHTML = rows.length
      ? rows.map(x => `<tr><td>${escapeHtml(x.first_name)} ${escapeHtml(x.last_name)}</td><td>${escapeHtml(x.seat_number)}</td><td>${escapeHtml(x.fare_class)}</td><td>${escapeHtml(x.status)}</td><td>${escapeHtml(x.booking_reference)}</td></tr>`).join('')
      : '<tr><td colspan="5">No manifest records.</td></tr>';
    $('#manifestTitle').textContent = `Flight ${id}`;
    $('#manifestMeta').textContent = `${rows.length} passenger record(s)`;
    openModal('manifestModal');
  } catch (err) { toast(err.message, true); }
}

$('#refreshAdmin').addEventListener('click', () => { if (state.user?.role === 'admin') loadAdmin(); else toast('Sign in as an admin to load operations data.', true); });


/* AI DISCOUNT DASHBOARD HANDLER */

const aiDiscountForm = $('#aiDiscountForm');

aiDiscountForm.addEventListener('submit', async (event) => {
  event.preventDefault();

  if (state.user?.role !== 'admin') {
    toast('Sign in with an administrator account first.', true);
    return;
  }

  if (!aiDiscountForm.reportValidity()) return;

  const button = $('#aiDiscountSubmit');
  const message = $('#aiDiscountMessage');
  const results = $('#aiDiscountResults');
  const optionsBody = $('#aiDiscountOptionsBody');

  const payload = {
    previous_bookings: Number($('#aiPreviousBookings').value),
    searches_last_30_days: Number($('#aiSearchesLast30Days').value),
    days_before_departure: Number($('#aiDaysBeforeDeparture').value),
    base_fare: Number($('#aiBaseFare').value),
    route_popularity: Number($('#aiRoutePopularity').value),
    previous_offer_acceptance_rate: Number($('#aiOfferAcceptanceRate').value),
  };

  button.disabled = true;
  button.textContent = 'Calculating recommendation...';
  message.classList.remove('hidden');
  message.textContent = 'Requesting an estimate from the SkyReserve AI service...';
  results.classList.add('hidden');

  try {
    const data = await api('/api/admin/ai/discount-recommendation', {
      method: 'POST',
      body: JSON.stringify(payload),
    });

    if (!Array.isArray(data.options) || data.options.length === 0) {
      throw new Error('The AI service returned no discount options.');
    }

    const probability = Number(data.predicted_booking_probability);
    const discount = Number(data.recommended_discount_percent);
    const price = Number(data.recommended_ticket_price);
    const revenue = Number(data.expected_revenue);

    if (![probability, discount, price, revenue].every(Number.isFinite)) {
      throw new Error('The AI service returned an incomplete recommendation.');
    }

    $('#aiRecommendedDiscount').textContent = `${discount}%`;
    $('#aiRecommendedPrice').textContent = money(price);
    $('#aiBookingProbability').textContent =
      `${(probability * 100).toLocaleString(undefined, { maximumFractionDigits: 2 })}%`;
    $('#aiExpectedRevenue').textContent = money(revenue);

    optionsBody.innerHTML = data.options.map((option) => {
      const optionDiscount = Number(option.discount_percent);
      const optionPrice = Number(option.ticket_price);
      const optionProbability = Number(option.booking_probability);
      const optionRevenue = Number(option.expected_revenue);

      if (![optionDiscount, optionPrice, optionProbability, optionRevenue].every(Number.isFinite)) {
        throw new Error('The AI service returned an invalid discount option.');
      }

      return `<tr>
        <td>${optionDiscount}%</td>
        <td>${money(optionPrice)}</td>
        <td>${(optionProbability * 100).toLocaleString(undefined, { maximumFractionDigits: 2 })}%</td>
        <td>${money(optionRevenue)}</td>
      </tr>`;
    }).join('');

    message.textContent = 'Recommendation received successfully. These figures are model estimates.';
    results.classList.remove('hidden');
  } catch (error) {
    message.textContent = `Could not get a recommendation: ${error.message}`;
    optionsBody.replaceChildren();
    results.classList.add('hidden');
  } finally {
    button.disabled = false;
    button.textContent = 'Get AI recommendation';
  }
});
/* ------------------------------ Boot ------------------------------ */

(async function boot() {
  renderAuthArea();
  const refreshed = await refreshAccessToken();
  if (refreshed) {
    try {
      state.user = await api('/api/auth/me');
      renderAuthArea();
      await maybeLoadAdmin();
    } catch { /* session expired */ }
  }
})();

