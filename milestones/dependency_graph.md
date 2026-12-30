# Dependency graph

M1 fixtures, starter modules and database scripts
  feeds M2 identity hardening
    feeds M3 data flow hardening
      feeds M4 verification and packaging

The machine readable graph is `milestones/DAG.json`. It is a linear
chain because each hardening layer is tested against the behavior
the previous layer froze: identity rules before export rules, export
and purge rules before mutation and replay evidence.
