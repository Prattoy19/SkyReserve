(function () {
  'use strict';
  const list = document.getElementById('flightRecoveryAdminList');
  const detail = document.getElementById('flightRecoveryAdminDetail');
  const status = document.getElementById('flightRecoveryAdminStatus');
  const refresh = document.getElementById('refreshFlightRecoveryAdmin');
  if (!list || !detail || !status) return;

  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }[ch]));
  const date = value => {
    if (!value) return '—';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString([], {dateStyle:'medium',timeStyle:'short'});
  };

  async function load() {
    status.textContent = 'Loading disruption incidents...';
    list.innerHTML = '';
    detail.innerHTML = '';
    try {
      if (!state.accessToken) await refreshAccessToken();
      if (!state.accessToken) {
        status.textContent = 'Sign in with an administrator account to view flight recovery incidents.';
        return;
      }
      const data = await api('/api/admin/disruptions');
      const rows = Array.isArray(data.disruptions) ? data.disruptions : [];
      status.textContent = rows.length ? rows.length + ' disruption incident(s) recorded.' : 'No disruption incidents recorded yet.';
      if (!rows.length) {
        list.innerHTML = '<div class="glass panel">When an administrator marks a flight as delayed or cancelled, its recovery incident will appear here.</div>';
        return;
      }
      list.innerHTML = rows.map(item =>
        '<article class="glass panel recovery-admin-card">' +
          '<span class="section-kicker">' + esc(item.disruption_type === 'cancelled' ? 'CANCELLATION' : 'DELAY') + ' · ' + esc(item.status) + '</span>' +
          '<h3>' + esc(item.flight_number) + ' · ' + esc(item.departure_airport) + ' → ' + esc(item.arrival_airport) + '</h3>' +
          '<p>' + esc(item.message) + '</p>' +
          '<p><strong>' + Number(item.affected_passengers) + '</strong> affected · <strong>' + Number(item.rebooked_passengers) + '</strong> rebooked · <strong>' + Number(item.awaiting_action) + '</strong> awaiting action</p>' +
          '<small>Created ' + esc(date(item.created_at)) + '</small>' +
          '<button class="secondary-btn" type="button" data-detail="' + Number(item.disruption_id) + '">View passenger details</button>' +
        '</article>'
      ).join('');
    } catch (error) {
      status.textContent = error.message || 'Unable to load disruption incidents.';
      list.innerHTML = '<button class="secondary-btn" type="button" id="retryFlightRecoveryAdmin">Try again</button>';
    }
  }

  async function showDetail(id) {
    detail.innerHTML = '<div class="glass panel">Loading affected passenger details...</div>';
    try {
      const data = await api('/api/admin/disruptions/' + id);
      const passengers = Array.isArray(data.passengers) ? data.passengers : [];
      detail.innerHTML = '<div class="glass panel recovery-admin-detail"><h3>Incident #' + Number(id) + ' · ' + esc(data.disruption.flight_number) + '</h3>' +
        (passengers.length ? '<div class="table-scroll"><table><thead><tr><th>Passenger</th><th>Booking</th><th>Status</th><th>Replacement ticket</th></tr></thead><tbody>' +
          passengers.map(p => '<tr><td>' + esc(p.first_name + ' ' + p.last_name) + '<br><small>' + esc(p.email || '') + '</small></td><td>' + esc(p.booking_reference) + '</td><td>' + esc(p.status) + '</td><td>' + esc(p.replacement_ticket_id || '—') + '</td></tr>').join('') +
          '</tbody></table></div>' : '<p>No passengers were booked on this flight when the disruption was recorded.</p>') +
        '</div>';
    } catch (error) {
      detail.innerHTML = '<div class="glass panel">' + esc(error.message || 'Could not load passenger details.') + '</div>';
    }
  }

  list.addEventListener('click', event => {
    const button = event.target.closest('[data-detail]');
    if (button) showDetail(Number(button.dataset.detail));
    if (event.target.closest('#retryFlightRecoveryAdmin')) load();
  });
  refresh?.addEventListener('click', load);
  document.addEventListener('skyreserve:signed-in', load);
  document.addEventListener('skyreserve:signed-out', () => {
    status.textContent = 'Sign in with an administrator account to view flight recovery incidents.';
    list.innerHTML = '';
    detail.innerHTML = '';
  });
  load();
})();
