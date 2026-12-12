import { get } from './http.js';
import { escapeHtml, timeMarkup } from './common.js';

const shipmentInput = document.querySelector('#shipment-id');
const refreshButton = document.querySelector('#shipment-refresh');
const doorElement = document.querySelector('#shipment-door');
const historyElement = document.querySelector('#shipment-door-history');

function renderDoor(data) {
  const door = data?.item;

  if (!door) {
    doorElement.innerHTML =
      '<p>No door events are available for this shipment.</p>';
    return;
  }

  const unexpected = door.alarm_required;

  doorElement.innerHTML = `
    ${
      unexpected
        ? `<p class="shipment-door-alert" role="alert">
             <strong>Unexpected door opening detected.</strong>
             The door is open without an authorised arrival.
           </p>`
        : ''
    }
    <dl class="shipment-telemetry">
      <div class="shipment-reading">
        <dt>Door status</dt>
        <dd class="${unexpected ? 'shipment-stale' : 'shipment-fresh'}">
          ${escapeHtml(String(door.door_status).toUpperCase())}
        </dd>
      </div>
      <div>
        <dt>Arrival authorised</dt>
        <dd>${door.arrival_authorised ? 'Yes' : 'No'}</dd>
      </div>
      <div>
        <dt>Unexpected opening</dt>
        <dd class="${unexpected ? 'shipment-stale' : 'shipment-fresh'}">
          <strong>${unexpected ? 'Yes — alarm required' : 'No'}</strong>
        </dd>
      </div>
      <div>
        <dt>Alarm event ID</dt>
        <dd>${
          door.alarm_event_id
            ? `<code>${escapeHtml(door.alarm_event_id)}</code>
               (${escapeHtml(door.alarm_state ?? 'unknown')})`
            : 'None'
        }</dd>
      </div>
      <div>
        <dt>Source event ID</dt>
        <dd><code>${escapeHtml(door.event_id)}</code></dd>
      </div>
      <div>
        <dt>Observed at</dt>
        <dd>${timeMarkup(door.observed_at)}</dd>
      </div>
    </dl>
  `;
}

function renderDoorHistory(data) {
  const items = data?.items ?? [];

  if (!items.length) {
    historyElement.innerHTML = '';
    return;
  }

  historyElement.innerHTML = `
    <h4>Door history</h4>
    <div class="table-wrap shipment-history-table">
      <table>
        <thead>
          <tr>
            <th scope="col">Event ID</th>
            <th scope="col">Door</th>
            <th scope="col">Authorised</th>
            <th scope="col">Alarm event</th>
            <th scope="col">Observed at</th>
          </tr>
        </thead>
        <tbody>
          ${items.map(item => `
            <tr class="${item.alarm_required ? 'shipment-row-stale' : ''}">
              <td><code>${escapeHtml(item.event_id)}</code></td>
              <td>${escapeHtml(item.door_status)}</td>
              <td>${item.arrival_authorised ? 'Yes' : 'No'}</td>
              <td>${
                item.alarm_event_id
                  ? `<code>${escapeHtml(item.alarm_event_id)}</code>`
                  : '—'
              }</td>
              <td>${timeMarkup(item.observed_at)}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    </div>
  `;
}

async function refreshDoor() {
  const id = shipmentInput.value.trim();

  if (!id) {
    return;
  }

  try {
    const encodedId = encodeURIComponent(id);

    const [latest, history] = await Promise.all([
      get(`/shipments/${encodedId}/door/latest`),
      get(`/shipments/${encodedId}/door/history`, { limit: 20 })
    ]);

    renderDoor(latest);
    renderDoorHistory(history);
  } catch (error) {
    doorElement.textContent =
      error.message || 'Unable to retrieve door status.';
  }
}

refreshButton.addEventListener('click', refreshDoor);

shipmentInput.addEventListener('keydown', event => {
  if (event.key === 'Enter') {
    refreshDoor();
  }
});

refreshDoor();