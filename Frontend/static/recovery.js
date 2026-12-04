(function () {
  'use strict';
  const statusEl = document.getElementById('recoveryStatus');
  const casesEl = document.getElementById('recoveryCases');
  if (!statusEl || !casesEl) return;

  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }[ch]));
  const date = value => {
    if (!value) return '—';
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? '—' : parsed.toLocaleString([], {dateStyle:'medium',timeStyle:'short'});
  };
  const route = item => esc(item.departure_airport) + ' → ' + esc(item.arrival_airport);

  function showSignIn() {
    statusEl.textContent = 'Sign in to see recovery options connected to your bookings.';
    casesEl.innerHTML = '<div class="recovery-empty glass"><button class="primary-btn" type="button" id="recoverySignIn">Sign in</button></div>';
  }

  function render(rows) {
    statusEl.textContent = rows.length ? 'Your flight disruption and recovery history.' : 'No flight disruptions have been recorded for your bookings.';
    if (!rows.length) {
      casesEl.innerHTML = '<div class="recovery-empty glass">If one of your flights is delayed or cancelled, recovery options will appear here.</div>';
      return;
    }
    casesEl.innerHTML = rows.map(item => {
      const stateClass = esc(item.passenger_status);
      const action = item.passenger_status === 'affected' && item.disruption_status === 'open'
        ? '<button class="primary-btn recovery-action" type="button" data-options="' + Number(item.disruption_passenger_id) + '">Find alternative flights</button>'
        : item.passenger_status === 'rebooked'
          ? '<p class="recovery-success">Replacement ticket: ' + esc(item.replacement_ticket_id) + '</p>'
          : '<p>This recovery case is ' + esc(item.passenger_status) + '.</p>';
      return '<article class="recovery-card glass" data-case="' + Number(item.disruption_passenger_id) + '">' +
        '<span class="recovery-case-status ' + stateClass + '">' + esc(item.passenger_status) + '</span>' +
        '<h2>' + esc(item.disruption_type === 'cancelled' ? 'Flight cancelled' : 'Flight delayed') + ' · ' + esc(item.flight_number) + '</h2>' +
        '<p>' + esc(item.message) + '</p>' +
        '<div class="recovery-meta">' +
          '<div><span>Route</span><strong>' + route(item) + '</strong></div>' +
          '<div><span>Scheduled departure</span><strong>' + esc(date(item.scheduled_departure)) + '</strong></div>' +
          '<div><span>Scheduled arrival</span><strong>' + esc(date(item.scheduled_arrival)) + '</strong></div>' +
          '<div><span>Booking reference</span><strong>' + esc(item.booking_reference) + '</strong></div>' +
        '</div>' + action + '<div class="recovery-options" id="recoveryOptions-' + Number(item.disruption_passenger_id) + '"></div></article>';
    }).join('');
  }

  async function load() {
    try {
      if (!state.accessToken) await refreshAccessToken();
      if (!state.accessToken) { showSignIn(); return; }
      const data = await api('/api/customer/disruptions');
      render(Array.isArray(data.disruptions) ? data.disruptions : []);
    } catch (error) {
      statusEl.textContent = error.message || 'Unable to load recovery cases.';
      casesEl.innerHTML = '<button class="secondary-btn" type="button" id="recoveryRetry">Try again</button>';
    }
  }

  async function showOptions(caseId) {
    const target = document.getElementById('recoveryOptions-' + caseId);
    if (!target) return;
    target.innerHTML = '<p>Searching for available alternatives...</p>';
    try {
      const data = await api('/api/customer/disruptions/' + caseId + '/options');
      const options = Array.isArray(data.options) ? data.options : [];
      if (!options.length) {
        target.innerHTML = '<p>No matching seats were found on direct flights within the next seven days. Please contact support for assistance.</p>';
        return;
      }
      target.innerHTML = '<h3>Available alternatives</h3>' + options.map(option =>
        '<div class="recovery-option">' +
          '<div><strong>' + esc(option.flight_number) + ' · ' + esc(route(option)) + '</strong>' +
          '<small>' + esc(date(option.scheduled_departure)) + ' → ' + esc(date(option.scheduled_arrival)) + '</small>' +
          '<small>Seat ' + esc(option.seat_number) + ' · ' + esc(option.fare_class) + '</small></div>' +
          '<div><span class="recovery-score">Recovery score ' + Number(option.recovery_score) + '/100</span>' +
          '<small>Same fare class · protected fare</small></div>' +
          '<button class="primary-btn" type="button" data-rebook="' + caseId + '" data-flight="' + Number(option.flight_id) + '" data-seat="' + Number(option.seat_id) + '">Rebook</button>' +
        '</div>'
      ).join('');
    } catch (error) {
      target.innerHTML = '<p>' + esc(error.message || 'Could not find alternatives.') + '</p>';
    }
  }

  async function rebook(caseId, flightId, seatId) {
    if (!window.confirm('Confirm rebooking to this alternative flight? The original fare class and ticket price will be retained.')) return;
    try {
      const result = await api('/api/customer/disruptions/' + caseId + '/rebook', {
        method: 'POST',
        body: JSON.stringify({flight_id: flightId, seat_id: seatId})
      });
      window.alert(result.message + '\nNew flight: ' + result.flight_number + '\nSeat: ' + result.seat_number);
      await load();
    } catch (error) {
      window.alert(error.message || 'Rebooking could not be completed. Please refresh the options.');
      await showOptions(caseId);
    }
  }

  casesEl.addEventListener('click', event => {
    const optionButton = event.target.closest('[data-options]');
    if (optionButton) { showOptions(Number(optionButton.dataset.options)); return; }
    const rebookButton = event.target.closest('[data-rebook]');
    if (rebookButton) {
      rebook(Number(rebookButton.dataset.rebook), Number(rebookButton.dataset.flight), Number(rebookButton.dataset.seat));
      return;
    }
    if (event.target.closest('#recoveryRetry')) load();
    if (event.target.closest('#recoverySignIn')) document.getElementById('openAuth')?.click();
  });
  document.addEventListener('skyreserve:signed-in', load);
  document.addEventListener('skyreserve:signed-out', showSignIn);
  load();
})();
