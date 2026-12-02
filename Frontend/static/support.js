(function () {
  'use strict';

  const root = document.getElementById('customerSupportPage');
  if (!root) return;

  const $ = (selector) => document.querySelector(selector);

  const form = $('#supportCreateForm');
  const ticketList = $('#supportTicketList');
  const conversation = $('#supportConversationPanel');
  const messageList = $('#supportMessageList');
  const replyForm = $('#supportReplyForm');
  const signInMessage = $('#supportSignInMessage');

  let tickets = [];
  let selectedId = null;
  let loading = false;
  let requestVersion = 0;

  function safe(value) {
    return escapeHtml(value == null ? '' : String(value));
  }

  function formatDate(value) {
    if (!value) return 'Date unavailable';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return 'Date unavailable';
    return date.toLocaleString([], {
      dateStyle: 'medium',
      timeStyle: 'short'
    });
  }

  function statusLabel(value) {
    return String(value || 'open')
      .replace(/_/g, ' ')
      .replace(/\b\w/g, letter => letter.toUpperCase());
  }

  function showFeedback(element, message, error = false) {
    if (!element) return;
    element.textContent = message;
    element.style.color = error ? '#ff8585' : '#aaa';
  }

  function showSignedOut() {
    requestVersion++;
    loading = false;
    tickets = [];
    selectedId = null;

    root.hidden = true;
    conversation.hidden = true;
    signInMessage.hidden = false;

    ticketList.replaceChildren();
    messageList.replaceChildren();

    form.reset();
    replyForm.reset();

    showFeedback($('#supportFormFeedback'), '');
    showFeedback($('#supportReplyFeedback'), '');
  }

  function showSignedIn() {
    root.hidden = false;
    signInMessage.hidden = true;
  }

  function renderTickets() {
    if (!tickets.length) {
      ticketList.innerHTML = `
        <div class="support-empty">
          <strong>No support requests yet.</strong><br>
          When you submit a request, it will appear here.
        </div>
      `;
      return;
    }

    ticketList.innerHTML = tickets.map(ticket => {
      const id = Number(ticket.support_request_id);
      const status = String(ticket.status || 'open');
      const cssStatus = ['open', 'in_progress', 'resolved', 'closed'].includes(status)
        ? status
        : 'open';

      return `
        <article class="support-ticket-card ${id === selectedId ? 'selected' : ''}"
                 data-ticket-id="${id}" tabindex="0" role="button"
                 aria-label="Open support request ${id}">
          <div class="support-ticket-top">
            <span class="support-ticket-category">
              ${safe(ticket.category)}
            </span>
            <span class="support-status ${cssStatus}">
              ${safe(statusLabel(status))}
            </span>
          </div>
          <h3>${safe(ticket.subject)}</h3>
          <p>${safe(ticket.description)}</p>
          <div class="support-ticket-bottom">
            <span class="support-ticket-id">Request #${id}</span>
            <span class="support-ticket-date">${safe(formatDate(ticket.updated_at))}</span>
          </div>
        </article>
      `;
    }).join('');
  }

  async function loadTickets() {
    if (loading || !state.accessToken || state.signingOut) return;

    loading = true;
    const version = ++requestVersion;

    ticketList.innerHTML = '<div class="support-loading">Loading your requests...</div>';

    try {
      const data = await api('/api/support/requests');

      if (version !== requestVersion || state.signingOut) return;

      tickets = Array.isArray(data.requests) ? data.requests : [];
      renderTickets();

      if (selectedId && tickets.some(ticket =>
        Number(ticket.support_request_id) === Number(selectedId))) {
        await loadTicket(selectedId);
      } else {
        selectedId = null;
        conversation.hidden = true;
      }
    } catch (error) {
      if (version !== requestVersion || state.signingOut) return;

      ticketList.innerHTML = `
        <div class="support-empty">
          Could not load your requests: ${safe(error.message)}
        </div>
      `;
    } finally {
      if (version === requestVersion) loading = false;
    }
  }

  function renderMessages(messages) {
    if (!messages.length) {
      messageList.innerHTML = `
        <div class="support-empty">No messages are available for this request.</div>
      `;
      return;
    }

    messageList.innerHTML = messages.map(message => {
      const role = message.sender_role === 'admin' ? 'admin' : 'customer';
      const sender = role === 'admin' ? 'SkyReserve Support' : 'You';

      return `
        <article class="support-message ${role}">
          <div class="support-message-heading">
            <strong>${sender}</strong>
            <span>${safe(formatDate(message.created_at))}</span>
          </div>
          <p>${safe(message.message)}</p>
        </article>
      `;
    }).join('');

    messageList.scrollTop = messageList.scrollHeight;
  }

  async function loadTicket(id) {
    if (!state.accessToken || state.signingOut) return;

    selectedId = Number(id);
    const version = requestVersion;

    renderTickets();
    conversation.hidden = false;
    messageList.innerHTML = '<div class="support-loading">Loading conversation...</div>';

    try {
      const data = await api(`/api/support/requests/${selectedId}`);

      if (version !== requestVersion || state.signingOut ||
          Number(selectedId) !== Number(id)) return;

      const request = data.request;
      const messages = Array.isArray(data.messages) ? data.messages : [];

      $('#supportConversationTitle').textContent = request.subject || 'Support request';
      $('#supportConversationMeta').textContent =
        `Request #${request.support_request_id} · ${statusLabel(request.status)} · ${formatDate(request.created_at)}`;

      renderMessages(messages);

      const closed = String(request.status || '').toLowerCase() === 'closed';
      replyForm.hidden = closed;
      showFeedback(
        $('#supportReplyFeedback'),
        closed ? 'This request is closed and cannot receive further replies.' : ''
      );

      conversation.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    } catch (error) {
      if (version !== requestVersion || state.signingOut) return;

      messageList.innerHTML = `
        <div class="support-empty">
          Could not load this conversation: ${safe(error.message)}
        </div>
      `;
    }
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();

    if (!state.accessToken || state.signingOut) return;

    const button = $('#supportCreateButton');
    const feedback = $('#supportFormFeedback');

    const payload = {
      category: $('#supportCategory').value,
      subject: $('#supportSubject').value.trim(),
      description: $('#supportDescription').value.trim()
    };

    const bookingValue = $('#supportBookingId').value.trim();
    const passengerValue = $('#supportPassengerId').value.trim();

    if (bookingValue) payload.booking_id = Number(bookingValue);
    if (passengerValue) payload.passenger_id = Number(passengerValue);

    if (!payload.subject || !payload.description) {
      showFeedback(feedback, 'Please complete the subject and description.', true);
      return;
    }

    if ((bookingValue && (!Number.isSafeInteger(payload.booking_id) || payload.booking_id < 1)) ||
        (passengerValue && (!Number.isSafeInteger(payload.passenger_id) || payload.passenger_id < 1))) {
      showFeedback(feedback, 'Booking and passenger IDs must be positive whole numbers.', true);
      return;
    }

    button.disabled = true;
    showFeedback(feedback, 'Submitting your request...');

    try {
      const data = await api('/api/support/requests', {
        method: 'POST',
        body: JSON.stringify(payload)
      });

      form.reset();
      selectedId = Number(data.support_request_id);
      showFeedback(feedback, 'Your request has been submitted successfully.');

      await loadTickets();

      if (selectedId) {
        await loadTicket(selectedId);
      }
    } catch (error) {
      showFeedback(feedback, error.message, true);
    } finally {
      button.disabled = false;
    }
  });

  ticketList.addEventListener('click', event => {
    const card = event.target.closest('[data-ticket-id]');
    if (card) loadTicket(Number(card.dataset.ticketId));
  });

  ticketList.addEventListener('keydown', event => {
    if (event.key !== 'Enter' && event.key !== ' ') return;

    const card = event.target.closest('[data-ticket-id]');
    if (!card) return;

    event.preventDefault();
    loadTicket(Number(card.dataset.ticketId));
  });

  replyForm.addEventListener('submit', async event => {
    event.preventDefault();

    if (!selectedId || !state.accessToken || state.signingOut) return;

    const textarea = $('#supportReplyMessage');
    const button = $('#supportReplyButton');
    const message = textarea.value.trim();

    if (!message) {
      showFeedback($('#supportReplyFeedback'), 'Please enter a message.', true);
      return;
    }

    button.disabled = true;
    showFeedback($('#supportReplyFeedback'), 'Sending your reply...');

    try {
      await api(`/api/support/requests/${selectedId}/messages`, {
        method: 'POST',
        body: JSON.stringify({ message })
      });

      textarea.value = '';
      showFeedback($('#supportReplyFeedback'), 'Reply sent successfully.');

      await loadTickets();
      await loadTicket(selectedId);
    } catch (error) {
      showFeedback($('#supportReplyFeedback'), error.message, true);
    } finally {
      button.disabled = false;
    }
  });

  $('#supportRefresh').addEventListener('click', () => {
    if (!loading) loadTickets();
  });

  $('#supportCloseConversation').addEventListener('click', () => {
    selectedId = null;
    conversation.hidden = true;
    renderTickets();
  });

  $('#supportOpenSignIn').addEventListener('click', () => {
    $('#openAuth')?.click();
  });

  document.addEventListener('skyreserve:signed-in', () => {
    showSignedIn();
    loadTickets();
  });

  document.addEventListener('skyreserve:signed-out', showSignedOut);

  // app.js restores existing sessions asynchronously during boot.
  // Wait for that process without modifying the authentication system.
  async function initialize() {
    for (let attempt = 0; attempt < 100; attempt++) {
      if (state.signingOut) {
        showSignedOut();
        return;
      }

      if (state.accessToken && state.user) {
        showSignedIn();
        await loadTickets();
        return;
      }

      await new Promise(resolve => setTimeout(resolve, 100));
    }

    showSignedOut();
  }

  initialize();
})();
