(function () {
  'use strict';

  const list = document.getElementById('bookingsList');
  if (!list) return;

  const totalEl = document.getElementById('totalBookings');
  const confirmedEl = document.getElementById('confirmedBookings');
  const cancelledEl = document.getElementById('cancelledBookings');
  const modal = document.getElementById('bookingDetailsModal');
  const modalTitle = document.getElementById('bookingDetailsTitle');
  const modalReference = document.getElementById('bookingDetailsReference');
  const modalContent = document.getElementById('bookingDetailsContent');

  let bookings = [];
  let loading = false;
  let authVersion = 0;

  function safeText(value) {
    return escapeHtml(value == null ? '' : String(value));
  }

  function formatDate(value) {
    if (!value) return '—';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return '—';
    return date.toLocaleString([], {
      dateStyle: 'medium',
      timeStyle: 'short'
    });
  }

  function statusClass(status) {
    const value = String(status || '').toLowerCase();
    if (value.includes('cancel')) return 'cancelled';
    if (value.includes('pending')) return 'pending';
    return '';
  }

  function showMessage(title, message, action) {
    list.innerHTML = `
      <div class="bookings-message glass">
        <span class="section-kicker">MY BOOKINGS</span>
        <h3>${safeText(title)}</h3>
        <p>${safeText(message)}</p>
        ${action || ''}
      </div>
    `;
  }

  function updateSummary(rows) {
    totalEl.textContent = rows.length;
    confirmedEl.textContent = rows.filter(
      booking => String(booking.status || '').toLowerCase() === 'confirmed'
    ).length;
    cancelledEl.textContent = rows.filter(
      booking => String(booking.status || '').toLowerCase().includes('cancel')
    ).length;
  }

  function renderBookings(rows) {
    updateSummary(rows);

    if (!rows.length) {
      showMessage(
        'No bookings yet',
        'You have not made a reservation. Find a flight to plan your next journey.',
        '<a class="primary-btn" href="/customer/flights"><span>Find Flights</span><span>→</span></a>'
      );
      return;
    }

    list.innerHTML = rows.map(booking => {
      const reference = safeText(booking.booking_reference);
      const status = safeText(booking.status || 'Unknown');
      const cssStatus = statusClass(booking.status);
      const flights = safeText(booking.flights || 'Flight information unavailable');
      const ticketCount = Number(booking.ticket_count || 0);

      return `
        <article class="booking-card">
          <div class="booking-card-main">
            <div class="booking-card-top">
              <div>
                <span class="booking-reference-label">BOOKING REFERENCE</span>
                <strong class="booking-reference">${reference}</strong>
              </div>
              <span class="booking-status ${cssStatus}">${status}</span>
            </div>

            <div class="booking-card-info">
              <div class="booking-info-item">
                <span>Flight(s)</span>
                <strong>${flights}</strong>
              </div>
              <div class="booking-info-item">
                <span>Passengers / Tickets</span>
                <strong>${ticketCount}</strong>
              </div>
              <div class="booking-info-item">
                <span>Booking date</span>
                <strong>${safeText(formatDate(booking.booking_date))}</strong>
              </div>
            </div>
          </div>

          <div class="booking-card-price">
            <span>Total amount</span>
            <strong>${money(booking.total_amount)}</strong>
          </div>

          <div class="booking-card-actions">
            <button class="secondary-btn" type="button"
              data-booking-details="${reference}">View Details</button>
            ${booking.payment_completed ? `<a class="primary-btn" href="/customer/boarding-pass?booking=${encodeURIComponent(booking.booking_reference)}">e-Boarding Pass</a>` : ''}
          </div>
        </article>
      `;
    }).join('');
  }

  async function loadBookings() {
    if (loading || state.signingOut) return;
    loading = true;
    const requestVersion = authVersion;

    list.innerHTML = `
      <div class="bookings-message glass">
        <span class="section-kicker">PLEASE WAIT</span>
        <h3>Loading your bookings...</h3>
        <p>Your reservation information will appear here.</p>
      </div>
    `;

    try {
      if (!state.accessToken) {
        const refreshed = await refreshAccessToken();
        if (requestVersion !== authVersion || state.signingOut) return;

        if (!refreshed) {
          updateSummary([]);
          showMessage(
            'Sign in to view your bookings',
            'Your reservations will appear here after you sign in.',
            '<button class="primary-btn" type="button" id="bookingsSignIn"><span>Sign In</span><span>?</span></button>'
          );
          return;
        }
      }

      if (!state.user) {
        const currentUser = await api('/api/auth/me');
        if (requestVersion !== authVersion || state.signingOut) return;
        state.user = currentUser;
        renderAuthArea();
      }

      const rows = await api('/api/bookings');
      if (requestVersion !== authVersion || state.signingOut || !state.accessToken) return;

      bookings = Array.isArray(rows) ? rows : [];
      renderBookings(bookings);
    } catch (error) {
      if (requestVersion !== authVersion || state.signingOut) return;
      updateSummary([]);
      showMessage(
        'Unable to load bookings',
        error.message || 'Something went wrong while loading your reservations.',
        '<button class="secondary-btn" type="button" id="retryBookings">Try Again</button>'
      );
    } finally {
      if (requestVersion === authVersion) loading = false;
    }
  }

  async function openBookingDetails(reference) {
    if (!modal || state.signingOut || !state.user || !state.accessToken) return;
    const requestVersion = authVersion;

    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';

    modalTitle.textContent = 'Booking Details';
    modalReference.textContent = `Reference: ${reference}`;
    modalContent.innerHTML = '<p class="booking-details-loading">Loading booking details...</p>';

    try {
      const booking = await api(`/api/bookings/${encodeURIComponent(reference)}`);
      if (requestVersion !== authVersion || state.signingOut || !state.accessToken) return;

      modalTitle.textContent = 'Booking Details';
      modalReference.textContent = `Reference: ${booking.booking_reference}`;

      const tickets = Array.isArray(booking.tickets) ? booking.tickets : [];

      modalContent.innerHTML = `
        <div class="booking-details-content">
          <div class="booking-detail-meta">
            <div>
              <span>Booking status</span>
              <strong>${safeText(booking.status || '—')}</strong>
            </div>
            <div>
              <span>Booking date</span>
              <strong>${safeText(formatDate(booking.booking_date))}</strong>
            </div>
            <div>
              <span>Total amount</span>
              <strong>${money(booking.total_amount)}</strong>
            </div>
          </div>

          <h3>Flight and passenger details</h3>

          ${tickets.length ? tickets.map(ticket => `
            <article class="booking-detail-ticket">
              <h3>${safeText(ticket.flight_number || 'Flight')}</h3>

              <div class="booking-detail-route">
                <div class="booking-detail-airport">
                  <strong>${safeText(ticket.departure_airport || '—')}</strong>
                  <span>Departure</span>
                </div>
                <div class="booking-detail-route-line"></div>
                <div class="booking-detail-airport">
                  <strong>${safeText(ticket.arrival_airport || '—')}</strong>
                  <span>Arrival</span>
                </div>
              </div>

              <p class="booking-detail-date">${safeText(formatDate(ticket.scheduled_departure))}</p>

              <div class="booking-detail-meta">
                <div>
                  <span>Passenger</span>
                  <strong>${safeText(`${ticket.first_name || ''} ${ticket.last_name || ''}`.trim() || '—')}</strong>
                </div>
                <div>
                  <span>Seat</span>
                  <strong>${safeText(ticket.seat_number || '—')}</strong>
                </div>
                <div>
                  <span>Class</span>
                  <strong>${safeText(ticket.fare_class || '—')}</strong>
                </div>
                <div>
                  <span>Ticket status</span>
                  <strong>${safeText(ticket.status || '—')}</strong>
                </div>
                <div>
                  <span>Ticket price</span>
                  <strong>${money(ticket.price)}</strong>
                </div>
              </div>
            </article>
          `).join('') : '<p>No ticket details are available for this booking.</p>'}
        </div>
      `;
    } catch (error) {
      if (requestVersion !== authVersion || state.signingOut) return;
      modalContent.innerHTML = `<p class="booking-details-loading">${safeText(error.message || 'Unable to load booking details.')}</p>`;
    }
  }

  function closeBookingDetails() {
    if (!modal) return;
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
  }

  document.addEventListener('skyreserve:signed-out', () => {
    authVersion += 1;
    bookings = [];
    loading = false;
    updateSummary([]);
    showMessage(
      'Sign in to view your bookings',
      'Your reservations will appear here after you sign in.',
      '<button class="primary-btn" type="button" id="bookingsSignIn"><span>Sign In</span><span>?</span></button>'
    );
    if (modalContent) modalContent.replaceChildren();
    if (modalTitle) modalTitle.textContent = 'Booking Details';
    if (modalReference) modalReference.textContent = '';
    closeBookingDetails();
  });

  list.addEventListener('click', event => {
    const detailsButton = event.target.closest('[data-booking-details]');
    if (detailsButton) {
      openBookingDetails(detailsButton.getAttribute('data-booking-details'));
      return;
    }

    if (event.target.closest('#bookingsSignIn')) {
      openModal('authModal');
      return;
    }

    if (event.target.closest('#retryBookings')) {
      loadBookings();
    }
  });

  document.getElementById('closeBookingDetails')?.addEventListener('click', closeBookingDetails);
  document.getElementById('closeBookingDetailsFooter')?.addEventListener('click', closeBookingDetails);

  modal?.addEventListener('click', event => {
    if (event.target === modal) closeBookingDetails();
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && modal?.classList.contains('open')) {
      closeBookingDetails();
    }
  });

  // The existing app.js login flow calls loadMyBookings().
  // Its hidden result element changes after login, so refresh this page then.
  const legacyResult = document.getElementById('bookingsResult');
  if (legacyResult) {
    const observer = new MutationObserver(() => {
      if (state.user && state.accessToken && !state.signingOut) loadBookings();
    });
    observer.observe(legacyResult, { childList: true, subtree: true });
  }

  loadBookings();
})();
