
import { get, post } from './http.js';
import { escapeHtml, timeMarkup } from './common.js';

const shipmentInput = document.querySelector('#shipment-id');
const refreshButton = document.querySelector('#shipment-refresh');
const temperatureElement = document.querySelector('#shipment-temperature');
const statusElement = document.querySelector('#shipment-link-state');
const sourceElement = document.querySelector('#shipment-source');
const timestampElement = document.querySelector('#shipment-time');
const historyElement = document.querySelector('#shipment-history');
const releaseForm = document.querySelector('#shipment-release-form');
const releaseResult = document.querySelector('#shipment-release-result');
const shipmentError = document.querySelector('#shipment-error');

const staleAlertElement = document.querySelector('#shipment-stale-alert');
const lockStatusElement = document.querySelector('#shipment-lock-status');

function shipmentId() {
  return shipmentInput.value.trim();
}

function showError(message) {
  shipmentError.textContent = message;
}

function renderTelemetry(data) {
  const event = data?.item;

  if (!event) {
    temperatureElement.innerHTML =
      '<p>No temperature readings are available for this shipment.</p>';
    return;
  }

  const needsRefrigeration =
    event.processing_status === 'refrigeration_required';

  temperatureElement.innerHTML = `
    <dl class="shipment-telemetry">
      <div>
        <dt>Shipment ID</dt>
        <dd>${escapeHtml(event.shipment_id ?? 'Unavailable')}</dd>
      </div>
      <div class="shipment-reading">
        <dt>Latest temperature</dt>
        <dd>
          ${escapeHtml(event.numeric_value ?? 'Unavailable')}
          ${escapeHtml(event.unit ?? '')}
        </dd>
      </div>
      <div>
        <dt>Refrigeration status</dt>
        <dd class="${needsRefrigeration ? 'shipment-stale' : 'shipment-fresh'}">
          <strong>
            ${needsRefrigeration ? 'Refrigeration required' : 'Normal'}
          </strong>
        </dd>
      </div>
      <div>
        <dt>Source event ID</dt>
        <dd><code>${escapeHtml(event.event_id ?? 'Unavailable')}</code></dd>
      </div>
      <div>
        <dt>Observed at</dt>
        <dd>${timeMarkup(event.observed_at)}</dd>
      </div>
    </dl>
  `;
}

function renderState(data) {
  const state = data?.item;

  if (!state) {
    statusElement.textContent = 'UNAVAILABLE';
    statusElement.className = 'status unknown';

    sourceElement.textContent = 'No communication-state event found.';
    timestampElement.textContent = 'Unavailable';

    staleAlertElement.hidden = false;
    staleAlertElement.textContent =
      'COMMUNICATION UNAVAILABLE: Shipment state cannot be verified. Lock release is denied.';

    lockStatusElement.textContent =
      'DENIED — communication state unavailable';

    lockStatusElement.className = 'shipment-stale';

    return;
  }

  const isFresh = state.link_state === 'fresh';

  statusElement.textContent =
    String(state.link_state ?? 'unknown').toUpperCase();

  statusElement.className = `status ${
    isFresh ? 'shipment-fresh' : 'shipment-stale'
  }`;

  sourceElement.innerHTML =
    `<code>${escapeHtml(state.event_id ?? 'Unavailable')}</code>`;

  timestampElement.innerHTML = timeMarkup(state.last_state_time);

  if (!isFresh) {
    staleAlertElement.hidden = false;
    staleAlertElement.textContent =
      'STALE COMMUNICATION ALERT: Shipment communication is stale. New lock-release requests are denied.';

    lockStatusElement.textContent =
      'DENIED — stale communication';

    lockStatusElement.className = 'shipment-stale';
  } else {
    staleAlertElement.hidden = true;
    staleAlertElement.textContent = '';

    lockStatusElement.textContent =
      'Not checked — communication is fresh';

    lockStatusElement.className = 'shipment-fresh';
  }
}

function renderHistory(data) {
  const items = data?.items ?? [];

  if (!items.length) {
    historyElement.innerHTML =
      '<p>No communication-state history available.</p>';
    return;
  }

  historyElement.innerHTML = `
    <div class="table-wrap shipment-history-table">
      <table>
        <thead>
          <tr>
            <th scope="col">Event ID</th>
            <th scope="col">Communication state</th>
            <th scope="col">Last state time</th>
          </tr>
        </thead>
        <tbody>
          ${items.map(event => `
            <tr>
              <td><code>${escapeHtml(event.event_id)}</code></td>
              <td>
                <strong class="${
                  event.link_state === 'fresh'
                    ? 'shipment-fresh'
                    : 'shipment-stale'
                }">
                  ${escapeHtml(event.link_state)}
                </strong>
              </td>
              <td>${timeMarkup(event.last_state_time)}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    </div>
  `;
}

async function latestTemperature(encodedId) {
  const latest = await get(`/shipments/${encodedId}/latest`);

  if (!latest?.item || latest.item.sensor_field === 'container_temperature') {
    return latest;
  }

  const history = await get(`/shipments/${encodedId}/history`, {
    limit: 1000
  });

  const temperatures = (history?.items ?? []).filter(
    event => event.sensor_field === 'container_temperature'
  );

  return { item: temperatures.at(-1) ?? null };
}

async function refreshShipment() {
  const id = shipmentId();

  if (!id) {
    showError('Please enter a shipment ID.');
    shipmentInput.focus();
    return;
  }

  refreshButton.disabled = true;
  refreshButton.textContent = 'Refreshing…';
  showError('');

  try {
    const encodedId = encodeURIComponent(id);

    const [telemetry, state, history] = await Promise.all([
      latestTemperature(encodedId),
      get(`/shipments/${encodedId}/state/latest`),
      get(`/shipments/${encodedId}/state/history`, { limit: 100 })
    ]);

    renderTelemetry(telemetry);
    renderState(state);
    renderHistory(history);
  } catch (error) {
    showError(error.message || 'Unable to retrieve shipment information.');
  } finally {
    refreshButton.disabled = false;
    refreshButton.textContent = 'Refresh shipment';
  }
}

releaseForm.addEventListener('submit', async event => {
  event.preventDefault();

  const id = shipmentId();

  const destination =
    document.querySelector('#shipment-destination').value.trim();

  const role =
    document.querySelector('#shipment-role').value.trim();

  const button = releaseForm.querySelector('button');

  if (!id || !destination || !role) {
    releaseResult.textContent = 'Please complete all release fields.';
    return;
  }

  button.disabled = true;
  releaseResult.textContent = 'Checking release conditions…';
  releaseResult.className = '';

  try {
    const result = await post(
      `/shipments/${encodeURIComponent(id)}/release`,
      {
        destination_code: destination,
        role
      }
    );

    const released = result.release_status === 'released';

    releaseResult.className = released
      ? 'shipment-fresh'
      : 'shipment-stale';

    lockStatusElement.textContent = released
      ? 'RELEASE AUTHORIZED'
      : `DENIED — ${result.reason ?? 'release conditions not satisfied'}`;

    lockStatusElement.className = released
      ? 'shipment-fresh'
      : 'shipment-stale';

    releaseResult.innerHTML = `
      <strong>Release ${released ? 'AUTHORIZED' : 'DENIED'}</strong>
      <p>${escapeHtml(result.message ?? '')}</p>
      <p>Reason: ${escapeHtml(result.reason ?? 'Unavailable')}</p>
      ${
        result.source_event_id
          ? `<p>Source event: <code>${escapeHtml(result.source_event_id)}</code></p>`
          : ''
      }
      ${
        result.last_state_time
          ? `<p>Last state time: ${timeMarkup(result.last_state_time)}</p>`
          : ''
      }
      ${
        result.authorization_event_id
          ? `<p>Authorization event: <code>${escapeHtml(result.authorization_event_id)}</code></p>`
          : ''
      }
    `;
  } catch (error) {
    releaseResult.textContent =
      error.message || 'Unable to check shipment release.';

    releaseResult.className = 'shipment-stale';

    lockStatusElement.textContent =
      'UNCONFIRMED — release check failed';

    lockStatusElement.className = 'shipment-stale';
  } finally {
    button.disabled = false;
  }
});

refreshButton.addEventListener('click', refreshShipment);

shipmentInput.addEventListener('keydown', event => {
  if (event.key === 'Enter') {
    event.preventDefault();
    refreshShipment();
  }
});

refreshShipment();
