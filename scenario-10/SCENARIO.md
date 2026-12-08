# S10 · Shipping

Scenario ID: S10

A logistics coordinator checks refrigerated containers in transit and needs to know when their conditions leave the permitted range. At handover, the coordinator must distinguish a container at its assigned destination from one that has opened unexpectedly or stopped reporting.

The [Lesson 11 starter](README.md#start-the-stack) simulates connected-home devices, manual air-conditioner/fan commands, SQL telemetry and a browser view. Extend that pattern to reusable synthetic shipment/container readings and refrigeration, dehumidifier, door-alarm and destination-permitted lock effects, with shipment history and stale-link control denial. Implement the assessed behaviour as student work.

Use synthetic shipment IDs and destination codes only; no live GPS, personal tracking or customer data in public topics. Role-limit customer records and retain only needed history.

Use US and AC codes in issues; cite case, requirement and fixture IDs from the [fixture matrix](fixtures/scenario-cases.yml). Record event IDs, expected and observed results and broker, raw, SQL, browser and log evidence. Use the seven US codes in the [group-answer record](template/group-answer.schema.yml).

## US-01 — Read current conditions from a phone

As a logistics coordinator, I want to see the latest readings on my phone so that I can decide where to act first.

Trace `S10-C20` · `S10-R20` · `S10-X20`.

```gherkin
Scenario: AC-01 S10-C20
  Given SHIP-01 container_temperature is 10 deg C with scoped synthetic event ID.
  When Publish fixed event; inspect independent MQTT observation, raw row, SQL row and phone view.
  Then One raw and one SQL row for s10-trace-01: container_temperature = 10 deg C, refrigeration_required = true; phone browser shows identical source event ID, value, unit and status.
```

## US-02 — Maintain container conditions

As a logistics coordinator, I want to cool or dehumidify the container when readings exceed their limits so that I can verify the response remotely.

Trace `S10-C01` · `S10-R01` · `S10-X01`.

```gherkin
Scenario: AC-02 S10-C01
  Given Synthetic SHIP-01 reading satisfies temperature above 8 deg C.
  When Inject S10-X01 and issue cool through authorised network control.
  Then refrigeration unit reports on; container temperature falls by 2 deg C.
```

Trace `S10-C02` · `S10-R02` · `S10-X02`.

```gherkin
Scenario: AC-03 S10-C02
  Given Synthetic SHIP-01 reading satisfies humidity above 70 %RH.
  When Inject S10-X02 and issue dehumidify through authorised network control.
  Then dehumidifier reports on; humidity falls by 5 percentage points.
```

Trace `S10-C05` · `S10-R05` · `S10-X05`.

```gherkin
Scenario: AC-04 S10-C05
  Given Fixed synthetic fields: {"container_temperature_deg_c": 10}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then refrigeration on; 10 to 8 deg C; SQL/browser agree on source event ID and status.
```

Trace `S10-C06` · `S10-R06` · `S10-X06`.

```gherkin
Scenario: AC-05 S10-C06
  Given Fixed synthetic fields: {"container_humidity_pct_rh": 75}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then dehumidifier on; 75 to 70 %RH; SQL/browser agree on source event ID and status.
```

## US-03 — Release the right container and flag an unexpected opening

As a logistics coordinator, I want the lock to release only for an authorised handover and an alarm for an unexpected opening so that I can account for the container’s state.

Trace `S10-C03` · `S10-R03` · `S10-X03`.

```gherkin
Scenario: AC-06 S10-C03
  Given Synthetic SHIP-01 reading satisfies door opens unexpectedly.
  When Inject S10-X03 and issue activate alarm through authorised network control.
  Then alarm reports on; alarm visible.
```

Trace `S10-C04` · `S10-R04` · `S10-X04`.

```gherkin
Scenario: AC-07 S10-C04
  Given Synthetic SHIP-01 reading satisfies arrival at authorised destination D-01 and authorised user.
  When Inject S10-X04 and issue release lock through authorised network control.
  Then container lock reports released; container can be opened.
```

Trace `S10-C07` · `S10-R07` · `S10-X07`.

```gherkin
Scenario: AC-08 S10-C07
  Given Fixed synthetic fields: {"arrival_authorised": false, "door_status": "open"}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then alarm on for unexpected open door; SQL/browser agree on source event ID and status.
```

Trace `S10-C08` · `S10-R08` · `S10-X08`.

```gherkin
Scenario: AC-09 S10-C08
  Given Fixed synthetic fields: {"authorised_destination": "D-01", "destination_code": "D-01", "role": "operator"}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then lock released only for D-01 and authorised operator; SQL/browser agree on source event ID and status.
```

## US-04 — Keep stale shipment state visible

As a logistics coordinator, I want shipment history to retain the last timestamp and block a release when the link is stale so that I can check the connection before handover.

Trace `S10-C09` · `S10-R09` · `S10-X09`.

```gherkin
Scenario: AC-10 S10-C09
  Given Fixed synthetic fields: {"last_state_time": "2026-11-25T12:00:00Z", "link_state": "stale", "shipment_id": "SHIP-01"}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then stale alert and last timestamp visible; new release denied; SQL/browser agree on source event ID and status.
```

## US-05 — Confirm the result of a remote command

As a logistics coordinator, I want a state report from the device so that I can verify the effect of an accepted command.

Trace `S10-C22` · `S10-R22` · `S10-X22`.

```gherkin
Scenario: AC-11 S10-C22
  Given Authorised operator and synthetic device.
  When Send network command and observe state topic and updated process value.
  Then Command accepted, actuator report matches and simulated condition changes.
```

## US-06 — Trace a reading and verify recovery

As a system operator, I want to find where a reading failed so that I can explain what happened and check that service has recovered.

Trace `S10-C21` · `S10-R21` · `S10-X21`.

```gherkin
Scenario: AC-12 S10-C21
  Given Required numeric value is missing.
  When Inject malformed JSON value through simulator.
  Then Rejected; no raw row and no SQL row for event ID.
```

### F-01 · Reliability investigation

Trace `S10-C23` · `S10-R23` · `S10-X23`.

```gherkin
Scenario: AC-13 S10-C23
  Given Clean synthetic run with known event-ID lookup.
  When Publish same event ID twice
  Then Exactly one raw and one SQL record; duplicate recorded without duplicate effect.
```

Inspect: Capture independent MQTT observation, raw/SQL event-ID queries, service status, safe API response and post-recovery query. Reset and rerun: Restore service/write path, clear only this synthetic run, restart from documented seed and rerun the same fixture.

### F-02 · Reliability investigation

Trace `S10-C24` · `S10-R24` · `S10-X24`.

```gherkin
Scenario: AC-14 S10-C24
  Given Clean run; failed and fresh event IDs absent from raw and SQL.
  When Inject one SQL write failure for failed ID, restore writes, query failed ID, then publish fresh post-restore ID.
  Then Failed ID: raw present, SQL absent (missed unless explicit documented replay is run). Fresh ID: one raw and one SQL row. Evidence states whether failed ID was missed or recovered; no implicit retry claim.
```

Inspect: Record independent MQTT observation, raw and SQL queries for both failed and fresh IDs, injected write error, restore action and any explicit replay command. Reset and rerun: Clear only the scoped synthetic run, restore database writes, verify both IDs absent, then run failed-write and fresh-event sequence again.

### F-03 · Reliability investigation

Trace `S10-C25` · `S10-R25` · `S10-X25`.

```gherkin
Scenario: AC-15 S10-C25
  Given Clean synthetic run with known event-ID lookup.
  When Publish invalid numeric field
  Then Rejected with reason; neither raw nor SQL row created.
```

Inspect: Capture independent MQTT observation, raw/SQL event-ID queries, service status, safe API response and post-recovery query. Reset and rerun: Restore service/write path, clear only this synthetic run, restart from documented seed and rerun the same fixture.

### F-04 · Reliability investigation

Trace `S10-C26` · `S10-R26` · `S10-X26`.

```gherkin
Scenario: AC-16 S10-C26
  Given Clean synthetic run with known event-ID lookup.
  When Stop SQL read or inject read failure
  Then API returns safe HTTP 503 without internal details; after restart, same event is readable.
```

Inspect: Capture independent MQTT observation, raw/SQL event-ID queries, service status, safe API response and post-recovery query. Reset and rerun: Restore service/write path, clear only this synthetic run, restart from documented seed and rerun the same fixture.

## US-07 — Measure the time saved on a routine check

As a team lead, I want to compare the manual task with the prototype so that I can judge whether the change saves staff time.

Trace `S10-C30` · `S10-R30` · `S10-X30` · `S10-X31`.

```gherkin
Scenario: AC-17 S10-C30
  Given Fixed synthetic task: SHIP-01 is 10 deg C and SHIP-02 is 5 deg C; upper limit 8 deg C. Correct answer: SHIP-01 requires refrigeration response.
  When Present the identical task to the same role; time manual baseline and implemented prototype from task presentation to correct answer with the same stopwatch procedure.
  Then Record two observed elapsed times in s and their prototype-minus-baseline difference in s; answer is correct in both runs. Before execution, elapsed times and difference are null; annual net/payback remain null without sourced frequency/cost data.
```

## Workstreams

| Workstream | Handoff | Verification |
| --- | --- | --- |
| W1 · Device and gateway | Publish typed telemetry and accept scoped commands | S10-C01, S10-C23 (F-01) |
| W2 · Ingestion and raw storage | Broker event ID into accepted raw row | S10-C02, S10-C24 (F-02) |
| W3 · Processing and SQL | Raw event ID into typed SQL row | S10-C03, S10-C25 (F-03) |
| W4 · Dashboard and control | SQL result to browser and network command to reported effect | S10-C04, S10-C26 (F-04) |
| W5 · Failure and recovery | Orchestrate service boundaries and reset | S10-C20, S10-C30 (shared) |
| W6 · Reproducibility and cost | Two clean runs, comparison and ZIP | S10-C20, S10-C30 (shared) |

## Implementation and evidence

Connect to test.mosquitto.org:1883 using QoS 1 and UTF-8 JSON. Use a fresh synthetic run ID, namespace 128-354/s10/{run_id} and distinct client IDs s10-{run_id}-{role}. Use a separate subscriber to capture topic, timestamp, payload and event ID. Observe telemetry, commands and reported state separately.

In your project README, document the simulator CLI command or local HTTP POST for injecting a case and fixture with its device and event IDs. Give read-only queries for the raw payload and timestamp and for the processed SQL value, unit, status and timestamp. Explain how to find the same event at a 390 px browser viewport. Document command permissions, command and reported-state payloads, reset and timeouts. See [student guide](STUDENT-GUIDE.md), [rubric](RUBRIC.md), and [fixtures](fixtures/scenario-cases.yml).

For the cost experiment use the same operator, task presentation and stopwatch for baseline and prototype; record measured seconds and prototype minus baseline. Record actual development hours and supported cost inputs in `evidence/cost-benefit.yml`; leave unsupported projections null.

Use the [cost-benefit schema](template/cost-benefit.schema.yml) and [example](template/cost-benefit.example.yml) for S10-R30. Leave timings and their difference as YAML null until measured. Cite the source and type of each cost input and explain which missing inputs prevent projections.

Explain data collection, access, retention, deletion, command permissions and PDPA rights in the group-answer record. Keep credentials out of files, MQTT payloads and logs. Attribute material WebChat use in your individual AI-use evidence.
