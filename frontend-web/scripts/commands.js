import { get, post } from './http.js';
import { escapeHtml, timeMarkup } from './common.js';

const POLL_INTERVAL_MS = 1000;
const POLL_TIMEOUT_MS = 15000;

const form = document.querySelector('#shipment-command-form');
const shipmentInput = document.querySelector('#shipment-id');
const commandSelect = document.querySelector('#shipment-command');
const roleSelect = document.querySelector('#shipment-command-role');
const resultElement = document.querySelector('#shipment-command-result');

let pollTimer = null;

function powerLabel(value) {
  if (value === true) return 'ON';
  if (value === false) return 'OFF';
  return 'unknown';
}

function render(view) {
  resultElement.innerHTML = `
    <dl class="shipment-telemetry">
      <div>
        <dt>Command acceptance</dt>
        <dd class="${view.acceptanceClass ?? ''}">
          <strong>${escapeHtml(view.acceptance)}</strong>
        </dd>
      </div>
      <div>
        <dt>Actuator result</dt>
        <dd class="${view.resultClass ?? ''}">
          <strong>${escapeHtml(view.result)}</strong>
        </dd>
      </div>
      ${(view.details ?? []).map(([label, value]) => `
        <div>
          <dt>${escapeHtml(label)}</dt>
          <dd>${value}</dd>
        </div>
      `).join('')}
    </dl>
  `;
}

function acceptedDetails(accepted, actuator) {
  const details = [
    ['Actuator', `<code>${escapeHtml(accepted.device_id)}</code>`],
    ['Requested state', escapeHtml(powerLabel(accepted.requested_value))],
    ['Command ID', `<code>${escapeHtml(accepted.command_id)}</code>`]
  ];

  if (actuator?.observed?.received_at) {
    details.push([
      'Actuator report received',
      timeMarkup(actuator.observed.received_at)
    ]);
  }

  return details;
}

function resultView(accepted, actuator, own) {
  const base = {
    acceptance: `Accepted — forwarded to ${accepted.device_id}`,
    acceptanceClass: 'shipment-fresh',
    details: acceptedDetails(accepted, actuator)
  };

  if (!own) {
    return {
      finished: true,
      view: {
        ...base,
        result: 'Unknown — a newer command replaced this one',
        resultClass: 'shipment-stale'
      }
    };
  }

  if (own.state === 'observed') {
    return {
      finished: true,
      view: {
        ...base,
        result: `Completed — actuator reported ${powerLabel(actuator.observed?.value)}`,
        resultClass: 'shipment-fresh'
      }
    };
  }

  if (own.state === 'timed_out') {
    return {
      finished: true,
      view: {
        ...base,
        result: 'Failed — no matching actuator report received',
        resultClass: 'shipment-stale'
      }
    };
  }

  if (own.state === 'publication_failed') {
    return {
      finished: true,
      view: {
        ...base,
        result: 'Failed — command was not delivered',
        resultClass: 'shipment-stale'
      }
    };
  }

  return {
    finished: false,
    view: { ...base, result: 'Pending — waiting for the actuator report…' }
  };
}

function poll(accepted) {
  const deadline = Date.now() + POLL_TIMEOUT_MS;

  async function tick() {
    let finished = false;

    try {
      const data = await get('/actuators');

      const actuator = (data?.actuators ?? []).find(
        item => item.device_id === accepted.device_id
      );

      const command = actuator?.command;
      const own = command?.command_id === accepted.command_id ? command : null;

      const outcome = resultView(accepted, actuator, own);
      finished = outcome.finished;
      render(outcome.view);
    } catch (error) {
      render({
        acceptance: `Accepted — forwarded to ${accepted.device_id}`,
        acceptanceClass: 'shipment-fresh',
        result: error.message || 'Actuator result unavailable',
        resultClass: 'shipment-stale',
        details: acceptedDetails(accepted)
      });
    }

    if (!finished && Date.now() < deadline) {
      pollTimer = setTimeout(tick, POLL_INTERVAL_MS);
    }
  }

  tick();
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  clearTimeout(pollTimer);

  const shipment = shipmentInput.value.trim();
  const button = form.querySelector('button');

  if (!shipment) {
    render({
      acceptance: 'Rejected',
      acceptanceClass: 'shipment-stale',
      result: 'Not sent — enter a shipment ID first',
      details: []
    });
    return;
  }

  button.disabled = true;

  render({
    acceptance: 'Sending…',
    result: 'Not sent yet',
    details: []
  });

  try {
    const accepted = await post(
      `/shipments/${encodeURIComponent(shipment)}/commands`,
      { command: commandSelect.value, role: roleSelect.value }
    );

    render(resultView(accepted, null, { state: 'pending' }).view);
    poll(accepted);
  } catch (error) {
    render({
      acceptance: 'Rejected',
      acceptanceClass: 'shipment-stale',
      result: 'Not sent to the actuator',
      details: [[
        'Reason',
        escapeHtml(error.message || 'Command was rejected.')
      ]]
    });
  } finally {
    button.disabled = false;
  }
});