(function () {
  "use strict";

  const searchForm = document.getElementById("manageBookingSearch");
  const referenceInput = document.getElementById("bookingReference");
  const findButton = document.getElementById("findBookingButton");
  const messageBox = document.getElementById("manageBookingMessage");
  const resultSection = document.getElementById("manageBookingResult");
  const cancelButton = document.getElementById("cancelManagedBooking");
  const confirmModal = document.getElementById("cancelBookingModal");
  const keepButton = document.getElementById("keepBookingButton");
  const confirmCancelButton = document.getElementById("confirmCancelBooking");

  let currentReference = null;
  let currentBooking = null;
  let isCancelling = false;

  function formatMoney(value) {
    const amount = Number(value);
    return Number.isFinite(amount)
      ? "$" + amount.toFixed(2)
      : "—";
  }

  function formatDate(value) {
    if (!value) return "—";

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleString([], {
      dateStyle: "medium",
      timeStyle: "short"
    });
  }

  function showMessage(title, description, type) {
    messageBox.hidden = false;
    messageBox.className = "manage-message glass";

    if (type === "error") {
      messageBox.classList.add("is-error");
    } else if (type === "success") {
      messageBox.classList.add("is-success");
    }

    messageBox.innerHTML = `
      <span class="section-kicker">${escapeHtml(type === "error" ? "BOOKING NOTICE" : "RESERVATION")}</span>
      <h3>${escapeHtml(title)}</h3>
      <p>${escapeHtml(description)}</p>
    `;

    resultSection.hidden = true;
  }

  function showSignInMessage() {
    showMessage(
      "Sign in to manage your booking",
      "Please sign in to the account that created this reservation.",
      "error"
    );

    const signInButton = document.createElement("button");
    signInButton.type = "button";
    signInButton.className = "primary-btn";
    signInButton.textContent = "Sign In";
    signInButton.style.marginTop = "18px";
    signInButton.addEventListener("click", function () {
      openModal("authModal");
    });

    messageBox.appendChild(signInButton);
  }

  function setSearching(searching) {
    findButton.disabled = searching;
    findButton.innerHTML = searching
      ? "<span>Searching...</span>"
      : "<span>Find Booking</span><span>→</span>";
  }

  function renderTickets(tickets) {
    const container = document.getElementById("manageTickets");

    if (!Array.isArray(tickets) || tickets.length === 0) {
      container.innerHTML = `
        <div class="manage-payment-empty">
          No ticket details were found for this reservation.
        </div>
      `;
      return;
    }

    container.innerHTML = tickets.map(function (ticket) {
      const passengerName = [
        ticket.first_name,
        ticket.last_name
      ].filter(Boolean).join(" ") || "Passenger";

      return `
        <article class="manage-ticket-card">
          <div class="manage-ticket-top">
            <span class="manage-flight-number">
              ${escapeHtml(ticket.flight_number || "Flight")}
            </span>
            <span class="manage-ticket-status">
              ${escapeHtml(ticket.status || "—")}
            </span>
          </div>

          <div class="manage-route">
            <div class="manage-route-point">
              <strong class="manage-airport">
                ${escapeHtml(ticket.departure_airport || "—")}
              </strong>
              <span class="manage-route-date">
                Departure<br>
                ${escapeHtml(formatDate(ticket.scheduled_departure))}
              </span>
            </div>

            <div class="manage-route-line"></div>

            <div class="manage-route-point">
              <strong class="manage-airport">
                ${escapeHtml(ticket.arrival_airport || "—")}
              </strong>
              <span class="manage-route-date">Arrival airport</span>
            </div>
          </div>

          <div class="manage-ticket-meta">
            <div>
              <span>Passenger</span>
              <strong>${escapeHtml(passengerName)}</strong>
            </div>
            <div>
              <span>Seat</span>
              <strong>${escapeHtml(ticket.seat_number || "—")}</strong>
            </div>
            <div>
              <span>Class</span>
              <strong>${escapeHtml(ticket.fare_class || "—")}</strong>
            </div>
            <div>
              <span>Ticket price</span>
              <strong>${escapeHtml(formatMoney(ticket.price))}</strong>
            </div>
          </div>
        </article>
      `;
    }).join("");
  }

  function renderPayment(payment) {
    const container = document.getElementById("managePayment");

    if (!payment) {
      container.innerHTML = `
        <div class="manage-payment-empty">
          No payment record is currently available for this booking.
        </div>
      `;
      return;
    }

    const fields = [
      ["Amount", formatMoney(payment.amount)],
      ["Payment method", payment.payment_method || "—"],
      ["Payment date", formatDate(payment.payment_date)],
      ["Payment status", payment.status || "—"],
      ["Transaction reference", payment.transaction_ref || "—"]
    ];

    container.innerHTML = fields.map(function (field) {
      return `
        <div class="manage-payment-item">
          <span>${escapeHtml(field[0])}</span>
          <strong>${escapeHtml(field[1])}</strong>
        </div>
      `;
    }).join("");
  }

  function renderBooking(booking) {
    currentBooking = booking;
    currentReference = booking.booking_reference;

    document.getElementById("manageBookingReference").textContent =
      "Reference: " + (booking.booking_reference || "—");

    document.getElementById("manageBookingDate").textContent =
      formatDate(booking.booking_date);

    document.getElementById("manageBookingTotal").textContent =
      formatMoney(booking.total_amount);

    const tickets = Array.isArray(booking.tickets) ? booking.tickets : [];

    document.getElementById("manageBookingPassengers").textContent =
      String(tickets.length);

    const status = String(booking.status || "unknown").toLowerCase();
    const statusElement = document.getElementById("manageBookingStatus");

    statusElement.textContent = status;
    statusElement.className = "manage-status";

    if (status === "confirmed") {
      statusElement.classList.add("is-confirmed");
    } else if (status === "cancelled") {
      statusElement.classList.add("is-cancelled");
    }

    renderTickets(tickets);
    renderPayment(booking.payment);

    const actionDescription =
      document.getElementById("manageActionDescription");

    if (status === "confirmed") {
      cancelButton.disabled = false;
      actionDescription.textContent =
        "You can cancel this confirmed reservation. Please review the confirmation before proceeding.";
    } else {
      cancelButton.disabled = true;
      actionDescription.textContent =
        "Cancellation is unavailable for this reservation because its current status is " + status + ".";
    }

    messageBox.hidden = true;
    resultSection.hidden = false;
  }

  async function loadBooking(reference, options) {
    const quiet = Boolean(options && options.quiet);

    if (!quiet) {
      showMessage(
        "Looking up your reservation",
        "Please wait while we retrieve your booking details.",
        "loading"
      );
    }

    setSearching(true);

    try {
      if (!state.accessToken) {
        const refreshed = await refreshAccessToken();

        if (!refreshed || !state.accessToken) {
          showSignInMessage();
          return;
        }
      }

      const booking = await api(
        "/api/bookings/" + encodeURIComponent(reference)
      );

      if (!booking || typeof booking !== "object") {
        throw new Error("The booking response was invalid.");
      }

      renderBooking(booking);
    } catch (error) {
      if (quiet) {
        showMessage(
          "Booking updated, but details could not be refreshed",
          error.message || "Please search for the booking again.",
          "error"
        );
      } else {
        showMessage(
          "Booking not found",
          error.message || "We could not retrieve this reservation. Check the reference and try again.",
          "error"
        );
      }
    } finally {
      setSearching(false);
    }
  }

  function openCancelModal() {
    if (!currentBooking || currentBooking.status !== "confirmed") {
      return;
    }

    confirmModal.classList.add("open");
    confirmModal.setAttribute("aria-hidden", "false");
  }

  function closeCancelModal() {
    confirmModal.classList.remove("open");
    confirmModal.setAttribute("aria-hidden", "true");
  }

  async function cancelBooking() {
    if (!currentReference || isCancelling) return;
    if (!currentBooking || currentBooking.status !== "confirmed") return;

    isCancelling = true;
    confirmCancelButton.disabled = true;
    confirmCancelButton.textContent = "Cancelling...";

    try {
      await api(
        "/api/bookings/" + encodeURIComponent(currentReference) + "/cancel",
        { method: "POST" }
      );

      closeCancelModal();

      await loadBooking(currentReference, { quiet: true });

      if (currentBooking && currentBooking.status === "cancelled") {
        showMessage(
          "Booking cancelled successfully",
          "Your reservation and its tickets have been cancelled. Check the payment section for the latest demo payment status.",
          "success"
        );
        resultSection.hidden = false;
      }
    } catch (error) {
      closeCancelModal();

      showMessage(
        "Cancellation unsuccessful",
        error.message || "We could not cancel this reservation. Please try again.",
        "error"
      );
    } finally {
      isCancelling = false;
      confirmCancelButton.disabled = false;
      confirmCancelButton.textContent = "Yes, Cancel Booking";
    }
  }

  searchForm.addEventListener("submit", function (event) {
    event.preventDefault();

    const reference = referenceInput.value.trim().toUpperCase();

    if (!reference) {
      showMessage(
        "Enter a booking reference",
        "Please enter the reference from your booking confirmation.",
        "error"
      );
      return;
    }

    referenceInput.value = reference;
    loadBooking(reference);
  });

  cancelButton.addEventListener("click", openCancelModal);
  keepButton.addEventListener("click", closeCancelModal);
  confirmCancelButton.addEventListener("click", cancelBooking);

  confirmModal.addEventListener("click", function (event) {
    if (event.target === confirmModal) {
      closeCancelModal();
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && confirmModal.classList.contains("open")) {
      closeCancelModal();
    }
  });

})();
