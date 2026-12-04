/* SkyReserve frontend - integrated with airline_backend_v2.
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
  refreshTimer: null,
  signingOut: false,
  discountOffer: null, discountApplied: false,
};

const money = v => `$${Number(v || 0).toFixed(2)}`;
const dateTime = v => v ? new Date(v).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '-';
const toast = (msg, error = false) => {
  const el = $('#toast');

  if (!el) {
    console.log(msg);
    return;
  }

  el.textContent = msg;
  el.className = `toast show${error ? ' error' : ''}`;
  setTimeout(() => el.classList.remove('show'), 3200);
};
function escapeHtml(v) { return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' }[c])); }
function scrollTo(id) { document.querySelector(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }

/* ----------------------------- API layer ----------------------------- */

async function api(url, options = {}, { auth = true, retry = true } = {}) {
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const headers = { ...(isFormData ? {} : { 'Content-Type': 'application/json' }), ...(options.headers || {}) };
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
  if (state.signingOut) return false;
  if (!state.refreshInFlight) {
    state.refreshInFlight = (async () => {
      try {
        const csrf = document.cookie.split('; ').find(c => c.startsWith('airline_csrf='))?.split('=')[1] || '';
        const res = await fetch('/api/auth/refresh', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': decodeURIComponent(csrf) },
        });
        if (!res.ok) { if (!state.signingOut) signOutLocal(); return false; }
        const data = await res.json();
        if (state.signingOut) return false;
        state.accessToken = data.access_token;
        state.tokenExpiresAt = data.expires_at;
        scheduleTokenRefresh();
        return true;
      } catch { if (!state.signingOut) signOutLocal(); return false; } finally { state.refreshInFlight = null; }
    })();
  }
  return state.refreshInFlight;
}

const ADMIN_WELCOME_MESSAGES = [
  { title: "The boss has landed!", message: "Your airline awaits your command. Hopefully, nothing is on fire." },
  { title: "Welcome back, Captain!", message: "The flight deck is yours. Keep those flights flying smoothly." },
  { title: "Houston, we have an administrator!", message: "Your operations dashboard is ready for takeoff." },
  { title: "The control tower is calling!", message: "Time to make sure everything is running above cruising altitude." },
  { title: "Management has arrived!", message: "The spreadsheets have been warned. Let's get to work." },
  { title: "Your command center awaits!", message: "Every great flight needs someone keeping an eye on the details." },
  { title: "Back in the pilot's seat!", message: "The airline is ready. The coffee situation is entirely up to you." },
  { title: "All systems are standing by!", message: "Your dashboard is ready. May your error logs stay quiet today." },
  { title: "The skies are yours!", message: "Check operations, review bookings, and keep the airline on course." },
  { title: "Look who's running the show!", message: "Passengers are booking. Flights are moving. You have this under control." },
  { title: "Welcome to the flight deck!", message: "Your next administrative mission is cleared for takeoff." },
  { title: "The airline's guardian is back!", message: "Keep an eye on operations. Those flights have places to be." },
  { title: "Ready for another shift?", message: "Your dashboard is waiting. The coffee machine is not included." },
  { title: "Captain, your dashboard awaits!", message: "A smooth operation starts with a good look at the flight board." },
  { title: "The command center is yours!", message: "Make smart decisions, keep flights moving, and avoid turbulence." },
  { title: "A wild administrator appears!", message: "The operations dashboard is ready. Your next move, Captain?" },
  { title: "Welcome aboard, boss!", message: "Your airline is counting on you. No pressure. Just thousands of flight details." },
  { title: "The runway is clear!", message: "Your admin tools are ready. Let's keep this airline running on schedule." },
  { title: "Another day, another departure!", message: "Check the operations, keep things organized, and enjoy the view." },
  { title: "The legend returns!", message: "Your dashboard missed you. It has been behaving itself. Mostly." }
];

const ADMIN_WELCOME_CURRENT_KEY = "skyreserve_admin_welcome_current";
const ADMIN_WELCOME_LAST_KEY = "skyreserve_admin_welcome_last";

function chooseAdminWelcomeMessage() {
  if (!state.user || state.user.role !== "admin") {
    clearAdminWelcomeMessage();
    return;
  }

  let previous = -1;
  try {
    const savedPrevious = localStorage.getItem(ADMIN_WELCOME_LAST_KEY);
    previous = savedPrevious === null ? -1 : Number(savedPrevious);
  } catch {}

  let next = Math.floor(Math.random() * ADMIN_WELCOME_MESSAGES.length);
  if (next === previous && ADMIN_WELCOME_MESSAGES.length > 1) {
    next = (next + 1 + Math.floor(Math.random() * (ADMIN_WELCOME_MESSAGES.length - 1))) % ADMIN_WELCOME_MESSAGES.length;
  }

  try {
    localStorage.setItem(ADMIN_WELCOME_CURRENT_KEY, String(next));
    localStorage.setItem(ADMIN_WELCOME_LAST_KEY, String(next));
  } catch {}
}

function clearAdminWelcomeMessage() {
  try {
    localStorage.removeItem(ADMIN_WELCOME_CURRENT_KEY);
  } catch {}
}

function getAdminWelcomeMessage() {
  try {
    const saved = localStorage.getItem(ADMIN_WELCOME_CURRENT_KEY);
    const index = Number(saved);
    if (saved !== null && Number.isInteger(index) && index >= 0 && index < ADMIN_WELCOME_MESSAGES.length) {
      return ADMIN_WELCOME_MESSAGES[index];
    }
  } catch {}

  return ADMIN_WELCOME_MESSAGES[0];
}
function renderAdminBanner() {
  const banner = $('#adminWelcomeBanner');
  if (!banner) return;

  const isAdmin = Boolean(state.user && state.user.role === 'admin');
  banner.classList.toggle('hidden', !isAdmin);
  if (isAdmin) {
    const welcome = getAdminWelcomeMessage();
    const title = $('#adminWelcomeTitle');
    const message = $('#adminWelcomeMessage');
    if (title) title.textContent = welcome.title;
    if (message) message.textContent = welcome.message;
  }
}

function scheduleTokenRefresh() {
  if (state.refreshTimer) {
    clearTimeout(state.refreshTimer);
    state.refreshTimer = null;
  }

  if (!state.tokenExpiresAt || state.signingOut) return;

  const ms = new Date(state.tokenExpiresAt).getTime() - Date.now() - 60000;

  if (ms > 3000) {
    state.refreshTimer = setTimeout(() => {
      state.refreshTimer = null;
      refreshAccessToken();
    }, ms);
  }
}

function signOutLocal() {
  if (state.refreshTimer) {
    clearTimeout(state.refreshTimer);
    state.refreshTimer = null;
  }

  state.accessToken = null;
  state.tokenExpiresAt = null;
  state.refreshInFlight = null;
  state.user = null;
  clearAdminWelcomeMessage();

  state.flight = null;
  state.seats = [];
  state.selected = null;
  state.traveler = null;
  state.booking = null;
  state.discountOffer = null;
  state.discountApplied = false;

  const adminContent = $('#adminContent');
  const adminGate = $('#adminGate');

  if (adminContent) {
    adminContent.replaceChildren();
    adminContent.classList.add('hidden');
  }

  if (adminGate) {
    adminGate.classList.remove('hidden');
  }

  renderAuthArea();
  renderAdminBanner();

  document.dispatchEvent(new CustomEvent('skyreserve:signed-out'));
}

/* ------------------------------ Auth UI ------------------------------ */

function handleUserSignOut() {
  if (state.signingOut) return;

  const token = state.accessToken;
  state.signingOut = true;

  // Revoke the server session without delaying local sign-out.
  if (token) {
    fetch('/api/auth/logout', {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        Authorization: `Bearer ${token}`
      }
    }).catch(() => {
      // Local sign-out still proceeds if the server is unavailable.
    });
  }

  signOutLocal();
  openModal('signOutModal');
}

function renderAuthArea() {
  const area = $('#authArea');
  if (!area) return;

  if (state.user) {
    area.innerHTML = `
      <div class="auth-chip">
        <b>${escapeHtml(state.user.username)}</b>
        <span class="role-badge">${escapeHtml(state.user.role)}</span>
      </div>
      <button class="ghost-btn danger" id="logoutBtn" type="button">Sign out</button>`;

    $('#logoutBtn')?.addEventListener('click', handleUserSignOut);
  } else {
    area.innerHTML = `
      <button class="nav-cta" id="openAuth" type="button">Sign in</button>`;

    $('#openAuth')?.addEventListener('click', () => openModal('authModal'));
  }
}

function openModal(id) {
  const modal = $('#' + id);
  if (!modal) return;

  modal.classList.add('open');
  modal.setAttribute('aria-hidden', 'false');
}

function closeModal(id) {
  const modal = $('#' + id);
  if (!modal) return;

  modal.classList.remove('open');
  modal.setAttribute('aria-hidden', 'true');
}
$$('[data-close]').forEach(b => b.addEventListener('click', () => closeModal(b.dataset.close)));
$$('.modal-backdrop').forEach(m => m.addEventListener('click', e => { if (e.target === m && !m.hasAttribute('data-no-backdrop-close')) closeModal(m.id); }));
$('#returnHomeAfterSignOut')?.addEventListener('click', () => { window.location.assign('/'); });


document.addEventListener('click', event => {
  const toggle = event.target.closest('[data-password-toggle]');
  if (!toggle) return;

  const input = document.getElementById(toggle.dataset.passwordToggle);
  if (!input) return;

  const showPassword = input.type === 'password';
  input.type = showPassword ? 'text' : 'password';

  toggle.textContent = showPassword ? 'Hide' : 'Show';
  toggle.setAttribute('aria-label', showPassword ? 'Hide password' : 'Show password');
  toggle.setAttribute('aria-pressed', String(showPassword));
  toggle.title = showPassword ? 'Hide password' : 'Show password';
});

$$('#authTabs button').forEach(b => b.addEventListener('click', () => switchAuthPane(b.dataset.pane)));
function switchAuthPane(pane) {
  $$('#authTabs button').forEach(b => b.classList.toggle('active', b.dataset.pane === pane));
  $$('.auth-pane').forEach(p => p.classList.toggle('active', p.id === 'pane-' + pane));
}

/* --------------------------- Auth endpoints --------------------------- */

$('#loginForm')?.addEventListener('submit', async e => {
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
    state.signingOut = false;
    state.user = data.user;
    chooseAdminWelcomeMessage();
    document.dispatchEvent(new CustomEvent('skyreserve:signed-in', {
      detail: { user: data.user }
    }));
    scheduleTokenRefresh();
    renderAuthArea();
    renderAdminBanner();
    closeModal('authModal');
    toast(`Welcome back, ${data.user.username}.`);
    await loadMyBookings();
    await maybeLoadAdmin();
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; }
});

$('#registerForm')?.addEventListener('submit', async e => {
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

$('#verifyForm')?.addEventListener('submit', async e => {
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

$('#resendCode')?.addEventListener('click', async () => {
  try {
    await api('/api/auth/resend-verification', { method: 'POST', body: JSON.stringify({ email: $('#verifyEmail').value.trim() }) }, { auth: false });
    toast('If verification is needed, a new code was printed to the API terminal.');
  } catch (err) { toast(err.message, true); }
});

$('#forgotForm')?.addEventListener('submit', async e => {
  e.preventDefault();
  try {
    await api('/api/auth/password-reset/request', { method: 'POST', body: JSON.stringify({ email: $('#resetEmail').value.trim() }) }, { auth: false });
    toast('If that account exists, a reset token was printed to the API terminal.');
  } catch (err) { toast(err.message, true); }
});

$('#resetConfirmForm')?.addEventListener('submit', async e => {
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

$('#swapAirports')?.addEventListener('click', () => {
  const a = $('#fromAirport'), b = $('#toAirport');
  [a.value, b.value] = [b.value, a.value];
});

$('#searchForm')?.addEventListener('submit', async e => {
  e.preventDefault();
  const from = $('#fromAirport').value, to = $('#toAirport').value, date = $('#flightDate').value;
  if (from === to) { toast('Departure and arrival airports must be different.', true); return; }
  const params = new URLSearchParams({ from, to });
  if (date) params.set('date', date);
  $('#flightResults').innerHTML = '<div class="empty-state"><div class="empty-icon">...</div><h3>Searching...</h3><p>Checking scheduled inventory.</p></div>';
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
    $('#flightResults').innerHTML = '<div class="empty-icon">!</div><h3>No scheduled flights</h3><p>Try another route or date.</p>';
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
      <div class="flight-meta"><span>${dateTime(f.scheduled_departure)}</span><span>${escapeHtml(f.model_name)} | ${f.seats_left} seats left</span></div>
      <div><div class="price">${money(f.base_price)} <small>from</small></div><button class="book-btn" data-flight="${encodeURIComponent(JSON.stringify(f))}">Select -></button></div>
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
  $('#modalFlightTitle').textContent = `${f.flight_number} | ${f.origin_city} | ${f.destination_city}`;
  $('#modalFlightMeta').textContent = `${dateTime(f.scheduled_departure)} | ${dateTime(f.scheduled_arrival)} | ${f.model_name}`;
  $('#selectedSeat').textContent = '-'; $('#selectedFare').textContent = money(0);
  $('#paymentPanel').classList.add('hidden'); $('#bookingSuccess').textContent = '';
  if ($('#visaDocument')) $('#visaDocument').value = '';
  if ($('#visaNotRequired')) $('#visaNotRequired').checked = false;
  if ($('#visaCheckResult')) $('#visaCheckResult').textContent = '';
  if ($('#payButton')) $('#payButton').disabled = false;
  if ($('#cancelCurrentBooking')) $('#cancelCurrentBooking').disabled = false;
  if ($('#recheckVisaButton')) { $('#recheckVisaButton').classList.add('hidden'); $('#recheckVisaButton').disabled = false; }
  $('#bookingModal').classList.add('open'); $('#bookingModal').setAttribute('aria-hidden', 'false');
  $('#seatGrid').innerHTML = '<p style="color:#777;font-size:12px">Loading seats...</p>';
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
    <button class="seat ${s.seat_class}" data-seat="${s.seat_id}" title="${s.seat_class} | ${money(s.price)}">${escapeHtml(s.seat_number)}</button>
  `).join('');
  $$('.seat').forEach(btn => btn.addEventListener('click', () => {
    const seat = state.seats.find(s => String(s.seat_id) === btn.dataset.seat);
    clearDiscountOffer();
    state.selected = seat;
    $$('.seat').forEach(x => x.classList.remove('selected'));
    btn.classList.add('selected');
    $('#selectedSeat').textContent = `${seat.seat_number} | ${seat.seat_class}`;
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

$('#requestDiscountBtn')?.addEventListener('click', requestDiscountOffer);

$('#applyDiscountBtn')?.addEventListener('click', () => {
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

$('#declineDiscountBtn')?.addEventListener('click', () => {
  clearDiscountOffer();
  toast('Discount offer declined.');
});

async function loadTravelers() {
  try {
    const travelers = await api('/api/passengers/me');
    const sel = $('#travelerSelect');
    const existing = state.traveler ? String(state.traveler.passenger_id) : '';
    sel.innerHTML = '<option value="">- Create a new traveler -</option>' +
      travelers.map(t => `<option value="${t.passenger_id}" data-t='${encodeURIComponent(JSON.stringify(t))}'>${escapeHtml(t.first_name)} ${escapeHtml(t.last_name)} | ${escapeHtml(t.passport_no)}</option>`).join('');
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

$('#travelerSelect')?.addEventListener('change', e => {
  const opt = e.target.selectedOptions[0];
  if (!opt || !opt.dataset.t) { state.traveler = null; return; }
  state.traveler = JSON.parse(decodeURIComponent(opt.dataset.t));
  fillFormFromTraveler(state.traveler);
});

$('#passengerForm')?.addEventListener('submit', async e => {
  e.preventDefault();
  if (!state.selected) { toast('Please choose a seat first.', true); return; }
  if (!state.user) { toast('Please sign in first.', true); return; }
  const btn = $('#bookButton'); btn.disabled = true; btn.innerHTML = '<span>Creating booking...</span><span></span>';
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
    $('#payButton').disabled = true;
    $('#visaCheckResult').textContent = 'Checking travel document...';
    const visaFile = $('#visaDocument')?.files?.[0];
    if (visaFile) {
      const formData = new FormData();
      formData.append('visa_document', visaFile);
      const check = await api(`/api/bookings/${encodeURIComponent(b.booking_reference)}/visa`, {
        method: 'POST', body: formData,
      });
      if (check.auto_cancelled) {
        state.booking = null;
        $('#payButton').disabled = true;
        $('#cancelCurrentBooking').disabled = true;
        $('#recheckVisaButton').classList.add('hidden');
        $('#visaCheckResult').textContent = 'Document check failed: ' + check.notes + ' Booking cancelled. Demo refund recorded: ' + money(check.demo_refund_amount) + '.';
        $('#bookingSuccess').textContent = 'No real payment was processed. If a demo payment had already been completed, the full demo amount is marked refunded.';
        toast('Visa check failed; booking cancelled.', true);
        btn.textContent = 'Booking cancelled';
        btn.disabled = true;
        return;
      }
      if (check.status !== 'valid') {
        $('#recheckVisaButton').classList.remove('hidden');
        $('#visaCheckResult').textContent = 'Manual review required: ' + check.notes + ' Payment is disabled. Upload a clearer fictional document and recheck, or cancel the booking.';
        toast('Visa document needs manual review.', true);
        btn.textContent = 'Booking created - review required';
        btn.disabled = true;
        return;
      }
      $('#recheckVisaButton').classList.add('hidden');
      $('#visaCheckResult').textContent = 'Demo visa check passed for ' + check.target_country + ' through ' + check.valid_until + '. This is not official immigration clearance.';
    } else if ($('#visaNotRequired')?.checked) {
      const declaration = await api(`/api/bookings/${encodeURIComponent(b.booking_reference)}/visa-declaration`, {
        method: 'POST', body: JSON.stringify({ visa_not_required: true }),
      });
      $('#visaCheckResult').textContent = 'Visa-not-required declaration recorded for this demo. Please verify actual entry rules independently.';
    } else {
      $('#visaCheckResult').textContent = 'No visa document was uploaded. This demo does not check visa requirements for this booking.';
    }
    $('#payButton').disabled = false;
    btn.textContent = 'Seat booked - continue to payment';
    btn.disabled = true;
    toast(`Booking ${b.booking_reference} created.`);
  } catch (err) {
    toast(err.message, true);
    if (state.booking) {
      if ($('#visaDocument')?.files?.[0]) $('#recheckVisaButton').classList.remove('hidden');
      $('#visaCheckResult').textContent = 'Booking created, but the document check could not finish: ' + (err.message || 'unknown error') + '. Payment remains disabled; choose a file and recheck, or cancel the booking.';
      btn.textContent = 'Booking created - check required';
      btn.disabled = true;
      return;
    }
    btn.disabled = false; btn.innerHTML = '<span>Create booking</span><span>-></span>';
  }
});

$('#payButton')?.addEventListener('click', async () => {
  if (!state.booking) return;
  const btn = $('#payButton'); btn.disabled = true;
  try {
    const payment = await api(`/api/bookings/${encodeURIComponent(state.booking.booking_reference)}/payments/demo`, { method: 'POST' });
    const reference = state.booking.booking_reference;
    $('#bookingSuccess').innerHTML = `Payment completed. <b>${money(payment.amount)}</b><br>Booking reference: <b>${escapeHtml(reference)}</b><br><small>${escapeHtml(payment.notice || '')}</small><br><a class="primary-btn boarding-pass-link" href="/customer/boarding-pass?booking=${encodeURIComponent(reference)}">View e-Boarding Pass</a>`;
    $('#cancelCurrentBooking').disabled = true;
    toast('Payment recorded and demo boarding pass issued.');
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; }
});

$('#recheckVisaButton')?.addEventListener('click', async () => {
  if (!state.booking) return;
  const file = $('#visaDocument')?.files?.[0];
  if (!file) { $('#visaCheckResult').textContent = 'Choose a clearer fictional visa PDF or image first.'; return; }
  const button = $('#recheckVisaButton'); button.disabled = true; $('#payButton').disabled = true;
  try {
    const formData = new FormData(); formData.append('visa_document', file);
    const check = await api(`/api/bookings/${encodeURIComponent(state.booking.booking_reference)}/visa`, { method: 'POST', body: formData });
    if (check.auto_cancelled) {
      state.booking = null; $('#payButton').disabled = true; $('#cancelCurrentBooking').disabled = true;
      button.classList.add('hidden');
      $('#visaCheckResult').textContent = 'Document check failed: ' + check.notes + '. Booking cancelled; demo refund recorded: ' + money(check.demo_refund_amount) + '.';
      return;
    }
    if (check.status === 'valid') {
      $('#payButton').disabled = false; button.classList.add('hidden');
      $('#visaCheckResult').textContent = 'Demo visa check passed for ' + check.target_country + ' through ' + check.valid_until + '. This is not official immigration clearance.';
    } else {
      $('#payButton').disabled = true; button.classList.remove('hidden');
      $('#visaCheckResult').textContent = 'Still needs review: ' + check.notes + ' Upload a clearer fictional document or cancel the booking.';
    }
  } catch (error) {
    $('#payButton').disabled = true; button.classList.remove('hidden');
    $('#visaCheckResult').textContent = 'Could not recheck the document: ' + (error.message || 'unknown error') + '.';
  } finally { button.disabled = false; }
});

$('#cancelCurrentBooking')?.addEventListener('click', async () => {
  if (!state.booking) return;
  const button = $('#cancelCurrentBooking');
  button.disabled = true;
  try {
    const reference = state.booking.booking_reference;
    await api(`/api/bookings/${encodeURIComponent(reference)}/cancel`, { method: 'POST' });
    state.booking = null;
    $('#paymentPanel').classList.add('hidden');
    $('#bookingSuccess').textContent = 'Booking cancelled. Any completed demo payment is marked refunded in the demo ledger.';
    $('#bookButton').disabled = false;
    $('#bookButton').innerHTML = '<span>Create booking</span><span>→</span>';
    toast('Booking cancelled.');
  } catch (error) {
    toast(error.message || 'Could not cancel this booking.', true);
    button.disabled = false;
  }
});

/* ------------------------- Manage bookings ------------------------- */

async function loadMyBookings() {
  const bookingsResult = $('#bookingsResult');
  if (!bookingsResult) return;

  try {
    const rows = await api('/api/bookings');
    bookingsResult.innerHTML = rows.length
      ? rows.map(b => `
        <div class="booking-item">
          <div>
            <b>${escapeHtml(b.booking_reference)}</b><br>
            <small>${escapeHtml(b.flights || 'No active flights')} | ${b.ticket_count} ticket(s)</small>
          </div>
          <div>${money(b.total_amount)}<br><small>${escapeHtml(b.status)}</small></div>
        </div>`).join('')
      : '<p style="color:#666;font-size:12px">No bookings yet. Book your first flight above.</p>';
  } catch (err) {
    bookingsResult.innerHTML = `<p style="color:#ff9a9a;font-size:12px">${escapeHtml(err.message)}</p>`;
  }
}

$('#loadBookings')?.addEventListener('click', async () => {
  if (!state.user) { toast('Sign in to load your bookings.', true); openModal('authModal'); return; }
  await loadMyBookings();
});

$('#cancelBooking')?.addEventListener('click', async () => {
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

  const adminGate = $('#adminGate');
  const adminContent = $('#adminContent');

  if (!adminGate || !adminContent) return;

  adminGate.classList.add('hidden');
  $('#adminContent').classList.remove('hidden');
  $('#newDepAirport').innerHTML = ADMIN_AIRPORTS.map(([c, n]) => `<option value="${c}">${c} - ${n}</option>`).join('');
  $('#newArrAirport').innerHTML = ADMIN_AIRPORTS.map(([c, n]) => `<option value="${c}">${c} - ${n}</option>`).join('');
  await Promise.allSettled([loadAdmin(), loadAirplanes()]);
  await Promise.allSettled([loadAdminSupport(), loadAdminMessages(), loadAdminNotifications()]);
  await Promise.allSettled([loadUserDirectory(), loadAdministratorDirectory()]);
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
        <td data-label="Flight"><b>${escapeHtml(x.flight_number)}</b></td>
        <td data-label="Route">${escapeHtml(x.origin)} -> ${escapeHtml(x.destination)}</td>
        <td data-label="Departure">${dateTime(x.scheduled_departure)}</td>
        <td data-label="Sold">${x.seats_sold}</td>
        <td data-label="Available">${x.seats_available}</td>
        <td data-label="Occupancy"><div style="display:flex;align-items:center;gap:7px"><div class="occupancy-bar"><i style="width:${Math.min(100, Number(x.occupancy_pct || 0))}%"></i></div>${x.occupancy_pct}%</div></td>
        <td data-label="Revenue">${money(x.revenue)}</td>
        <td data-label="Status"><select class="status-select" data-id="${x.flight_id}" data-status="${escapeHtml(x.status)}">
            <option value="${escapeHtml(x.status)}">${escapeHtml(x.status)}</option>
            ${(transitions[x.status] || []).map(s => `<option value="${s}">${s}</option>`).join('')}
          </select></td>
        <td data-label="Action"><button class="manifest-btn" data-id="${x.flight_id}">Manifest</button></td>
      </tr>`).join('') : '<tr><td colspan="9">No occupancy data.</td></tr>';
    filterOccupancyFlights();

    $$('.status-select').forEach(sel => sel.addEventListener('change', async () => {
      const payload = { status: sel.value };
      if (sel.value === 'delayed') {
        const entered = window.prompt('Estimated delay in minutes (15–1440):', '60');
        if (entered === null) { sel.value = sel.dataset.status; return; }
        const minutes = Number(entered);
        if (!Number.isInteger(minutes) || minutes < 15 || minutes > 1440) {
          toast('Enter a whole number from 15 to 1440 minutes.', true);
          sel.value = sel.dataset.status;
          return;
        }
        payload.estimated_delay_minutes = minutes;
      }
      try {
        const result = await api(`/api/admin/flights/${sel.dataset.id}/status`, { method: 'PATCH', body: JSON.stringify(payload) });
        toast(result.disruption_id ? `Flight status updated. Recovery incident #${result.disruption_id} created.` : `Flight status updated to ${sel.value}.`);
        await loadAdmin();
      } catch (err) { toast(err.message, true); sel.value = sel.dataset.status; }
    }));
    $$('.manifest-btn').forEach(b => b.addEventListener('click', () => loadManifest(b.dataset.id)));

    $('#revenueBody').innerHTML = rev.length ? rev.map(x => `<tr data-revenue-day="${escapeHtml(String(x.day).slice(0, 10))}"><td data-label="Day">${escapeHtml(String(x.day))}</td><td data-label="Transactions">${x.transactions}</td><td data-label="Collected">${money(x.collected)}</td><td data-label="Refunded">${money(x.refunded)}</td></tr>`).join('') : '<tr><td colspan="4">No payment data.</td></tr>';
        filterRevenueByDate();
    $('#auditBody').innerHTML = audit.length ? audit.map(x => `<tr data-changed-at="${escapeHtml(String(x.changed_at || ''))}"><td data-label="Table">${escapeHtml(x.table_name)}</td><td data-label="Operation">${escapeHtml(x.operation)}</td><td data-label="Record">${escapeHtml(x.record_id)}</td><td data-label="Changed">${dateTime(x.changed_at)}</td></tr>`).join('') : '<tr><td colspan="4">No audit events.</td></tr>';
    filterAuditByDate();
  } catch (err) { toast(`Admin data: ${err.message}`, true); }
}

async function loadAirplanes() {
  try {
    const planes = await api('/api/admin/airplanes');
    $('#newAirplaneId').innerHTML = planes.map(p => `<option value="${p.airplane_id}">#${p.airplane_id} - ${escapeHtml(p.registration_no)} (${escapeHtml(p.model_name)}, ${p.seat_capacity} seats)</option>`).join('');
  } catch (err) { toast(`Airplanes: ${err.message}`, true); }
}

$('#scheduleForm')?.addEventListener('submit', async e => {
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

function filterOccupancyFlights() {
  const search = ($('#occupancySearch')?.value || '').trim().toLowerCase();
  const body = $('#occupancyBody');
  if (!body) return;

  const rows = Array.from(body.querySelectorAll('tr')).filter(row => row.id !== 'occupancySearchEmpty');
  let visible = 0;

  rows.forEach(row => {
    const flight = row.querySelector('td[data-label="Flight"]')?.textContent || '';
    const route = row.querySelector('td[data-label="Route"]')?.textContent || '';
    const matches = `${flight} ${route}`.toLowerCase().includes(search);
    row.hidden = !matches;
    if (matches) visible++;
  });

  let emptyRow = $('#occupancySearchEmpty');
  if (search && visible === 0 && rows.length > 0) {
    if (!emptyRow) {
      emptyRow = document.createElement('tr');
      emptyRow.id = 'occupancySearchEmpty';
      emptyRow.innerHTML = '<td colspan="9">No flights match your search.</td>';
      body.appendChild(emptyRow);
    }
    emptyRow.hidden = false;
  } else if (emptyRow) {
    emptyRow.hidden = true;
  }
}

$('#occupancySearch')?.addEventListener('input', filterOccupancyFlights);
$('#clearOccupancySearch')?.addEventListener('click', () => {
  const search = $('#occupancySearch');
  if (search) {
    search.value = '';
    filterOccupancyFlights();
    search.focus();
  }
});

function filterAuditByDate() {
  const selectedDate = $('#auditDateSearch')?.value || '';
  const body = $('#auditBody');
  if (!body) return;

  const rows = Array.from(body.querySelectorAll('tr')).filter(row => row.id !== 'auditDateEmpty');
  let visible = 0;

  rows.forEach(row => {
    const raw = row.dataset.changedAt || '';
    const timestamp = raw ? new Date(raw) : null;
    let rowDate = '';

    if (timestamp && !Number.isNaN(timestamp.getTime())) {
      const year = timestamp.getFullYear();
      const month = String(timestamp.getMonth() + 1).padStart(2, '0');
      const day = String(timestamp.getDate()).padStart(2, '0');
      rowDate = `${year}-${month}-${day}`;
    }

    const matches = !selectedDate || rowDate === selectedDate;
    row.hidden = !matches;
    if (matches) visible++;
  });

  let emptyRow = $('#auditDateEmpty');
  if (selectedDate && visible === 0) {
    if (!emptyRow) {
      emptyRow = document.createElement('tr');
      emptyRow.id = 'auditDateEmpty';
      emptyRow.innerHTML = '<td colspan="4">No audit events for this date.</td>';
      body.appendChild(emptyRow);
    }
    emptyRow.hidden = false;
  } else if (emptyRow) {
    emptyRow.hidden = true;
  }
}

$('#auditDateSearch')?.addEventListener('change', filterAuditByDate);
$('#clearAuditDate')?.addEventListener('click', () => {
  const input = $('#auditDateSearch');
  if (input) {
    input.value = '';
    filterAuditByDate();
    input.focus();
  }
});
function filterRevenueByDate() {
  const selectedDate = $('#revenueDateSearch')?.value || '';
  const body = $('#revenueBody');
  if (!body) return;

  const rows = Array.from(body.querySelectorAll('tr')).filter(row => row.id !== 'revenueDateEmpty');
  let visible = 0;

  rows.forEach(row => {
    const rowDate = row.dataset.revenueDay || '';
    const matches = !selectedDate || rowDate === selectedDate;
    row.hidden = !matches;
    if (matches) visible++;
  });

  let emptyRow = $('#revenueDateEmpty');
  if (selectedDate && visible === 0) {
    if (!emptyRow) {
      emptyRow = document.createElement('tr');
      emptyRow.id = 'revenueDateEmpty';
      emptyRow.innerHTML = '<td colspan="4">No revenue data for this date.</td>';
      body.appendChild(emptyRow);
    }
    emptyRow.hidden = false;
  } else if (emptyRow) {
    emptyRow.hidden = true;
  }
}

$('#revenueDateSearch')?.addEventListener('change', filterRevenueByDate);
$('#clearRevenueDate')?.addEventListener('click', () => {
  const input = $('#revenueDateSearch');
  if (input) {
    input.value = '';
    filterRevenueByDate();
    input.focus();
  }
});
$('#refreshAdmin')?.addEventListener('click', () => { if (state.user?.role === 'admin') loadAdmin(); else toast('Sign in as an admin to load operations data.', true); });


/* AI DISCOUNT DASHBOARD HANDLER */

const aiDiscountForm = $('#aiDiscountForm');

aiDiscountForm?.addEventListener('submit', async (event) => {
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
      renderAdminBanner();
      renderAuthArea();
      await maybeLoadAdmin();
    } catch { /* session expired */ }
  }
})();

/* SKYRESERVE ADMIN CUSTOMER SUPPORT MANAGER */

const adminSupportState = {
  requests: [],
  administrators: [],
  selectedId: null,
  selectedRequest: null,
  messages: [],
  search: '',
  filter: 'all',
};

function supportDate(value) {
  if (!value) return '?';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '?' : date.toLocaleString();
}

function supportStatusLabel(status) {
  return ({
    open: 'Open',
    in_progress: 'In Progress',
    resolved: 'Resolved',
    closed: 'Closed',
  })[status] || status;
}

function renderSupportStats() {
  const counts = {
    all: adminSupportState.requests.length,
    open: 0,
    in_progress: 0,
    resolved: 0,
    closed: 0,
  };

  adminSupportState.requests.forEach((request) => {
    if (Object.prototype.hasOwnProperty.call(counts, request.status)) {
      counts[request.status]++;
    }
  });

  const stats = $('#adminSupportContent .support-stats');
  if (!stats) return;

  stats.innerHTML = `
    <div class="support-stat"><strong>${counts.all}</strong><span>Total tickets</span></div>
    <div class="support-stat"><strong>${counts.open}</strong><span>Open</span></div>
    <div class="support-stat"><strong>${counts.in_progress}</strong><span>In progress</span></div>
    <div class="support-stat"><strong>${counts.resolved + counts.closed}</strong><span>Completed</span></div>
  `;
}

function renderSupportTicketList() {
  const list = $('#adminSupportContent .support-ticket-list');
  if (!list) return;

  const query = adminSupportState.search.trim().toLowerCase();

  const filtered = adminSupportState.requests.filter((request) => {
    const matchesStatus =
      adminSupportState.filter === 'all' ||
      request.status === adminSupportState.filter;

    const searchable = [
      request.support_request_id,
      request.customer_username,
      request.customer_email,
      request.subject,
      request.category,
      request.description,
    ].join(' ').toLowerCase();

    return matchesStatus && (!query || searchable.includes(query));
  });

  if (!filtered.length) {
    list.innerHTML = '<div class="support-empty">No support tickets match your search.</div>';
    return;
  }

  list.innerHTML = filtered.map((request) => `
    <button type="button"
      class="support-ticket ${request.support_request_id === adminSupportState.selectedId ? 'active' : ''}"
      data-support-ticket="${Number(request.support_request_id)}">
      <div class="support-ticket-top">
        <strong>#${Number(request.support_request_id)} ? ${escapeHtml(request.subject || 'Untitled request')}</strong>
        <span class="support-status ${escapeHtml(request.status)}">${escapeHtml(supportStatusLabel(request.status))}</span>
      </div>
      <p>${escapeHtml(request.customer_username || 'Customer')} ? ${escapeHtml(request.category || 'Other')}</p>
      <small>${escapeHtml(request.customer_email || '')} ? Updated ${escapeHtml(supportDate(request.updated_at))}</small>
    </button>
  `).join('');
}

function renderSupportTicketDetail() {
  const detail = $('#adminSupportContent .support-detail');
  if (!detail) return;

  const request = adminSupportState.selectedRequest;

  if (!request) {
    detail.innerHTML = '<div class="support-empty">Select a ticket to view its details and conversation.</div>';
    return;
  }

  const isClosed = request.status === 'closed';

  const administratorOptions = [
    '<option value="">Unassigned</option>',
    ...adminSupportState.administrators.map((admin) => `
      <option value="${Number(admin.user_id)}"
        ${Number(request.assigned_admin_id) === Number(admin.user_id) ? 'selected' : ''}>
        ${escapeHtml(admin.username)}
      </option>
    `),
  ].join('');

  const statusOptions = ['open', 'in_progress', 'resolved', 'closed'].map((status) => `
    <option value="${status}" ${request.status === status ? 'selected' : ''}>
      ${supportStatusLabel(status)}
    </option>
  `).join('');

  const messages = adminSupportState.messages.length
    ? adminSupportState.messages.map((message) => `
      <div class="support-message ${message.sender_role === 'admin' ? 'admin' : 'customer'}">
        <strong>${escapeHtml(message.sender_username || message.sender_role || 'User')}</strong>
        <p>${escapeHtml(message.message || '')}</p>
        <small>${escapeHtml(supportDate(message.created_at))}</small>
      </div>
    `).join('')
    : '<div class="support-empty">No messages in this conversation yet.</div>';

  detail.innerHTML = `
    <div class="support-detail-header">
      <div>
        <h3>#${Number(request.support_request_id)} ? ${escapeHtml(request.subject || 'Untitled request')}</h3>
        <div class="support-muted">
          ${escapeHtml(request.customer_username || 'Customer')}
          ? ${escapeHtml(request.customer_email || '')}
        </div>
      </div>
      <span class="support-status ${escapeHtml(request.status)}">${escapeHtml(supportStatusLabel(request.status))}</span>
    </div>

    <div class="support-muted">
      Category: ${escapeHtml(request.category || 'Other')}
      ? Created: ${escapeHtml(supportDate(request.created_at))}
    </div>

    <div class="support-panel" style="margin-top:14px;padding:14px">
      <strong>Customer's request</strong>
      <p style="white-space:pre-wrap;overflow-wrap:anywhere">${escapeHtml(request.description || '')}</p>
      <div class="support-muted">
        Booking: ${request.booking_id == null ? '?' : Number(request.booking_id)}
        ? Passenger: ${request.passenger_id == null ? '?' : Number(request.passenger_id)}
      </div>
    </div>

    <div class="support-detail-controls">
      <select id="supportAssignedAdmin" aria-label="Assign administrator">
        ${administratorOptions}
      </select>
      <select id="supportTicketStatus" aria-label="Ticket status">
        ${statusOptions}
      </select>
      <button type="button" class="support-action-btn" data-support-action="save">
        Save changes
      </button>
    </div>

    <h3>Conversation</h3>
    <div class="support-conversation">${messages}</div>

    ${isClosed ? `
      <div class="support-empty">This ticket is closed. Reopen it before sending another reply.</div>
    ` : `
      <form class="support-reply" id="supportReplyForm">
        <textarea id="supportReplyMessage" maxlength="5000"
          placeholder="Write a reply to the customer..." required></textarea>
        <button type="submit">Send reply</button>
      </form>
    `}
  `;
}

function renderSupportDashboard() {
  renderSupportStats();
  renderSupportTicketList();
  renderSupportTicketDetail();
}

async function loadSupportTicket(supportRequestId) {
  const detail = $('#adminSupportContent .support-detail');
  if (detail) detail.innerHTML = '<div class="support-empty">Loading conversation...</div>';

  try {
    const data = await api(`/api/admin/support/requests/${Number(supportRequestId)}`);
    adminSupportState.selectedId = Number(supportRequestId);
    adminSupportState.selectedRequest = data.request;
    adminSupportState.messages = Array.isArray(data.messages) ? data.messages : [];
    renderSupportTicketList();
    renderSupportTicketDetail();
  } catch (error) {
    if (detail) {
      detail.innerHTML = `<div class="support-empty">${escapeHtml(error.message)}</div>`;
    }
  }
}

async function loadAdminSupport() {
  if (state.user?.role !== 'admin') return;

  const root = $('#adminSupportContent');
  if (!root) return;

  if (!root.dataset.supportBound) {
    root.dataset.supportBound = 'true';

    root.innerHTML = `
      <div class="support-stats"></div>
      <div class="support-toolbar">
        <input id="supportTicketSearch" type="search"
          placeholder="Search ticket, customer or subject..." aria-label="Search support tickets">
        <select id="supportTicketFilter" aria-label="Filter support tickets">
          <option value="all">All statuses</option>
          <option value="open">Open</option>
          <option value="in_progress">In progress</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
        <button type="button" class="support-action-btn" data-support-action="refresh">Refresh tickets</button>
      </div>
      <div class="support-dashboard">
        <div class="support-panel">
          <h3>Customer tickets</h3>
          <div class="support-ticket-list">
            <div class="support-empty">Loading tickets...</div>
          </div>
        </div>
        <div class="support-panel support-detail">
          <div class="support-empty">Select a ticket to view its details and conversation.</div>
        </div>
      </div>
    `;

    root.addEventListener('input', (event) => {
      if (event.target.id === 'supportTicketSearch') {
        adminSupportState.search = event.target.value;
        renderSupportTicketList();
      }
    });

    root.addEventListener('change', (event) => {
      if (event.target.id === 'supportTicketFilter') {
        adminSupportState.filter = event.target.value;
        renderSupportTicketList();
      }
    });

    root.addEventListener('click', async (event) => {
      const ticketButton = event.target.closest('[data-support-ticket]');
      if (ticketButton) {
        const id = Number(ticketButton.dataset.supportTicket);
        await loadSupportTicket(id);
        return;
      }

      const actionButton = event.target.closest('[data-support-action]');
      if (!actionButton) return;

      if (actionButton.dataset.supportAction === 'refresh') {
        await loadAdminSupport();
        return;
      }

      if (actionButton.dataset.supportAction === 'save') {
        const request = adminSupportState.selectedRequest;
        if (!request) return;

        const status = $('#supportTicketStatus')?.value;
        const assigneeValue = $('#supportAssignedAdmin')?.value;

        if (!status || assigneeValue === undefined) return;

        actionButton.disabled = true;

        try {
          await api(`/api/admin/support/requests/${Number(request.support_request_id)}`, {
            method: 'PATCH',
            body: JSON.stringify({
              status,
              assigned_admin_id: assigneeValue === '' ? null : Number(assigneeValue),
            }),
          });

          toast('Support ticket updated.');
          await loadAdminSupport();
        } catch (error) {
          toast(error.message, true);
          actionButton.disabled = false;
        }
      }
    });

    root.addEventListener('submit', async (event) => {
      if (event.target.id !== 'supportReplyForm') return;
      event.preventDefault();

      const request = adminSupportState.selectedRequest;
      const textarea = $('#supportReplyMessage');
      const message = textarea?.value.trim();

      if (!request || !message) return;
      if (request.status === 'closed') {
        toast('Reopen this ticket before replying.', true);
        return;
      }

      const submitButton = event.target.querySelector('button[type="submit"]');
      if (submitButton) submitButton.disabled = true;

      try {
        await api(`/api/admin/support/requests/${Number(request.support_request_id)}/messages`, {
          method: 'POST',
          body: JSON.stringify({ message }),
        });

        toast('Reply sent to customer.');
        await loadAdminSupport();
      } catch (error) {
        toast(error.message, true);
        if (submitButton) submitButton.disabled = false;
      }
    });
  }

  try {
    const [requestData, adminData] = await Promise.all([
      api('/api/admin/support/requests'),
      api('/api/admin/support/administrators'),
    ]);

    adminSupportState.requests = Array.isArray(requestData.requests) ? requestData.requests : [];
    adminSupportState.administrators = Array.isArray(adminData.administrators)
      ? adminData.administrators
      : [];

    renderSupportDashboard();

    if (adminSupportState.selectedId &&
        adminSupportState.requests.some((request) =>
          Number(request.support_request_id) === Number(adminSupportState.selectedId))) {
      await loadSupportTicket(adminSupportState.selectedId);
    } else {
      adminSupportState.selectedId = null;
      adminSupportState.selectedRequest = null;
      adminSupportState.messages = [];
      renderSupportTicketDetail();
    }
  } catch (error) {
    const list = root.querySelector('.support-ticket-list');
    if (list) {
      list.innerHTML = `
        <div class="support-empty">
          Could not load support tickets: ${escapeHtml(error.message)}
        </div>
      `;
    }
  }
}

/* PRIVATE ADMINISTRATOR MESSAGING MANAGER */

const adminMessagesState = {
  administrators: [],
  conversations: [],
  selectedId: null,
  current: null,
  loading: false,
};

function adminMessageDate(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString();
}

function adminMessageConversationTitle(conversation) {
  if (conversation.title) return conversation.title;

  const members = Array.isArray(conversation.members) ? conversation.members : [];
  const others = members.filter((member) =>
    Number(member.user_id) !== Number(state.user?.user_id)
  );

  return others.map((member) => member.username).join(', ') || 'Private conversation';
}

function renderAdminMessageShell() {
  const root = $('#adminMessagesContent');
  if (!root) return;

  root.innerHTML = `
    <div class="admin-message-dashboard">
      <aside class="admin-message-panel">
        <div class="admin-message-toolbar">
          <h3>Conversations</h3>
          <button type="button" class="support-action-btn" id="adminMessagesRefresh">Refresh</button>
        </div>

        <button type="button" class="support-action-btn" id="adminMessagesNew" style="width:100%;margin-bottom:14px">
          + New conversation
        </button>

        <div class="admin-message-new hidden" id="adminMessagesNewPanel">
          <h3>Start a conversation</h3>

          <form id="adminMessagesNewForm">
            <label for="adminMessageType">Conversation type</label>
            <select id="adminMessageType" name="conversation_type">
              <option value="one_to_one">One-to-one</option>
              <option value="group">Group conversation</option>
            </select>

            <div id="adminMessageTitleWrap" class="hidden">
              <label for="adminMessageTitle">Group name (optional)</label>
              <input id="adminMessageTitle" name="title" maxlength="120" placeholder="e.g. Operations Team">
            </div>

            <p class="admin-message-members">Choose the administrator(s) to include:</p>
            <div class="admin-message-admin-options" id="adminMessageAdminOptions"></div>

            <div class="admin-message-compose-actions">
              <button type="submit" class="support-action-btn">Create conversation</button>
              <button type="button" class="support-action-btn" id="adminMessagesCancelNew">Cancel</button>
            </div>
          </form>
        </div>

        <div class="admin-message-list" id="adminMessageConversationList">
          <div class="admin-message-empty">Loading conversations...</div>
        </div>
      </aside>

      <section class="admin-message-panel admin-message-workspace" id="adminMessageWorkspace">
        <div class="admin-message-empty">Select a conversation to read messages.</div>
      </section>
    </div>
  `;

  const typeSelect = $('#adminMessageType');
  typeSelect?.addEventListener('change', () => {
    $('#adminMessageTitleWrap')?.classList.toggle('hidden', typeSelect.value !== 'group');
  });

  root.addEventListener('click', handleAdminMessageClick);
  root.addEventListener('submit', handleAdminMessageSubmit);
}

function renderAdminMessageAdministrators() {
  const container = $('#adminMessageAdminOptions');
  if (!container) return;

  const currentId = Number(state.user?.user_id);
  const others = adminMessagesState.administrators.filter(
    (admin) => Number(admin.user_id) !== currentId
  );

  container.innerHTML = others.length
    ? others.map((admin) => `
        <label class="admin-message-admin-option">
          <input type="checkbox" name="participant_ids" value="${Number(admin.user_id)}">
          <span>${escapeHtml(admin.username)}</span>
        </label>
      `).join('')
    : '<div class="admin-message-empty">No other active administrators were found.</div>';
}

function renderAdminMessageConversationList() {
  const list = $('#adminMessageConversationList');
  if (!list) return;

  if (!adminMessagesState.conversations.length) {
    list.innerHTML = '<div class="admin-message-empty">No conversations yet. Start one above.</div>';
    return;
  }

  list.innerHTML = adminMessagesState.conversations.map((conversation) => {
    const id = Number(conversation.admin_conversation_id);
    const last = conversation.last_message;
    const preview = last?.message
      ? `${last.sender_username || 'Admin'}: ${last.message}`
      : 'No messages yet';

    return `
      <button type="button"
        class="admin-message-conversation ${id === Number(adminMessagesState.selectedId) ? 'active' : ''}"
        data-admin-conversation="${id}">
        <span class="admin-message-conversation-top">
          <strong>${escapeHtml(adminMessageConversationTitle(conversation))}</strong>
          ${Number(conversation.unread_count || 0) > 0
            ? `<span class="admin-message-unread">${Number(conversation.unread_count)}</span>`
            : ''}
        </span>
        <span class="admin-message-preview">${escapeHtml(preview)}</span>
        <span class="admin-message-conversation-bottom">
          <span class="admin-message-members">
            ${conversation.conversation_type === 'group' ? 'Group' : 'One-to-one'}
          </span>
          <span class="admin-message-members">${escapeHtml(adminMessageDate(conversation.updated_at))}</span>
        </span>
      </button>
    `;
  }).join('');
}

function renderAdminMessageWorkspace(data) {
  const workspace = $('#adminMessageWorkspace');
  if (!workspace) return;

  const conversation = adminMessagesState.conversations.find(
    (item) => Number(item.admin_conversation_id) === Number(adminMessagesState.selectedId)
  ) || {};

  const members = Array.isArray(data.members) ? data.members : [];
  const messages = Array.isArray(data.messages) ? data.messages : [];
  const title = data.conversation?.title || conversation.title || adminMessageConversationTitle({
    ...conversation,
    members,
  });

  workspace.innerHTML = `
    <div class="admin-message-heading">
      <div>
        <h3>${escapeHtml(title)}</h3>
        <div class="admin-message-members">
          ${members.map((member) => escapeHtml(member.username)).join(' ? ')}
        </div>
      </div>
      <button type="button" class="support-action-btn" id="adminMessageRefreshCurrent">Refresh</button>
    </div>

    <div class="admin-message-history" id="adminMessageHistory">
      ${messages.length ? messages.map((message) => {
        const own = Number(message.sender_admin_id) === Number(state.user?.user_id);
        return `
          <div class="admin-message-bubble ${own ? 'own' : ''}">
            <span class="admin-message-sender">${escapeHtml(message.sender_username || 'Administrator')}</span>
            <p class="admin-message-text">${escapeHtml(message.message)}</p>
            <span class="admin-message-time">${escapeHtml(adminMessageDate(message.created_at))}</span>
          </div>
        `;
      }).join('') : '<div class="admin-message-empty">No messages yet. Send the first message.</div>'}
    </div>

    <form class="admin-message-compose" id="adminMessageComposeForm">
      <textarea id="adminMessageComposeText" maxlength="5000"
        placeholder="Write a message to your fellow administrators..." required></textarea>
      <div class="admin-message-compose-actions">
        <span class="admin-message-members">Maximum 5,000 characters</span>
        <button type="submit" class="support-action-btn">Send message</button>
      </div>
    </form>
  `;

  const history = $('#adminMessageHistory');
  if (history) history.scrollTop = history.scrollHeight;
}

async function loadAdminMessageConversation(conversationId) {
  const id = Number(conversationId);
  if (!Number.isInteger(id) || id <= 0) return;

  adminMessagesState.selectedId = id;
  renderAdminMessageConversationList();

  const workspace = $('#adminMessageWorkspace');
  if (workspace) workspace.innerHTML = '<div class="admin-message-empty">Loading messages...</div>';

  try {
    const data = await api(`/api/admin/messages/conversations/${id}`);
    if (Number(adminMessagesState.selectedId) !== id) return;

    adminMessagesState.current = data;
    renderAdminMessageWorkspace(data);

    await api(`/api/admin/messages/conversations/${id}/read`, {
      method: 'PATCH',
    });

    await refreshAdminMessageList(false);
  } catch (error) {
    if (workspace) {
      workspace.innerHTML = `
        <div class="admin-message-empty">
          Could not load this conversation: ${escapeHtml(error.message)}
        </div>
      `;
    }
  }
}

async function refreshAdminMessageList(reopenCurrent = true) {
  const data = await api('/api/admin/messages/conversations');
  adminMessagesState.conversations = Array.isArray(data.conversations)
    ? data.conversations
    : [];

  if (adminMessagesState.selectedId &&
      !adminMessagesState.conversations.some((item) =>
        Number(item.admin_conversation_id) === Number(adminMessagesState.selectedId))) {
    adminMessagesState.selectedId = null;
    adminMessagesState.current = null;
  }

  renderAdminMessageConversationList();

  if (reopenCurrent && adminMessagesState.selectedId) {
    await loadAdminMessageConversation(adminMessagesState.selectedId);
  } else if (!adminMessagesState.selectedId && adminMessagesState.conversations.length) {
    await loadAdminMessageConversation(adminMessagesState.conversations[0].conversation_id);
  } else if (!adminMessagesState.selectedId) {
    const workspace = $('#adminMessageWorkspace');
    if (workspace) {
      workspace.innerHTML = '<div class="admin-message-empty">No conversations yet. Start one above.</div>';
    }
  }
}

async function loadAdminMessages() {
  const root = $('#adminMessagesContent');
  if (!root || !state.user || state.user.role !== 'admin') return;
  if (adminMessagesState.loading) return;

  adminMessagesState.loading = true;

  try {
    if (!root.querySelector('.admin-message-dashboard')) {
      renderAdminMessageShell();
    }

    const [adminData] = await Promise.all([
      api('/api/admin/support/administrators'),
    ]);

    adminMessagesState.administrators = Array.isArray(adminData.administrators)
      ? adminData.administrators
      : [];

    renderAdminMessageAdministrators();
    await refreshAdminMessageList(true);
  } catch (error) {
    root.innerHTML = `
      <div class="admin-message-empty">
        Could not load administrator messages: ${escapeHtml(error.message)}
      </div>
    `;
  } finally {
    adminMessagesState.loading = false;
  }
}

async function handleAdminMessageClick(event) {
  const conversationButton = event.target.closest('[data-admin-conversation]');
  if (conversationButton) {
    await loadAdminMessageConversation(conversationButton.dataset.adminConversation);
    return;
  }

  if (event.target.closest('#adminMessagesRefresh')) {
    try {
      await loadAdminMessages();
    } catch (error) {
      toast(error.message, true);
    }
    return;
  }

  if (event.target.closest('#adminMessagesNew')) {
    $('#adminMessagesNewPanel')?.classList.toggle('hidden');
    return;
  }

  if (event.target.closest('#adminMessagesCancelNew')) {
    $('#adminMessagesNewPanel')?.classList.add('hidden');
    return;
  }

  if (event.target.closest('#adminMessageRefreshCurrent')) {
    if (adminMessagesState.selectedId) {
      await loadAdminMessageConversation(adminMessagesState.selectedId);
    }
  }
}

async function handleAdminMessageSubmit(event) {
  const form = event.target;

  if (form.id === 'adminMessagesNewForm') {
    event.preventDefault();

    const type = $('#adminMessageType')?.value || 'one_to_one';
    const selected = [...form.querySelectorAll('input[name="participant_ids"]:checked')]
      .map((input) => Number(input.value));

    if (type === 'one_to_one' && selected.length !== 1) {
      toast('Choose exactly one administrator for a one-to-one conversation.', true);
      return;
    }

    if (type === 'group' && (selected.length < 1 || selected.length > 3)) {
      toast('Choose between 1 and 3 other administrators for a group conversation.', true);
      return;
    }

    const submit = form.querySelector('button[type="submit"]');
    if (submit) submit.disabled = true;

    try {
      const result = await api('/api/admin/messages/conversations', {
        method: 'POST',
        body: JSON.stringify({
          conversation_type: type,
          title: $('#adminMessageTitle')?.value.trim() || null,
          participant_ids: selected,
        }),
      });

      $('#adminMessagesNewPanel')?.classList.add('hidden');
      form.reset();
      $('#adminMessageTitleWrap')?.classList.toggle('hidden', true);

      await refreshAdminMessageList(false);
      await loadAdminMessageConversation(result.conversation_id);
      toast('Conversation created.');
    } catch (error) {
      toast(error.message, true);
    } finally {
      if (submit) submit.disabled = false;
    }

    return;
  }

  if (form.id === 'adminMessageComposeForm') {
    event.preventDefault();

    const id = Number(adminMessagesState.selectedId);
    const textarea = $('#adminMessageComposeText');
    const message = textarea?.value.trim();

    if (!id || !message) return;

    const submit = form.querySelector('button[type="submit"]');
    if (submit) submit.disabled = true;

    try {
      await api(`/api/admin/messages/conversations/${id}/messages`, {
        method: 'POST',
        body: JSON.stringify({ message }),
      });

      await loadAdminMessageConversation(id);
      toast('Message sent.');
    } catch (error) {
      toast(error.message, true);
    } finally {
      if (submit) submit.disabled = false;
    }
  }
}



/* ADMIN NOTIFICATION CENTER MANAGER */

const adminNotificationsState = {
  notifications: [],
  unreadCount: 0,
  loading: false,
};

function renderAdminNotifications() {
  const root = $('#adminNotificationsContent');
  const navCount = $('#adminNotificationNavCount');

  if (!root) return;

  if (navCount) {
    navCount.textContent = adminNotificationsState.unreadCount > 99
      ? '99+'
      : String(adminNotificationsState.unreadCount);
    navCount.classList.toggle('hidden', adminNotificationsState.unreadCount < 1);
  }

  if (!adminNotificationsState.notifications.length) {
    root.innerHTML = `
      <div class="admin-notification-empty">
        <h3>You're all caught up.</h3>
        <p>New support activity and administrator messages will appear here.</p>
      </div>
    `;
    return;
  }

  const labels = {
    support_request: 'New customer support request',
    customer_reply: 'Customer replied to a support request',
    support_reply: 'Customer support reply',
    admin_message: 'New administrator message',
    flight_disruption: 'Flight disruption — open Flight Recovery',
  };

  root.innerHTML = `
    <div class="admin-notification-list">
      ${adminNotificationsState.notifications.map(item => {
        const unread = !item.read_at;
        const title = labels[item.notification_type] || 'Notification';
        const subject = item.support_subject || item.admin_conversation_title || '';
        const preview = item.message_preview || subject || 'Open to view details.';
        const created = item.created_at
          ? new Date(item.created_at).toLocaleString()
          : '';

        return `
          <article class="admin-notification-item ${unread ? 'is-unread' : ''}">
            <div class="admin-notification-main">
              <div class="admin-notification-title">${escapeHtml(title)}</div>
              ${subject ? `<div class="admin-notification-preview">${escapeHtml(subject)}</div>` : ''}
              <div class="admin-notification-preview">${escapeHtml(preview)}</div>
              <div class="admin-notification-meta">${escapeHtml(created)}</div>
            </div>
            <div class="admin-notification-actions">
              <button type="button" class="secondary-btn"
                data-notification-open="${Number(item.notification_id)}">Open</button>
              ${unread ? `
                <button type="button" class="secondary-btn"
                  data-notification-read="${Number(item.notification_id)}">Mark as read</button>
              ` : ''}
            </div>
          </article>
        `;
      }).join('')}
    </div>
  `;
}

async function loadAdminNotifications() {
  const root = $('#adminNotificationsContent');
  if (!root || state.user?.role !== 'admin') return;
  if (adminNotificationsState.loading) return;

  adminNotificationsState.loading = true;

  try {
    const data = await api('/api/notifications');

    adminNotificationsState.notifications = Array.isArray(data.notifications)
      ? data.notifications
      : [];
    adminNotificationsState.unreadCount = Number(data.unread_count || 0);

    renderAdminNotifications();
  } catch (error) {
    root.innerHTML = `
      <div class="admin-notification-empty">
        Could not load notifications: ${escapeHtml(error.message)}
      </div>
    `;
  } finally {
    adminNotificationsState.loading = false;
  }
}

async function handleAdminNotificationClick(event) {
  const refreshButton = event.target.closest('#refreshAdminNotifications');
  if (refreshButton) {
    await loadAdminNotifications();
    return;
  }

  const readButton = event.target.closest('[data-notification-read]');
  if (readButton) {
    const id = Number(readButton.dataset.notificationRead);
    if (!Number.isInteger(id) || id <= 0) return;

    try {
      await api(`/api/notifications/${id}/read`, { method: 'PATCH' });
      await loadAdminNotifications();
    } catch (error) {
      toast(error.message, true);
    }
    return;
  }

  const openButton = event.target.closest('[data-notification-open]');
  if (!openButton) return;

  const id = Number(openButton.dataset.notificationOpen);
  const item = adminNotificationsState.notifications.find(
    notification => Number(notification.notification_id) === id
  );

  if (!item) return;

  try {
    if (!item.read_at) {
      await api(`/api/notifications/${id}/read`, { method: 'PATCH' });
    }

    if (item.support_request_id) {
      $('#adminSupport')?.scrollIntoView({ behavior: 'smooth' });
      await loadSupportTicket(item.support_request_id);
    } else if (item.admin_conversation_id) {
      $('#adminMessages')?.scrollIntoView({ behavior: 'smooth' });
      await loadAdminMessageConversation(item.admin_conversation_id);
    }

    await loadAdminNotifications();
  } catch (error) {
    toast(error.message, true);
  }
}

const adminNotificationsRoot = $('#adminNotificationsContent');
if (adminNotificationsRoot && !adminNotificationsRoot.dataset.notificationsBound) {
  adminNotificationsRoot.dataset.notificationsBound = 'true';
  adminNotificationsRoot.addEventListener('click', handleAdminNotificationClick);
}

const adminNotificationsRefresh = $('#refreshAdminNotifications');
if (adminNotificationsRefresh && !adminNotificationsRefresh.dataset.notificationsBound) {
  adminNotificationsRefresh.dataset.notificationsBound = 'true';
  adminNotificationsRefresh.addEventListener('click', handleAdminNotificationClick);
}



/* ---------------- USER DIRECTORY ---------------- */

const userDirectoryState = {
  users: [],
  admins: [],
  ownerDeleteTarget: null,
  searchTimer: null,
  searchVersion: 0,
};

function formatDirectoryDate(value) {
  if (!value) return '?';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '?' : date.toLocaleString();
}

function renderUserDirectory() {
  const body = $('#userDirectoryBody');
  if (!body) return;

  if (!userDirectoryState.users.length) {
    body.innerHTML = '<tr><td colspan="9">No customer accounts found.</td></tr>';
    return;
  }

  body.innerHTML = userDirectoryState.users.map(user => {
    const active = user.is_active === true;
    return `
      <tr>
        <td data-label="Customer ID">${escapeHtml(String(user.user_id))}</td>
        <td data-label="Username"><strong>${escapeHtml(user.username || '')}</strong></td>
        <td data-label="Email">${escapeHtml(user.email || '?')}</td>
        <td data-label="Email verified">${user.email_verified ? 'Yes' : 'No'}</td>
        <td data-label="Bookings">${Number(user.booking_count || 0)}</td>
        <td data-label="Passengers">${Number(user.passenger_count || 0)}</td>
        <td data-label="Status">
          <span class="user-directory-status ${active ? 'is-active' : 'is-inactive'}">
            ${active ? 'Active' : 'Deactivated'}
          </span>
        </td>
        <td data-label="Joined">${escapeHtml(formatDirectoryDate(user.created_at))}</td>
        <td data-label="Actions">
          <div class="user-directory-actions">
            <button type="button" class="secondary-btn"
              data-user-action="status"
              data-user-id="${Number(user.user_id)}"
              data-next-active="${!active}">
              ${active ? 'Deactivate' : 'Reactivate'}
            </button>
            <button type="button" class="danger-btn"
              data-user-action="delete"
              data-user-id="${Number(user.user_id)}">
              Delete
            </button>
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

async function loadUserDirectory(search) {
  const requestVersion = ++userDirectoryState.searchVersion;
  const body = $('#userDirectoryBody');
  const feedback = $('#userDirectoryFeedback');
  if (!body || state.user?.role !== 'admin') return;

  if (feedback) feedback.textContent = 'Loading customer accounts...';

  try {
    const term = typeof search === 'string'
      ? search
      : ($('#userDirectorySearch')?.value || '');

    const data = await api(`/api/admin/users?search=${encodeURIComponent(term.trim())}`);
    if (requestVersion !== userDirectoryState.searchVersion) return;

    userDirectoryState.users = Array.isArray(data.users) ? data.users : [];
    renderUserDirectory();

    if (feedback) {
      feedback.textContent = `${userDirectoryState.users.length} customer account(s) found.`;
    }
  } catch (error) {
    if (requestVersion !== userDirectoryState.searchVersion) return;
    body.innerHTML = '<tr><td colspan="9">Could not load customer accounts.</td></tr>';
    if (feedback) feedback.textContent = error.message;
  }
}

async function loadAdministratorDirectory() {
  const body = $('#adminDirectoryBody');
  if (!body || state.user?.role !== 'admin') return;

  try {
    const data = await api('/api/admin/users/admins');
    userDirectoryState.admins = Array.isArray(data.admins) ? data.admins : [];

    body.innerHTML = userDirectoryState.admins.length
      ? userDirectoryState.admins.map(admin => `
          <tr>
            <td data-label="ID">${escapeHtml(String(admin.user_id))}</td>
            <td data-label="Username">${escapeHtml(admin.username || '')}</td>
            <td data-label="Role">${escapeHtml(admin.role || 'admin')}</td>
            <td data-label="Status">
              <span class="user-directory-status ${admin.is_active ? 'is-active' : 'is-inactive'}">
                ${admin.is_active ? 'Active' : 'Inactive'}
              </span>
            </td>
            <td data-label="Joined">${escapeHtml(formatDirectoryDate(admin.created_at))}</td>
          </tr>
        `).join('')
      : '<tr><td colspan="5">No administrator accounts found.</td></tr>';
  } catch (error) {
    body.innerHTML = `<tr><td colspan="5">Could not load administrators: ${escapeHtml(error.message)}</td></tr>`;
  }
}

function closeOwnerDeleteDialog() {
  const modal = $('#ownerDeleteModal');
  if (modal) modal.classList.add('hidden');

  const password = $('#ownerDeletePassword');
  const confirmation = $('#ownerDeleteConfirm');
  const feedback = $('#ownerDeleteFeedback');

  if (password) password.value = '';
  if (confirmation) confirmation.value = '';
  if (feedback) feedback.textContent = '';

  userDirectoryState.ownerDeleteTarget = null;
}

function openOwnerDeleteDialog(user) {
  const modal = $('#ownerDeleteModal');
  if (!modal) return;

  userDirectoryState.ownerDeleteTarget = {
    user_id: Number(user.user_id),
    username: String(user.username || ''),
  };

  $('#ownerDeleteCustomerLabel').textContent =
    `Customer ID: ${user.user_id} | Username: ${user.username}`;

  $('#ownerDeletePassword').value = '';
  $('#ownerDeleteConfirm').value = '';
  $('#ownerDeleteFeedback').textContent = '';
  $('#confirmOwnerDelete').disabled = false;

  modal.classList.remove('hidden');
  $('#ownerDeletePassword').focus();
}

async function handleUserDirectoryClick(event) {
  const target = event.target.closest?.('[data-user-action]');
  if (target) {
    if (state.user?.role !== 'admin') return;

    const id = Number(target.dataset.userId);
    const user = userDirectoryState.users.find(item => Number(item.user_id) === id);
    if (!user || !Number.isInteger(id) || id <= 0) return;

    if (target.dataset.userAction === 'delete') {
      openOwnerDeleteDialog(user);
      return;
    }

    if (target.dataset.userAction === 'status') {
      const nextActive = target.dataset.nextActive === 'true';
      target.disabled = true;

      try {
        const result = await api(`/api/admin/users/${id}/status`, {
          method: 'PATCH',
          body: JSON.stringify({ is_active: nextActive }),
        });
        toast(result.message || 'Customer status updated.');
        await loadUserDirectory();
      } catch (error) {
        toast(error.message, true);
        target.disabled = false;
      }
      return;
    }
  }

  if (event.target.closest?.('#refreshUserDirectory')) {
    await Promise.allSettled([loadUserDirectory(), loadAdministratorDirectory()]);
    return;
  }

  if (
    event.target.closest?.('#closeOwnerDeleteModal') ||
    event.target.closest?.('#cancelOwnerDelete')
  ) {
    closeOwnerDeleteDialog();
  }
}

async function confirmOwnerPermanentDeletion() {
  const target = userDirectoryState.ownerDeleteTarget;
  const passwordInput = $('#ownerDeletePassword');
  const confirmationInput = $('#ownerDeleteConfirm');
  const feedback = $('#ownerDeleteFeedback');
  const button = $('#confirmOwnerDelete');

  if (!target || !passwordInput || !confirmationInput || !feedback || !button) return;

  const ownerPassword = passwordInput.value;
  const confirmUsername = confirmationInput.value;

  if (!ownerPassword || !confirmUsername.trim()) {
    feedback.textContent = 'Enter the Owner Password and customer username.';
    return;
  }

  if (confirmUsername.trim().toLowerCase() !== target.username.toLowerCase()) {
    feedback.textContent = 'The username confirmation does not match.';
    return;
  }

  if (state.user?.role !== 'admin') {
    feedback.textContent = 'Administrator sign-in is required.';
    return;
  }

  button.disabled = true;
  feedback.textContent = 'Verifying authorization and permanently erasing records...';

  try {
    const result = await api(
      `/api/admin/users/${target.user_id}/permanent-delete`,
      {
        method: 'POST',
        body: JSON.stringify({
          owner_password: ownerPassword,
          confirm_username: confirmUsername.trim(),
        }),
      }
    );

    closeOwnerDeleteDialog();
    toast(result.message || 'Customer account permanently erased.');
    await loadUserDirectory();
  } catch (error) {
    feedback.textContent = error.message;
    passwordInput.value = '';
    passwordInput.focus();
  } finally {
    button.disabled = false;
  }
}

const userDirectoryRoot = $('#adminUsers');
if (userDirectoryRoot && !userDirectoryRoot.dataset.userDirectoryBound) {
  userDirectoryRoot.dataset.userDirectoryBound = 'true';
  userDirectoryRoot.addEventListener('click', handleUserDirectoryClick);
}

const ownerDeleteModal = $('#ownerDeleteModal');
if (ownerDeleteModal && !ownerDeleteModal.dataset.ownerDeleteBound) {
  ownerDeleteModal.dataset.ownerDeleteBound = 'true';

  $('#confirmOwnerDelete')?.addEventListener('click', confirmOwnerPermanentDeletion);

  ownerDeleteModal.addEventListener('click', event => {
    if (
      event.target === ownerDeleteModal ||
      event.target.closest?.('#closeOwnerDeleteModal') ||
      event.target.closest?.('#cancelOwnerDelete')
    ) {
      closeOwnerDeleteDialog();
    }
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !ownerDeleteModal.classList.contains('hidden')) {
      closeOwnerDeleteDialog();
    }
  });
}

const userDirectorySearch = $('#userDirectorySearch');
if (userDirectorySearch && !userDirectorySearch.dataset.searchBound) {
  userDirectorySearch.dataset.searchBound = 'true';

  userDirectorySearch.addEventListener('input', () => {
    clearTimeout(userDirectoryState.searchTimer);
    userDirectoryState.searchTimer = setTimeout(() => {
      loadUserDirectory(userDirectorySearch.value);
    }, 250);
  });
}
