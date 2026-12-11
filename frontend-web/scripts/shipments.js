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

function shipmentId() {
  return shipmentInput.value.trim();
}

function showError(message) {
  shipmentError.textContent = message;
}

function renderTelemetry(data) {
  const event = data?.item;

  if (!event) {
    temperatureElement.textContent = 'No numeric shipment readings available.';
    return;
  }

  temperatureElement.innerHTML = `
    <p class="status">${escapeHtml(event.numeric_value)} ${escapeHtml(event.unit)}</p>
    <p>Metric: ${escapeHtml(event.sensor_field)}</p>
    <p>Processing status: ${escapeHtml(event.processing_status)}</p>
    <p>Event ID: <code>${escapeHtml(event.event_id)}</code></p>
    <p>Observed: ${timeMarkup(event.observed_at)}</p>
  `;
}

function renderState(data) {
  const state = data?.item;

  if (!state) {
    statusElement.textContent = 'Unavailable';
    statusElement.className = 'status unknown';
    sourceElement.textContent = 'No communication-state event found.';
    timestampElement.textContent = 'Unavailable';
    return;
  }

  const stale = state.link_state !== 'fresh';

  statusElement.textContent = state.link_state.toUpperCase();
  statusElement.className = `status ${stale ? 'true' : 'false'}`;

  sourceElement.innerHTML = `
    <code>${escapeHtml(state.event_id)}</code>
  `;

  timestampElement.innerHTML = timeMarkup(state.last_state_time);
}

function renderHistory(data) {
  const items = data?.items || [];

  if (!items.length) {
    historyElement.innerHTML = '<p>No shipment state history available.</p>';
    return;
  }

  historyElement.innerHTML = `
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Event ID</th>
            <th>Communication state</th>
            <th>Last state time</th>
          </tr>
        </thead>
        <tbody>
          ${items.map(event => `
            <tr>
              <td><code>${escapeHtml(event.event_id)}</code></td>
              <td>
                <strong class="${event.link_state === 'fresh' ? 'shipment-fresh' : 'shipment-stale'}">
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

async function refreshShipment() {
  const id = shipmentId();

  if (!id) {
    showError('Please enter a shipment ID.');
    return;
  }

  refreshButton.disabled = true;
  showError('');

  try {
    const [telemetry, state, history] = await Promise.all([
      get(`/shipments/${encodeURIComponent(id)}/latest`),
      get(`/shipments/${encodeURIComponent(id)}/state/latest`),
      get(`/shipments/${encodeURIComponent(id)}/state/history`, { limit: 100 })
    ]);

    renderTelemetry(telemetry);
    renderState(state);
    renderHistory(history);
  } catch (error) {
    showError(error.message || 'Unable to retrieve shipment information.');
  } finally {
    refreshButton.disabled = false;
  }
}

releaseForm.addEventListener('submit', async event => {
  event.preventDefault();

  const id = shipmentId();
  const destination = document.querySelector('#shipment-destination').value.trim();
  const role = document.querySelector('#shipment-role').value.trim();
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

    releaseResult.className = released ? 'shipment-fresh' : 'shipment-stale';
    releaseResult.innerHTML = `
      <strong>Release ${released ? 'AUTHORIZED' : 'DENIED'}</strong>
      <p>${escapeHtml(result.message)}</p>
      <p>Reason: ${escapeHtml(result.reason)}</p>
      ${result.source_event_id
        ? `<p>Source event: <code>${escapeHtml(result.source_event_id)}</code></p>`
        : ''}
      ${result.last_state_time
        ? `<p>Last state time: ${timeMarkup(result.last_state_time)}</p>`
        : ''}
      ${result.authorization_event_id
        ? `<p>Authorization event: <code>${escapeHtml(result.authorization_event_id)}</code></p>`
        : ''}
    `;
  } catch (error) {
    releaseResult.textContent =
      error.message || 'Unable to check shipment release.';
    releaseResult.className = 'shipment-stale';
  } finally {
    button.disabled = false;
  }
});

refreshButton.addEventListener('click', refreshShipment);

refreshShipment();
