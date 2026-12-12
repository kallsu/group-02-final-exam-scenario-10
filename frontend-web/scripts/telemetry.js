import {get, history} from './http.js';
import {escapeHtml as esc, timeMarkup} from './common.js';

const sensors = [
  ['sm1', 'smoke'],
  ['sm2', 'smoke'],
  ['gl1', 'leak'],
  ['gl2', 'leak']
];

const state = document.querySelector('#state');
const controls = document.querySelector('#controls');
const windowSelect = document.querySelector('#window');

const INTERVAL_MINUTES = 12;
const REFRESH_INTERVAL = 12 * 60 * 1000;

let refreshing = false;

/** Generate markers at 12-minute intervals. */
function intervalMarkers(start, end, top, bottom, labelY) {
  const duration = (end - start) / 60000;
  const markers = [];

  for (let minutes = 0; minutes < duration; minutes += INTERVAL_MINUTES) {
    markers.push(minutes);
  }

  markers.push(duration);

  return markers.map(minutes => {
    const x = 45 + (515 * minutes / duration);

    return `
      <line
        x1="${x}" y1="${top}"
        x2="${x}" y2="${bottom}"
        stroke="#999"
        stroke-dasharray="4 4"
        opacity="0.5"
      />
      <text
        x="${x}" y="${labelY}"
        text-anchor="middle"
        font-size="10"
        fill="currentColor"
      >${minutes}m</text>
    `;
  }).join('');
}

/** Draw numeric readings. */
function chart(rows, metric, start, end) {
  const data = rows.filter(
    r => r.metric === metric && r.numeric_value != null
  );

  if (!data.length) {
    return '<p class="empty">No readings in this window.</p>';
  }

  const values = data.map(r => Number(r.numeric_value));

  let min = Math.min(...values);
  let max = Math.max(...values);

  if (metric === 'pm25') {
    min = Math.min(0, min);
    max = Math.max(100, max);
  }

  if (min === max) {
    min -= 1;
    max += 1;
  }

  const x = r =>
    45 + (new Date(r.observed_at) - start) / (end - start) * 515;

  const y = r =>
    180 - (Number(r.numeric_value) - min) / (max - min) * 150;

  const ids = [...new Set(data.map(r => r.device_id))];

  const colours = [
    '#e5494a',
    '#1e1d2b',
    '#287a9c',
    '#a96713'
  ];

  const grid = intervalMarkers(start, end, 25, 180, 202);

  const series = ids.map((id, i) => {
    const points = data
      .filter(r => r.device_id === id)
      .sort((a, b) =>
        new Date(a.observed_at) - new Date(b.observed_at)
      );

    const colour = colours[i % colours.length];

    return `
      <polyline
        fill="none"
        stroke="${colour}"
        stroke-width="2"
        points="${points.map(r => `${x(r)},${y(r)}`).join(' ')}"
      />
      ${points.map(r => `
        <circle
          cx="${x(r)}"
          cy="${y(r)}"
          r="3"
          fill="${colour}"
        >
          <title>
            ${esc(id)}: ${esc(r.numeric_value)}
            at ${esc(r.observed_at)}
          </title>
        </circle>
      `).join('')}
    `;
  }).join('');

  const unit = metric === 'pm25'
    ? 'Simulator scale (0 to 100)'
    : [...new Set(data.map(r => r.unit).filter(Boolean))]
        .join(', ') || 'Temperature';

  return `
    <p>${esc(unit)}</p>

    <svg
      viewBox="0 0 580 220"
      role="img"
      aria-label="${esc(metric)} readings over selected time range"
    >
      <path d="M45 25 V180 H560"
        fill="none" stroke="#777"/>

      ${grid}

      <text x="2" y="30">${max.toFixed(1)}</text>
      <text x="2" y="180">${min.toFixed(1)}</text>

      ${series}
    </svg>

    <p class="legend">
      ${ids.map((id, i) => `
        <span>
          <b style="color:${colours[i % colours.length]}">&#9679;</b>
          ${esc(id)}
        </span>
      `).join(' ')}
    </p>
  `;
}

/** Show latest Boolean sensor readings. */
function cards(latest, now) {
  return sensors.map(([id, metric]) => {
    const r = latest.find(
      v => v.device_id === id && v.metric === metric
    );

    const fresh = r &&
      typeof r.boolean_value === 'boolean' &&
      now - new Date(r.observed_at) <= 90000;

    const value = fresh ? String(r.boolean_value) : 'unknown';

    return `
      <article>
        <p class="eyebrow">${esc(metric)} / ${esc(id)}</p>
        <strong class="status ${value}">${value}</strong>
        <p>
          ${r
            ? `Observed ${timeMarkup(r.observed_at)}`
            : 'No observation yet'}
        </p>
      </article>
    `;
  }).join('');
}

/** Draw Boolean sensor timelines. */
function timelines(rows, start, end) {
  return sensors.map(([id, metric]) => {
    const points = rows
      .filter(r =>
        r.device_id === id &&
        r.metric === metric &&
        typeof r.boolean_value === 'boolean'
      )
      .sort((a, b) =>
        new Date(a.observed_at) - new Date(b.observed_at)
      );

    if (!points.length) {
      return `
        <p><strong>${esc(id)}</strong>: no readings in this window.</p>
      `;
    }

    const x = r =>
      50 + (new Date(r.observed_at) - start) / (end - start) * 500;

    const y = r => r.boolean_value ? 20 : 60;

    let path = `M${x(points[0])} ${y(points[0])}`;

    for (let i = 1; i < points.length; i++) {
      path += ` H${x(points[i])} V${y(points[i])}`;
    }

    path += ' H550';

    const duration = (end - start) / 60000;
    const markers = [];

    for (let minutes = 0; minutes < duration; minutes += INTERVAL_MINUTES) {
      markers.push(minutes);
    }

    markers.push(duration);

    const markerMarkup = markers.map(minutes => {
      const markerX = 50 + (500 * minutes / duration);

      return `
        <line
          x1="${markerX}" y1="10"
          x2="${markerX}" y2="70"
          stroke="#999"
          stroke-dasharray="3 3"
          opacity="0.5"
        />
        <text
          x="${markerX}" y="95"
          text-anchor="middle"
          font-size="10"
          fill="currentColor"
        >${minutes}m</text>
      `;
    }).join('');

    return `
      <div class="timeline">
        <strong>${esc(id)} / ${esc(metric)}</strong>

        <svg viewBox="0 0 570 105" role="img"
          aria-label="${esc(id)} Boolean step timeline">

          <text x="0" y="24">true</text>
          <text x="0" y="64">false</text>

          <path d="M50 20 H550 M50 60 H550" stroke="#ddd"/>

          ${markerMarkup}

          <path
            d="${path}"
            fill="none"
            stroke="#e5494a"
            stroke-width="3"
          />

          ${points.map(r => `
            <circle cx="${x(r)}" cy="${y(r)}" r="3">
              <title>
                ${esc(r.boolean_value)} at ${esc(r.observed_at)}
              </title>
            </circle>
          `).join('')}
        </svg>
      </div>
    `;
  }).join('');
}

/** Fetch the currently selected telemetry time window. */
async function refresh() {
  if (refreshing) return;

  const selectedMinutes = Number(windowSelect.value);

  if (![30, 60].includes(selectedMinutes)) {
    state.textContent = 'Invalid time range selected.';
    return;
  }

  refreshing = true;
  state.textContent = 'Loading telemetry...';

  const end = new Date();

  const start = new Date(
    end.getTime() - selectedMinutes * 60 * 1000
  );

  try {
    const [rows, latest] = await Promise.all([
      history(start.toISOString(), end.toISOString()),
      get('/telemetry/latest')
    ]);

    document.querySelector('#temperature').innerHTML =
      chart(rows, 'temperature', start, end);

    document.querySelector('#pm25').innerHTML =
      chart(rows, 'pm25', start, end);

    document.querySelector('#cards').innerHTML =
      cards(latest.items, end);

    document.querySelector('#timelines').innerHTML =
      timelines(rows, start, end);

    state.textContent = rows.length
      ? `Showing ${rows.length} readings from the last ${selectedMinutes} minutes.`
      : `No history in the last ${selectedMinutes} minutes.`;

  } catch (error) {
    state.textContent =
      `Unable to load telemetry: ${error.message}`;
  } finally {
    refreshing = false;
  }
}

// Prevent form submission from reloading the page.
controls.addEventListener('submit', event => {
  event.preventDefault();
  refresh();
});

// Refresh immediately when the selection changes.
windowSelect.addEventListener('change', refresh);

// Initial dashboard load.
refresh();

// Automatic refresh every 12 minutes.
setInterval(refresh, REFRESH_INTERVAL);
