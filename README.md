# incident-lab

A personal lab for practicing production incident response. The app is a
Python/FastAPI service backed by PostgreSQL, deployed to an Ubuntu VM running
in VirtualBox.

It's used to inject a variety of incidents and work through playbooks for
hands-on troubleshooting and performance optimization, covering:

- Linux systems and networking
- Observability (metrics, logs, dashboards)
- CI/CD

## Run locally

    uv sync
    cp .env.example .env     # then edit the values
    uvicorn app.main:app --reload
    pytest
