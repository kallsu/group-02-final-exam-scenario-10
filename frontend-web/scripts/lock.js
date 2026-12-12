import { get } from './http.js';

const input = document.querySelector('#shipment-id');
const target = document.querySelector('#shipment-lock-state');

async function refresh() {
  let text = 'UNKNOWN';
  let fresh = false;
  try {
    const data = await get(`/shipments/${encodeURIComponent(input.value.trim())}/lock`);
    fresh = data.fresh;
    text = data.lock_state.toUpperCase();
    if (!fresh && text !== 'UNKNOWN') text += ' (STALE, last reported)';
  } catch {
    text = 'UNKNOWN';
  }
  target.textContent = `Reported lock state: ${text}`;
  target.className = fresh ? 'shipment-fresh' : 'shipment-stale';
  setTimeout(refresh, 2000);
}

refresh();
