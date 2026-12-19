# RedLine: database map

*As of 19 December 2026. The schema lives in [`engine.py`](../engine.py) (`SCHEMA`). How the system works: [DESIGN.md](DESIGN.md).*

**Eleven tables in one SQLite file (`data/ek.db`), with `cases` at the centre.** Every other table except `people` belongs to a case.

## 1. The map

```mermaid
erDiagram
    cases ||--o{ stock : "found for"
    cases ||--o{ centre_replies : "answers for"
    cases ||--o{ slots : "times for"
    cases ||--o{ case_donors : "ranks"
    cases ||--o{ bookings : "has"
    cases ||--o{ calls : "makes"
    cases ||--o{ jobs : "schedules"
    cases ||--o{ events : "logs"
    cases ||--o{ notes : "remembers"
    people |o--o{ notes : "is remembered by"
    people ||--o{ centre_replies : "centre gives"
    people ||--o{ slots : "centre offers"
    people ||--o{ case_donors : "donor considered"
    people ||--o{ bookings : "donor makes"
    people |o--o{ calls : "is called"
    slots ||--o{ bookings : "booked as"
    bookings ||--o{ jobs : "checked by"
    bookings |o--o{ calls : "asked about in"
    calls |o--o{ slots : "recorded"
    calls |o--o{ events : "produced"

    cases {
        int id PK
        text code
        text blood_group
        text component
        int units
        real needed_by
        text state
        text outcome
    }
    people {
        int id PK
        text kind "centre or donor"
        text name
        text phone
        text blood_group
        int dnc "never call again"
    }
    stock {
        int id PK
        int case_id FK
        text centre
        int units
    }
    centre_replies {
        int case_id PK, FK
        int centre_id PK, FK
        int available
        int held
        real collect_from
        text hold_state
    }
    slots {
        int id PK
        int case_id FK
        int centre_id FK
        int call_id FK
        real start
    }
    case_donors {
        int case_id PK, FK
        int donor_id PK, FK
        int rank
        text state
        int checked "passed health steps"
    }
    bookings {
        int id PK
        int case_id FK
        int donor_id FK
        int slot_id FK
        text code "the PIN"
        text state
    }
    calls {
        int id PK
        int case_id FK
        int person_id FK
        int booking_id FK
        text role
        text status
        text outcome
    }
    jobs {
        int id PK
        int case_id FK
        int booking_id FK
        text kind
        real due
    }
    notes {
        int id PK
        int case_id FK
        int person_id FK
        text topic
        text text
    }
    events {
        int id PK
        int case_id FK
        int call_id FK
        text actor
        text text
    }
```

The map shows key columns only; section 4 lists them all. "FK" marks a link that the code keeps. **SQLite is not asked to enforce these links**, so deleting a row by hand can leave others pointing at nothing.

## 2. Statuses

**Case** (`cases.state`)

```mermaid
stateDiagram-v2
    [*] --> new
    new --> checking_stock: request confirmed
    checking_stock --> calling_centres
    calling_centres --> finding_donors: not enough units held
    calling_centres --> unit_ready: units held
    finding_donors --> booked: donor booked
    booked --> finding_donors: donor drops out
    booked --> unit_ready: tests passed
    unit_ready --> finding_donors: hold or unit lost
    unit_ready --> closed: issued
    finding_donors --> closed: expired or cancelled
    closed --> [*]
```

The main path is shown. A case can be cancelled, or expire, from any open state. A new search round returns it to `checking_stock`. After a lost hold, any centre not yet asked is called before more donors.

**Booking** (`bookings.state`)

```mermaid
stateDiagram-v2
    [*] --> booked
    booked --> confirmed: still coming
    booked --> arrived
    confirmed --> arrived
    arrived --> accepted
    accepted --> donated: PIN entered
    donated --> unit_ready: tests passed
    unit_ready --> issued
    booked --> no_show
    confirmed --> no_show
    arrived --> turned_away
    accepted --> turned_away
    donated --> unit_failed
    booked --> cancelled
    confirmed --> cancelled
    issued --> [*]
```

`no_show`, `turned_away`, `unit_failed` and `cancelled` end the booking. The search then starts again for that unit. Moving a confirmed booking to another time puts it back to `booked`.

**Other statuses**

| Column | Values |
|---|---|
| `cases.outcome` | `fulfilled`, `expired`, `cancelled` |
| `cases.stock_state` | `none`, `wanted`, `done` |
| `case_donors.state` | `queued`, `calling`, `standby`, `booked`, `donated`, `declined`, `ineligible`, `unreachable`, `skipped`, `released`, `dropped`, `no_show`, `turned_away`, `unit_failed` |
| `centre_replies.hold_state` | `held`, `issued`, `released`, `expired` |
| `calls.role` | `intake`, `centre`, `donor`, `followup_donor`, `followup_family` |
| `calls.status` | `queued`, `dialing`, `active`, then Bolna's final status such as `completed`, `no-answer`, `busy` or `failed`; `cancelled` if never dialled |
| `jobs.kind` | `followup` (ask the donor if they are coming), `status` (ask the centre what happened) |
| `jobs.state` | `pending`, `done`, `cancelled` |

## 3. Rules the database itself enforces

| Rule | How |
|---|---|
| One donor per time slot | Unique index `one_per_slot` on active bookings |
| One open booking per donor, across all cases | Unique index `one_per_donor`, until the donation is done |
| Every booking code is different | `bookings.code` is unique |
| One reply per centre per case | Primary key on `centre_replies` |
| A donor appears once per case | Primary key on `case_donors` |
| A centre cannot offer the same time twice for a case | Unique (`centre_id`, `start`, `case_id`) on `slots` |
| One job of each kind per booking | Unique (`kind`, `booking_id`) on `jobs` |
| Every call has its own secret reference | `calls.ref` is unique; tools only work with it |

So if two donors pick the same time at the same moment, one is refused, whatever the agents say.

## 4. Every table and column

Times are stored as seconds since 1970 (UTC) and shown in Indian time. Yes/no columns hold 1 or 0.

### `cases`: one family request

| Column | Meaning |
|---|---|
| `id`, `code` | Internal number, and the spoken code such as RL-101 |
| `mode` | `sim` or `phone`. A simulated case never dials a real phone |
| `blood_group`, `component`, `units` | What is needed. Component is SDP or RDP |
| `needed_by` | Deadline |
| `hospital`, `hospital_id`, `hospital_check` | Name, its ID in `data/hospitals.json`, and whether it was found there |
| `contact_name`, `contact_phone`, `contact_script` | The family member, and the script used if simulated |
| `contact_dnc` | Family asked not to be called |
| `doctor_request` | Whether a doctor signed the request form |
| `confirmed` | Details were read back and agreed |
| `stock_state`, `stock_source`, `stock_fetched` | Progress of the stock check, live or saved copy, and when |
| `state`, `outcome` | Where the case is, and how it ended |
| `attention`, `blocked` | Message for a coordinator, and whether the case is waiting |
| `late_risk` | Donation times may be too late for testing to finish |
| `auto_centre` | Simulation only: scripted centre staff |
| `round`, `round_start`, `recheck_at` | Search round, when it began, and the next automatic retry |
| `created` | When it was opened |

### `people`: blood centres and donors

| Column | Meaning |
|---|---|
| `id`, `kind`, `name`, `phone` | `kind` is `centre` or `donor` |
| `line`, `script` | `sim` or `phone`, and the script used if simulated |
| `area`, `km`, `rank` | Location, distance, and the order centres are called |
| `blood_group`, `sex`, `age`, `weight` | Donors only; used for matching and the official rules |
| `last_whole`, `last_platelets` | Last donations |
| `opt_in`, `dnc` | Agreed to be called; asked never to be called |
| `eligible_from`, `eligible_note`, `never` | When they can next donate, why, or never |
| `asked`, `came` | Times asked and times donated. Reliable donors are ranked first, then nearer ones |

### `stock`: government stock listings found for a case

| Column | Meaning |
|---|---|
| `id`, `case_id`, `rank` | Order shown |
| `centre`, `address`, `phone` | The real centre listed. Shown only, never called |
| `component`, `units`, `updated` | What was listed, and when the centre last updated it |

### `centre_replies`: what a centre told us

| Column | Meaning |
|---|---|
| `case_id`, `centre_id` | Which case and which centre |
| `available` | Units they said they have |
| `held`, `collect_from`, `hold_until`, `hold_state` | Units kept aside, from when the family can collect them, until when they are kept, and the status of the hold |
| `replied` | When they answered |

### `slots`: times a centre can take a donor

| Column | Meaning |
|---|---|
| `id`, `case_id`, `centre_id`, `start` | Donation time offered for this case |
| `call_id` | The call that recorded it, so a wrong time can be undone |

### `case_donors`: donors considered for a case

| Column | Meaning |
|---|---|
| `case_id`, `donor_id`, `rank` | Who, and in what order they are called |
| `state`, `why`, `note` | Progress, why they were chosen or skipped, latest reason |
| `checked` | Passed the health check |
| `answers`, `step_at` | Health answers from the current call, and when the last step was saved. **Sensitive** |

### `bookings`: a donor with a time

| Column | Meaning |
|---|---|
| `id`, `case_id`, `donor_id`, `slot_id` | Who, for which case, and when |
| `code` | The PIN: four digits the donor gives the centre after donating |
| `pin_tries` | Wrong PINs entered so far. Five locks it until a person checks |
| `state`, `note` | Progress, and the reason if it ended early |
| `created`, `updated` | Times |

### `calls`: every phone call

| Column | Meaning |
|---|---|
| `id`, `ref` | Internal number, and the secret reference the agent's tools must send |
| `case_id`, `person_id`, `booking_id` | What the call is about. `person_id` is empty for family calls |
| `role`, `purpose`, `attempt` | Which agent, why, and which try |
| `person_name`, `phone`, `line`, `script` | Who was called, and whether it was real |
| `status`, `outcome` | Phone result, and what was achieved |
| `direction` | `out` if we called them, `in` if they called us |
| `brief` | What the agent was told before the call |
| `transcript`, `summary`, `cost`, `execution_id` | Returned by Bolna. Transcripts are **sensitive** |
| `created`, `not_before`, `ended` | Times. `not_before` delays retries |

### `jobs`: checks to run later

| Column | Meaning |
|---|---|
| `id`, `case_id`, `booking_id` | Which booking it is about |
| `kind`, `due`, `state` | What to do, when, and whether it is done |

### `notes`: what we remember about people

| Column | Meaning |
|---|---|
| `id`, `case_id`, `call_id`, `created` | Where and when it was said |
| `person_id` | The donor or centre. Empty for the family |
| `topic` | `relation`, `patient_name`, `patient_age`, `ward`, `doctor`, `language`, `best_time`, `callback_number`, `visit_instructions`, `travel`, `worry` or `other` |
| `text` | The detail. Can be **sensitive** |

A donor's or centre's notes are used on their later calls, in any case. A family's notes stay with their case and are never passed to donors or centres. Only a centre's `visit_instructions` are passed on.

### `events`: the case history shown on the dashboard

| Column | Meaning |
|---|---|
| `id`, `case_id`, `call_id`, `ts` | Where it belongs, and when |
| `actor` | Who did it, such as `system`, `agent`, `centre staff` or `coordinator` |
| `text` | The line shown on the dashboard |
| `data` | For agent actions: the tool, what was sent, and our answer. Can be **sensitive** |

## 5. Working with the database

- **Saving is all or nothing.** Each step runs in one transaction, so a crash never leaves a half-saved booking.
- **Adding a column:** add it to `SCHEMA`. The server adds it to an existing file at the next start.
- **Reset:** stop the server and move `data/ek.db*` away. A new file with demo people is created.
- **Personal data:** names, phones, health answers and transcripts are stored unencrypted. How long to keep them is still to be decided. `data/` is kept out of Git.
