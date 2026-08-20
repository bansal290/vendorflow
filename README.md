# VendorFlow

An MVP for managing external supplier onboarding through one structured, guarded,
auditable workflow — replacing the usual scatter of email, spreadsheets and shared
folders.

This repository contains the full take-home submission:

```
vendorflow/
├── prototype/          Part 1 — interactive frontend prototype (no build step)
│   ├── index.html      page shell / markup
│   ├── styles.css      presentation (design tokens + components)
│   ├── data.js         configuration + in-memory sample data (fixtures)
│   └── app.js          behaviour (state, domain rules, render, actions)
├── backend/            Part 2 — runnable Django + DRF backend
├── docs/               Product Decision Document (PDF) + its generator
└── README.md
```

The prototype is split by concern — markup, presentation, data and behaviour each
in their own file — rather than one monolithic HTML file.

- **Product Decision Document:** `docs/Product_Decision_Document.pdf` (2 pages).

---

## Part 1 — Interactive prototype

Frontend-only, with realistic in-memory mock data. No server or build step.

**Run it:** open `prototype/index.html` in any modern browser (double-click, or
`open prototype/index.html`). The CSS/JS load as relative files from the same
folder, so no server is needed. Code is separated into `index.html` (markup),
`styles.css` (presentation), `data.js` (sample data) and `app.js` (behaviour).

What it demonstrates:

- **Onboarding dashboard** — active cases, status at a glance, per-stage counts, search and filter.
- **Create supplier request** — name, type, department, business reason, estimated spend, contact; seeds the checklist and reviews automatically.
- **Workflow rail** — Requested → Information Collection → Review → Approval → Completed, with gates that visibly lock when prerequisites are missing.
- **Reviews** — Operations / Finance / Compliance, each with clear ownership and completion state.
- **Approval decision** — approve / reject / request more info, with a required reason.
- **Activity history** — an append-only trail of key events.
- **AI reviewer** — generates an approver briefing plus flags (missing docs, review concerns, verification mismatch, high spend). Advisory only.

Use the **"Acting as"** switcher (top right) to change role and see the permission
model in action — e.g. only the matching reviewer can complete a review, and only
the Approver can record a decision. The prototype enforces the same guards as the
backend (you can't reach Review with mandatory documents missing, or approve with
reviews incomplete).

---

## Part 2 — Django backend

### Setup

Requires Python 3.10+.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_data          # demo users + sample cases across every stage
python manage.py runserver
```

Then visit:

- Browsable API: <http://127.0.0.1:8000/api/requests/>
- Django admin: <http://127.0.0.1:8000/admin/>

### Demo users

All seeded with password **`vendorflow`**:

| Username | Role |
| --- | --- |
| `rita.requester` | Requester |
| `owen.ops` | Operations reviewer |
| `fiona.finance` | Finance reviewer |
| `colin.compliance` | Compliance reviewer |
| `anya.approver` | Approver |
| `admin` | Superuser (Django admin) |

Log into the browsable API via the "Log in" link (top right) or `/api-auth/login/`.

### API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/requests/` | List onboarding requests |
| `GET` | `/api/requests/{id}/` | Retrieve one request (full detail) |
| `POST` | `/api/requests/` | Create a request (+ supplier, checklist, reviews) |
| `POST` | `/api/requests/{id}/transition/` | Progress the workflow (guarded) — body `{"target": "review"}` |
| `POST` | `/api/requests/{id}/reviews/{rid}/complete/` | Complete one review — body `{"outcome": "pass"}` |
| `POST` | `/api/requests/{id}/decision/` | Record an approval decision — body `{"decision": "approve", "reason": "..."}` |
| `POST` | `/api/requests/{id}/verify/` | Run (background) company verification |
| `POST` | `/api/requests/{id}/ai-review/` | Generate (background) AI summary |
| `GET` | `/api/requests/{id}/risk/` | Risk band with reasons |
| `GET` | `/api/requests/{id}/activity/` | Audit trail |

### Tests

```bash
python manage.py test
```

Covers the core invariants: workflow guards (no approval while reviews are
incomplete, no illegal stage jumps, no Review while mandatory docs are missing),
role permissions, deterministic verification, and risk scoring.

### Background processing

Company verification and AI review generation are Celery tasks. By default
`CELERY_TASK_ALWAYS_EAGER=1`, so they run inline and the project needs only
`runserver` — no broker. To exercise a real worker instead:

```bash
# set CELERY_TASK_ALWAYS_EAGER=0 and point CELERY_BROKER_URL at Redis, then:
celery -A config worker -l info
```

### Secrets

Configuration is read from the environment (see `backend/.env.example`).
`SECRET_KEY` has a dev-only fallback so the project runs out of the box; in
production it must be supplied via the environment. The external company registry
and AI provider are **mocked** — no real API keys are required.

---

## Design decisions (summary)

The full reasoning is in `docs/Product_Decision_Document.pdf`. In short:

- **Two anchor objects** — `Supplier` (verifiable identity) and `OnboardingRequest`
  (the case) — keep registry-verifiable facts separate from process facts.
- **Guarded state machine** — all stage changes go through `workflow.transition()`,
  which rejects illegal moves and enforces gate rules. There is one place to reason
  about "can this case move forward?".
- **Thin views, clear separation** — workflow rules (`workflow.py`), permissions
  (`permissions.py`), and external/AI/risk logic (`services/`) each live on their own.
- **AI is advisory** — the mock reviewer summarises and flags; it never changes a
  stage or an outcome. It is isolated in `services/ai_review.py` behind a single
  `generate_summary(facts)` function that could be swapped for a real model.
- **Explainable risk** — a simple rule-based Low/Medium/High indicator whose every
  contribution can be shown to the user.

## A note on AI tool use

Per the brief's evaluation criteria: I used an AI assistant to scaffold boilerplate
(serializers, admin registration, seed data) and to pressure-test the workflow
guards, and I shaped every product and architecture decision myself — the domain
model, the guarded state machine, the permission boundaries, and the advisory-only
limit on the AI feature.
