import { get, history } from './http.js';
import { escapeHtml as esc, timeMarkup } from './common.js';

// Refrigerated-container Boolean sensors.
const sensors = [
  ['sm1', 'door'],
  ['sm2', 'door'],
  ['gl1', 'communication'],
  ['gl2', 'communication']
];

const SENSOR_LABELS = {
  door: 'Container door',
  communication: 'Communication monitor'
};

const METRIC_LABELS = {
  temperature: 'Container temperature',
  humidity: 'Container humidity'
};

const state = document.querySelector('#state');
const controls = document.querySelector('#controls');
const windowSelect = document.querySelector('#window');

const INTERVAL_MINUTES = 12;
const REFRESH_INTERVAL = 12 * 60 * 1000;
const SENSOR_FRESHNESS_MS = 90000;

let refreshing = false;

/** Format Boolean values using container terminology. */
function booleanLabel(metric, value) {
  if (metric === 'door') {
    return value ? 'Open' : 'Closed';
  }

  if (metric === 'communication') {
    return value ? 'Connected' : 'Disconnected';
  }

  return String(value);
}

/** Generate markers at 12-minute intervals. */
function intervalMarkers(start, end, top, bottom, labelY) {
  const duration = (end - start) / 60000;
  const markers = [];

  for (
    let minutes = 0;
    minutes < duration;
    minutes += INTERVAL_MINUTES
  ) {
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

/** Draw numeric telemetry charts. */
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

  // Humidity is measured on a 0–100 %RH scale.
  if (metric === 'humidity') {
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
            ${esc(r.unit || '')}
            at ${esc(r.observed_at)}
          </title>
        </circle>
      `).join('')}
    `;
  }).join('');

  const unit = metric === 'humidity'
    ? '%RH'
    : '°C';

  const label = METRIC_LABELS[metric] || metric;

  return `
    <p>${esc(unit)}</p>

    <svg
      viewBox="0 0 580 220"
      role="img"
      aria-label="${esc(label)} readings over selected time range"
    >
      <path
        d="M45 25 V180 H560"
        fill="none"
        stroke="#777"
      />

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

/** Show latest Boolean container sensor readings. */
function cards(latest, now) {
  return sensors.map(([id, metric]) => {
    const r = latest.find(
      v => v.device_id === id && v.metric === metric
    );

    const observedTime = r
      ? new Date(r.observed_at).getTime()
      : NaN;

    const age = now.getTime() - observedTime;

    const fresh =
      r &&
      typeof r.boolean_value === 'boolean' &&
      Number.isFinite(observedTime) &&
      age >= 0 &&
      age <= SENSOR_FRESHNESS_MS;

    const value = fresh
      ? booleanLabel(metric, r.boolean_value)
      : 'Unknown';

    let statusClass = 'unknown';

    if (fresh) {
      if (metric === 'door') {
        statusClass = r.boolean_value
          ? 'door-open'
          : 'door-closed';
      } else if (metric === 'communication') {
        statusClass = r.boolean_value
          ? 'communication-connected'
          : 'communication-disconnected';
      }
    }

    return `
      <article>
        <p class="eyebrow">
          ${esc(SENSOR_LABELS[metric])} / ${esc(id)}
        </p>

        <strong class="status ${statusClass}">
          ${esc(value)}
        </strong>

        <p>
          ${fresh
            ? `Observed ${timeMarkup(r.observed_at)}`
            : 'No recent observation'}
        </p>
      </article>
    `;
  }).join('');
}

/** Draw door and communication Boolean timelines. */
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

    const label = SENSOR_LABELS[metric];

    if (!points.length) {
      return `
        <p>
          <strong>${esc(label)} / ${esc(id)}</strong>:
          no readings in this window.
        </p>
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

    for (
      let minutes = 0;
      minutes < duration;
      minutes += INTERVAL_MINUTES
    ) {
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

    const trueLabel = metric === 'door'
      ? 'Open'
      : 'Connected';

    const falseLabel = metric === 'door'
      ? 'Closed'
      : 'Disconnected';

    return `
      <div class="timeline">
        <strong>${esc(label)} / ${esc(id)}</strong>

        <svg
          viewBox="0 0 570 105"
          role="img"
          aria-label="${esc(label)} state timeline for ${esc(id)}"
        >
          <text x="0" y="24">${trueLabel}</text>
          <text x="0" y="64">${falseLabel}</text>

          <path
            d="M50 20 H550 M50 60 H550"
            stroke="#ddd"
          />

          ${markerMarkup}

          <path
            d="${path}"
            fill="none"
            stroke="#287a9c"
            stroke-width="3"
          />

          ${points.map(r => `
            <circle
              cx="${x(r)}"
              cy="${y(r)}"
              r="3"
              fill="#287a9c"
            >
              <title>
                ${esc(booleanLabel(metric, r.boolean_value))}
                at ${esc(r.observed_at)}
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
  state.textContent = 'Loading container telemetry...';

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

    // Keep the existing HTML ID #pm25 for compatibility.
    document.querySelector('#pm25').innerHTML =
      chart(rows, 'humidity', start, end);

    document.querySelector('#cards').innerHTML =
      cards(latest.items, end);

    document.querySelector('#timelines').innerHTML =
      timelines(rows, start, end);

    state.textContent = rows.length
      ? `Showing ${rows.length} readings from the last ${selectedMinutes} minutes.`
      : `No telemetry history in the last ${selectedMinutes} minutes.`;

  } catch (error) {
    state.textContent =
      `Unable to load container telemetry: ${error.message}`;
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