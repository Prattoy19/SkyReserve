(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);

  let passengers = [];
  let editingPassenger = null;
  let profileLoadVersion = 0;

  function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;"
    })[char]);
  }

  function showMessage(id, message, error = false) {
    const element = $(id);
    if (!element) return;
    element.textContent = message;
    element.classList.toggle("error", error);
  }

  function normalizeDate(value) {
    if (!value) return "";
    const text = String(value);
    if (/^\d{4}-\d{2}-\d{2}/.test(text)) return text.slice(0, 10);

    const parsed = new Date(text);
    return Number.isNaN(parsed.getTime())
      ? ""
      : parsed.toISOString().slice(0, 10);
  }

  function displayAccount(user) {
    $("profileAccountMessage").hidden = true;
    $("profileAccountDetails").hidden = false;

    $("profileUsername").textContent = user.username || "—";
    $("profileEmail").textContent = user.email || "—";
    $("profileRole").textContent = user.role
      ? user.role.charAt(0).toUpperCase() + user.role.slice(1)
      : "—";
    $("profileEmailVerified").textContent =
      user.email_verified ? "Verified" : "Not verified";

    $("profileAccountStatus").textContent = "Signed in";
  }

  function renderPassengers() {
    const container = $("passengerList");

    if (!passengers.length) {
      container.innerHTML = `
        <div class="profile-card glass">
          <p>You haven't saved any passengers yet. Add a passenger to get started.</p>
        </div>`;
      return;
    }

    container.innerHTML = passengers.map((passenger) => {
      const fullName = `${passenger.first_name} ${passenger.last_name}`;
      const passport = String(passenger.passport_no || "");
      const maskedPassport = passport.length > 4
        ? `${"•".repeat(Math.min(passport.length - 4, 12))}${passport.slice(-4)}`
        : passport;

      return `
        <article class="profile-passenger-card glass">
          <div class="profile-passenger-main">
            <div>
              <span class="section-kicker">SAVED PASSENGER</span>
              <h3>${escapeHTML(fullName)}</h3>
            </div>
            <span class="profile-status">
              ${passenger.has_tickets ? "Ticket linked" : "No linked tickets"}
            </span>
          </div>

          <div class="profile-passenger-details">
            <div><span>Email</span><strong>${escapeHTML(passenger.email || "—")}</strong></div>
            <div><span>Phone</span><strong>${escapeHTML(passenger.phone || "—")}</strong></div>
            <div><span>Passport</span><strong>${escapeHTML(maskedPassport)}</strong></div>
            <div><span>Date of Birth</span><strong>${escapeHTML(normalizeDate(passenger.date_of_birth) || "—")}</strong></div>
          </div>

          ${passenger.has_tickets ? `
            <p class="profile-ticket-note">
              Identity details are locked because this passenger has existing tickets.
            </p>` : ""}

          <div class="profile-passenger-actions">
            <button class="secondary-btn" type="button"
                    data-action="edit" data-id="${Number(passenger.passenger_id)}">
              Edit
            </button>
            <button class="secondary-btn" type="button"
                    data-action="delete" data-id="${Number(passenger.passenger_id)}">
              Delete
            </button>
          </div>
        </article>`;
    }).join("");
  }

  async function loadPassengers(version = profileLoadVersion) {
    if (state.signingOut || version !== profileLoadVersion) return;

    showMessage("passengerMessage", "Loading your saved passengers...");
    $("passengerList").innerHTML = "";

    try {
      const result = await api("/api/passengers/me");

      if (version !== profileLoadVersion || state.signingOut) return;

      passengers = Array.isArray(result) ? result : [];
      renderPassengers();
      $("passengerMessage").hidden = true;
    } catch (error) {
      if (version !== profileLoadVersion || state.signingOut) return;
      showMessage("passengerMessage", error.message, true);
    }
  }
  function resetPassengerForm() {
    $("passengerForm").reset();
    $("passengerId").value = "";
    $("passengerFormTitle").textContent = "Add Passenger";
    $("savePassengerButton").querySelector("span").textContent = "Save Passenger";

    [
      "passengerFirstName",
      "passengerLastName",
      "passengerPassport",
      "passengerDateOfBirth"
    ].forEach((id) => {
      $(id).disabled = false;
    });

    $("passengerIdentityNotice").textContent =
      "Enter the passenger's details exactly as they appear on their travel documents.";

    editingPassenger = null;
  }

  function openPassengerForm(passenger = null) {
    resetPassengerForm();

    if (passenger) {
      editingPassenger = passenger;
      $("passengerId").value = passenger.passenger_id;
      $("passengerFormTitle").textContent = "Edit Passenger";
      $("savePassengerButton").querySelector("span").textContent = "Update Passenger";

      $("passengerFirstName").value = passenger.first_name || "";
      $("passengerLastName").value = passenger.last_name || "";
      $("passengerEmail").value = passenger.email || "";
      $("passengerPhone").value = passenger.phone || "";
      $("passengerPassport").value = passenger.passport_no || "";
      $("passengerDateOfBirth").value = normalizeDate(passenger.date_of_birth);

      if (passenger.has_tickets) {
        [
          "passengerFirstName",
          "passengerLastName",
          "passengerPassport",
          "passengerDateOfBirth"
        ].forEach((id) => {
          $(id).disabled = true;
        });

        $("passengerIdentityNotice").textContent =
          "Name, passport number, and date of birth cannot be changed because this passenger has existing tickets. Email and phone can still be updated.";
      }
    }

    $("passengerFormPanel").hidden = false;
    $("passengerFormPanel").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function closePassengerForm() {
    $("passengerFormPanel").hidden = true;
    resetPassengerForm();
  }

  $("addPassengerButton").addEventListener("click", () => {
    openPassengerForm();
  });

  $("cancelPassengerForm").addEventListener("click", closePassengerForm);
  $("cancelPassengerFormFooter").addEventListener("click", closePassengerForm);

  $("passengerList").addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;

    const id = Number(button.dataset.id);
    const passenger = passengers.find((item) => Number(item.passenger_id) === id);
    if (!passenger) return;

    if (button.dataset.action === "edit") {
      openPassengerForm(passenger);
      return;
    }

    if (button.dataset.action === "delete") {
      const confirmed = window.confirm(
        `Delete the saved passenger "${passenger.first_name} ${passenger.last_name}"?`
      );
      if (!confirmed) return;

      button.disabled = true;

      try {
        const result = await api(`/api/passengers/${id}`, {
          method: "DELETE"
        });
        toast(result.message || "Passenger deleted successfully.");
        await loadPassengers();
      } catch (error) {
        toast(error.message, true);
        button.disabled = false;
      }
    }
  });

  $("passengerForm").addEventListener("submit", async (event) => {
    event.preventDefault();

    const payload = {
      first_name: $("passengerFirstName").value.trim(),
      last_name: $("passengerLastName").value.trim(),
      email: $("passengerEmail").value.trim(),
      phone: $("passengerPhone").value.trim(),
      passport_no: $("passengerPassport").value.trim(),
      date_of_birth: $("passengerDateOfBirth").value
    };

    const passengerId = $("passengerId").value;
    const saveButton = $("savePassengerButton");
    saveButton.disabled = true;

    try {
      const result = await api(
        passengerId
          ? `/api/passengers/${encodeURIComponent(passengerId)}`
          : "/api/passengers",
        {
          method: passengerId ? "PUT" : "POST",
          body: JSON.stringify(payload)
        }
      );

      toast(passengerId
        ? "Passenger updated successfully."
        : "Passenger added successfully.");

      closePassengerForm();
      await loadPassengers();
    } catch (error) {
      toast(error.message, true);
    } finally {
      saveButton.disabled = false;
    }
  });

  $("profilePasswordHelp").addEventListener("click", () => {
    if (state.user?.email) {
      $("resetEmail").value = state.user.email;
    }

    openModal("authModal");
    switchAuthPane("forgot");
  });

  async function initializeProfile() {
    const version = ++profileLoadVersion;
    $("profileAccountStatus").textContent = "Loading...";

    try {
      if (state.signingOut) return;

      if (!state.accessToken) {
        const refreshed = await refreshAccessToken();

        if (version !== profileLoadVersion || state.signingOut) return;

        if (!refreshed) {
          $("profileAccountStatus").textContent = "Sign in required";
          showMessage(
            "profileAccountMessage",
            "Please sign in to view your account information.",
            true
          );
          showMessage(
            "passengerMessage",
            "Please sign in to view your saved passengers.",
            true
          );
          openModal("authModal");
          switchAuthPane("login");
          return;
        }
      }

      if (!state.user) {
        state.user = await api("/api/auth/me");
      }

      if (version !== profileLoadVersion || state.signingOut) return;

      displayAccount(state.user);
      await loadPassengers(version);
    } catch (error) {
      if (version !== profileLoadVersion || state.signingOut) return;
      $("profileAccountStatus").textContent = "Unavailable";
      showMessage("profileAccountMessage", error.message, true);
      showMessage("passengerMessage", "Unable to load saved passengers.", true);
    }
  }

  document.addEventListener("skyreserve:signed-in", (event) => {
    const user = event.detail?.user || state.user;

    if (!user || !state.accessToken || state.signingOut) return;

    const version = ++profileLoadVersion;
    state.user = user;

    displayAccount(user);
    $("passengerList").innerHTML = "";
    loadPassengers(version);
  });

  document.addEventListener("skyreserve:signed-out", () => {
    ++profileLoadVersion;
    passengers = [];
    editingPassenger = null;

    $("profileAccountStatus").textContent = "Signed out";
    $("profileAccountDetails").hidden = true;
    showMessage(
      "profileAccountMessage",
      "Please sign in to view your account information."
    );
    showMessage(
      "passengerMessage",
      "Please sign in to view your saved passengers."
    );

    $("passengerList").innerHTML = "";
    $("passengerFormPanel").hidden = true;
  });
  initializeProfile();
})();
