
import {escapeHtml, timeMarkup} from './common.js';

const result = document.querySelector('#registration-result');
const error = document.querySelector('#registration-error');
const loadError = document.querySelector('#registration-load-error');
const gateway = document.querySelector('#registration-gateway');
const rows = document.querySelector('#registration-rows');
const table = document.querySelector('#registration-table');
const empty = document.querySelector('#registration-empty');

let catalogue = new Map();
let registrations = [];

let catalogueLoaded = false;
let loading = false;
let autoRegistering = false;

const readable = value =>
  String(value ?? 'Unavailable').replaceAll('_', ' ');

const capability = device =>
  device.kind === 'actuator'
    ? 'Manual ON / OFF'
    : `${readable(device.metric)}${device.unit ? ` (${device.unit})` : ''}`;

/**
 * Make an API request and validate the response.
 */
async function get(path) {
  const response = await fetch(`/api/v1${path}`, {
    signal: AbortSignal.timeout(8000)
  });

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    throw new Error(
      data?.error?.message || `Request failed (${response.status}).`
    );
  }

  if (data === null) {
    throw new Error('The server did not return device data.');
  }

  return data;
}

/**
 * Load all devices supported by the backend.
 */
async function loadCatalogue() {
  const data = await get('/devices/catalogue');

  if (!Array.isArray(data.devices)) {
    throw new Error('The device catalogue has an invalid format.');
  }

  catalogue = new Map(
    data.devices.map(device => [device.device_id, device])
  );

  catalogueLoaded = true;

  return data.devices;
}

/**
 * Get current saved registrations and Gateway state.
 */
async function loadRegistrations() {
  const data = await get('/registrations');

  if (!Array.isArray(data.registrations) || !data.gateway) {
    throw new Error('The registration response has an invalid format.');
  }

  registrations = data.registrations;

  renderRegistrations();

  const labels = {
    unknown:
      'Waiting for the Gateway to confirm saved registrations.',

    active:
      'The Gateway has recently confirmed the saved registrations.',

    unavailable:
      'Gateway activation is unavailable. Saved registrations are kept; admission will resume when the Gateway confirms them.'
  };

  gateway.textContent =
    labels[data.gateway.state] || 'Gateway activation is unknown.';

  return data;
}

/**
 * Display registration records and actual activation states.
 */
const activationLabels = {
  pending: 'Pending — waiting for Gateway activation',
  active: 'Active — admitted by Gateway',
  unavailable: 'Unavailable — Gateway activation not confirmed'
};

function renderRegistrations() {
  rows.innerHTML = registrations.map(registration => {
    const device =
      catalogue.get(registration.device_id) || registration;

    const activation =
      registration.activation || 'pending';

    return `
      <tr>
        <th scope="row">
          ${escapeHtml(registration.device_id)}
        </th>

        <td>
          ${escapeHtml(
            `${readable(registration.kind)} / ${readable(registration.device_type)}`
          )}
        </td>

        <td>
          ${escapeHtml(readable(device.room))}
        </td>

        <td>
          ${escapeHtml(capability(device))}
        </td>

        <td>
          ${timeMarkup(registration.registered_at)}
        </td>

        <td>
          <span class="registration-activation ${escapeHtml(activation)}">
            ${escapeHtml(
              activationLabels[activation] || 'Unknown'
            )}
          </span>
        </td>
      </tr>
    `;
  }).join('');

  table.hidden = registrations.length === 0;
  empty.hidden = registrations.length !== 0;
}

/**
 * Automatically register every supported device that is missing.
 *
 * Existing registrations are never deleted or recreated.
 * Requests are sent sequentially to avoid unnecessary database races.
 */
async function registerMissingDevices() {
  if (autoRegistering || !catalogueLoaded) return;

  autoRegistering = true;
  error.textContent = '';

  let registeredCount = 0;
  let existingCount = 0;
  const failures = [];

  try {
    result.textContent = 'Checking existing device registrations...';

    const current = await get('/registrations');

    const existingIds = new Set(
      current.registrations.map(item => item.device_id)
    );

    const devices = [...catalogue.values()];

    const missingDevices = devices.filter(
      device => !existingIds.has(device.device_id)
    );

    existingCount = devices.length - missingDevices.length;

    if (missingDevices.length === 0) {
      result.textContent =
        `All ${devices.length} supported devices are already registered. No duplicates created.`;
    } else {
      result.textContent =
        `Automatically registering ${missingDevices.length} missing devices...`;

      for (const device of missingDevices) {
        try {
          const response = await fetch('/api/v1/registrations', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json'
            },
            body: JSON.stringify({
              device_id: device.device_id
            }),
            signal: AbortSignal.timeout(8000)
          });

          const data = await response.json().catch(() => null);

          if (!response.ok) {
            throw new Error(
              data?.error?.message ||
              `Request failed (${response.status}).`
            );
          }

          if (
            !['registered', 'already_registered'].includes(data?.result) ||
            !data.registration
          ) {
            throw new Error('Unexpected registration response.');
          }

          if (data.result === 'registered') {
            registeredCount++;
          } else {
            existingCount++;
          }

        } catch (failure) {
          failures.push(
            `${device.device_id}: ${failure.message}`
          );
        }
      }
    }

    // Always reload the saved records after registration attempts.
    await loadRegistrations();

    if (failures.length > 0) {
      result.textContent =
        `${registeredCount} newly registered; ${existingCount} already registered. ${failures.length} devices could not be registered.`;

      error.textContent =
        `Registration errors: ${failures.join('; ')}`;

    } else if (missingDevices.length > 0) {
      result.textContent =
        `Automatic registration complete: ${registeredCount} newly registered and ${existingCount} already registered.`;

    }

  } catch (failure) {
    result.textContent = 'Automatic registration could not be completed.';

    error.textContent =
      `Registration error: ${failure.message}`;

  } finally {
    autoRegistering = false;
  }
}

/**
 * Refresh the saved registration list and Gateway status.
 */
async function refresh() {
  if (loading) return;

  loading = true;

  try {
    if (!catalogueLoaded) {
      await loadCatalogue();
    }

    await loadRegistrations();

    loadError.textContent = '';

  } catch (failure) {
    loadError.textContent =
      `Could not refresh registrations: ${failure.message}. Retrying automatically.`;
  } finally {
    loading = false;
  }
}

/**
 * Start automatic registration when the dashboard opens.
 */
async function initialize() {
  result.textContent = 'Discovering supported devices...';

  try {
    const devices = await loadCatalogue();

    result.textContent =
      `Found ${devices.length} supported devices. Checking registrations...`;

    await registerMissingDevices();

  } catch (failure) {
    result.textContent =
      'Could not discover supported devices.';

    error.textContent = failure.message;
  }

  await refresh();
}

// Start the registration process.
initialize();

// Keep Gateway activation and saved registrations up to date.
setInterval(refresh, 2000);

// Retry failed or incomplete automatic registrations periodically.
setInterval(() => {
  if (!autoRegistering && catalogueLoaded) {
    registerMissingDevices();
  }
}, 15000);
