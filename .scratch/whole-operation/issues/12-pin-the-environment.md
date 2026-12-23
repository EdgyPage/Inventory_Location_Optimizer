# Pin the development environment

Type: task
Status: open

## Question

AFK. Give the repo one `.venv` on one named Python with pinned development requirements, so a gate
cannot run on an interpreter that lacks its libraries.

Done when: the versions are pinned in a tracked file; the docs name the `.venv` interpreter in place
of a bare `python`; hooks run on it or say plainly that they cannot; and the unit tier passes on it.
