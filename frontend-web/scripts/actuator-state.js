import { get } from './http.js';
import { escapeHtml, timeMarkup } from './common.js';

// Same mapping as backend-api/app/services/shipment_command_service.py
const DEVICES = {
  'SHIP-01': [['Refrigeration', 'ac1'], ['Dehumidifier', 'f1'], ['Door alarm', 'f2']],
  'SHIP-02': [['Refrigeration', 'ac2'], ['Dehumidifier', 'f1'], ['Door alarm', 'f2']]
};

const input = document.querySelector('#shipment-id');
const target = document.querySelector('#shipment-actuator-state');

function row(label, id, actuator, reachable) {
  const observed = actuator?.observed;
  const known = typeof observed?.value === 'boolean';
  const fresh = reachable && observed?.state === 'fresh';
  let text = 'UNKNOWN';
  if (known) text = `${observed.value ? 'ON' : 'OFF'}${fresh ? '' : ' (STALE, last reported)'}`;

  return `
    <div>
      <dt>${escapeHtml(label)} (${escapeHtml(id)})</dt>
      <dd class="${fresh ? 'shipment-fresh' : 'shipment-stale'}">
        <strong>${text}</strong>
        ${observed?.received_at ? `<br>${timeMarkup(observed.received_at)}` : ''}
      </dd>
    </div>`;
}

let last = [];

async function refresh() {
  const devices = DEVICES[input.value.trim()];
  let reachable = true;

  try {
    last = (await get('/actuators')).actuators ?? [];
  } catch {
    reachable = false;
  }

  target.innerHTML = devices
    ? `<dl class="shipment-telemetry">${devices.map(([label, id]) =>
        row(label, id, last.find(item => item.device_id === id), reachable)).join('')}</dl>`
    : '<p>No actuators for this shipment.</p>';

  setTimeout(refresh, 2000);
}

refresh();
