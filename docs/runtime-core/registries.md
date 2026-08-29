# Registries

`PersistentRegistry` exposes the required interface:

```text
register()
get()
list()
update()
disable()
health()
```

The initial runtime creates these registries:

- capabilities
- agents
- models
- tools
- cron_jobs
- evidence
- experiments
- configuration

Each item has an ID, status, JSON payload, and update timestamp. Registry health reports registered/enabled counts. A registry item is not `VALIDATED` merely because it was registered; evidence state must be recorded in its payload.
