---
name: snowpark-python
description: "**[REQUIRED]** Use for **ALL** requests involving Snowpark Python — writing pipelines, transforming data, loading files, deploying stored procedures/UDFs, OR observability. MUST invoke this skill even for seemingly simple tasks because Snowflake DataFrame semantics differ from Pandas in ways that silently produce wrong results (NULL handling, division by zero, GREATEST, datediff, type casting). Always load this skill BEFORE writing any Snowpark code. Triggers: Snowpark, Python, DataFrame, pipeline, ETL, ingest, transform, load data, CSV, Parquet, JSON, XML, join, aggregate, window function, UDF, UDTF, UDAF, Stored Procedure, deploy, snow snowpark CLI, DBAPI, JDBC, external database, pull data, event table, logging, tracing, trace events, profiler, debug UDF, debug procedure, observability, telemetry, slow procedure, alert on error, monitor."
---

# Snowpark Python

## Project Structure

```
project/
├── src/
│   ├── __init__.py
│   ├── pipeline.py          # Main pipeline code
│   └── udf_def.py            # UDF definitions
├── tests/
│   ├── __init__.py
│   ├── conftest.py           # Shared fixtures
│   ├── test_pipeline.py      # Pipeline tests
│   └── data/
│       ├── input_sample.csv  # Test input data
│       └── expected_output.csv
├── configs.sql               # DDLs and permission grants
└── pyproject.toml
```

---

## Prerequisites

### Install `uv`
**Check if `uv` is installed** by running `uv --version`. If it's not installed, prompt the user to install it using one of these methods:
   - `curl -LsSf https://astral.sh/uv/install.sh | sh` (recommended)
   - `brew install uv` (macOS)
   - `pip install uv`

### Create a Python Project
Use `uv init` to create a Python project if the folder is empty.

### Create a Python Interpreter
Use `uv venv --python 3.13` to create Python environment.

### Install Python Packages
Use `uv add` to add project dependency packages.
Use `uv pip install` to install Python packages for development only.

---

## Primary Operations

These are the common operations users perform regularly. Route here confidently for any general Snowpark request.

### Plan the data pipeline
Plan the code in steps and explain to the user the plan. The plan may have these components depending the user's question but not limited to:
1. Load data from data sources.
2. Transform data. If this step is complex, break it down so it's easier for the user to understand.
3. Save the data to the destination table or stage location.

### Write Code
Use Snowpark Python Client to write code according to the above plan.

### Run and debug
Run the code using `uv` to try and fix the problems. Iterate until the problem is fixed.
If you find there are permission or other configuration problems, fix them and put the SQL statement in configs.sql.

### Deploy Code

Deploy stored procedures directly or as a snow snowpark CLI project. For more details, read `references/snowpark-deployment.md`.

### Data Flow Detection

If the user describes a data workflow, route to Primary tier:

**Common patterns:**
- **Write code:** "I need to build data pipeline using Snowpark Python Client" → Write Snowpark Code
- **Run and debug:** "Run the code", "Fix the error", "Debug my pipeline" → Run and debug code
- **Deploy code:** "Deploy my Python as stored procedure", "Deploy my project using snow snowpark CLI" → Deployment workflow

### Primary Routing Table

| User Language | Operation | Reference |
|---------------|-----------|-----------|
| Write code, build pipeline, load data, ingest data, transform data, Snowpark basics, ETL, DataFrame, CSV, Parquet, JSON, stage, join, aggregate, window function, UDF, UDTF, UDAF, vectorized UDF, DBAPI, JDBC, external database, pull data | Write Snowpark Code | `references/snowpark-authoring.md` |
| Deploy Python, Python stored procedure, Python UDF, register sproc, productionize Python, snow snowpark, snow init, generate project, snowflake.yml, build and deploy | Deployment | `references/snowpark-deployment.md` |

**⚠️ MANDATORY** — If the task involves writing, building, or transforming data with Snowpark Python, you MUST read `references/snowpark-authoring.md` BEFORE writing any code. It contains critical Snowflake-specific behaviors that differ from standard Python/Pandas (NULL handling, division semantics, date functions, data loading). Skipping this reference will produce subtly broken code.

**⚠️ MANDATORY** — If the task involves deploying Snowpark Python code, read `references/snowpark-deployment.md` first.
---

## Secondary Operations

Route here when the user language contains explicit problems or operational indicators. These operations may become complex.

**Only perform these when user explicitly asks.**

### Create Test Data

Write a Python program to generate the test data and run it only if the user asks.
Put the data into the folder `tests/data`.

### Create Test Code

Use `pytest` to write the test code. Put the test code in folder `tests`.

### Observability

Monitor, debug, and optimize Snowpark Python UDFs and stored procedures using Snowflake's observability features: Event Tables, logging, tracing, metrics, and the Python profiler.

When a user makes an observability request, detect their intent and route to the appropriate sub-skill:

#### SETUP / QUERY Intent

**Trigger phrases**: "set up event table", "enable logging", "configure telemetry", "query logs", "view traces", "debug errors", "see what happened"

**→ Load**: [event-table/SKILL.md](event-table/SKILL.md)

Use this for:
- Creating and configuring Event Tables
- Enabling LOG_LEVEL and TRACE_LEVEL on objects
- Querying telemetry data to debug issues
- Monitoring error rates and costs

#### INSTRUMENT Intent

**Trigger phrases**: "add logging to code", "instrument procedure", "add tracing", "trace events", "snowflake-telemetry", "add observability to code"

**→ Load**: [instrument/SKILL.md](instrument/SKILL.md)

Use this for:
- Adding Python `logging` calls to code
- Adding trace events with `telemetry.add_event()`
- Adding span attributes with `telemetry.set_span_attribute()`
- Creating custom spans with OpenTelemetry (requires `opentelemetry-api`)

#### PROFILE Intent

**Trigger phrases**: "profile UDF", "profile procedure", "slow UDF", "slow procedure", "performance bottleneck", "line profiler", "memory profiler", "ACTIVE_PYTHON_PROFILER", "optimize Python"

**→ Load**: [profiler/SKILL.md](profiler/SKILL.md)

Use this for:
- Enabling Python profiler on stored procedures (GA) or UDFs (Limited Access)
- Getting line-by-line CPU time analysis
- Finding memory hotspots
- Interpreting profiler output and optimizing

#### ALERT Intent

**Trigger phrases**: "alert on error", "notify on warning", "email alert", "Slack alert", "webhook notification", "monitor for errors", "get notified", "alert me when"

**→ Load**: [alert/SKILL.md](alert/SKILL.md)

Use this for:
- Creating alerts that trigger on Event Table conditions
- Setting up email/Slack/webhook notifications
- Alerting on error or warning logs
- Monitoring for specific log patterns

### Secondary Routing Table

| Explicit Indicators | Operation | Reference |
|---------------------|-----------|-----------|
| Create test data, generate sample data, mock data, test fixtures | Create Test Data | Not yet supported |
| Write tests, create test code, unit tests, test my code | Create Test Code | Not yet supported |
| Set up event table, enable logging, configure telemetry, query logs, view traces | Observability Setup / Query | `event-table/SKILL.md` |
| Add logging to code, instrument procedure, add tracing, trace events | Observability Instrument | `instrument/SKILL.md` |
| Profile UDF, profile procedure, slow code, performance bottleneck, optimize Python | Observability Profile | `profiler/SKILL.md` |
| Alert on error, notify on warning, email alert, Slack alert, monitor for errors | Observability Alert | `alert/SKILL.md` |
| Error, failing, debug, not working, fix, troubleshoot, why is it failing | Troubleshooting | Not yet supported |

---

## Compound Requests

If the user describes multiple operations:

1. Create a todo list capturing all requested operations
2. Ask the user to confirm the order:
   > "I've identified these tasks: [list]. What order would you like me to tackle them?"
3. Execute in confirmed order, completing each before moving to the next
4. Note: Some operations have natural dependencies (e.g., ingest before transform before deploy)

**Typical Customer Journey:**
```
Write Code → Deploy → Monitor → Troubleshoot (if needed)
```

**Typical Observability Journey:**

1. **Setup**: Create Event Table, configure account default
   → Use **event-table** skill

2. **Instrument**: Add logging/tracing to Python code
   → Use **instrument** skill

3. **Deploy & Enable**: Deploy code, set LOG_LEVEL
   → Use **event-table** skill

4. **Alert**: Set up notifications for errors/warnings
   → Use **alert** skill

5. **Debug**: Query Event Table to understand failures
   → Use **event-table** skill

6. **Profile** (if slow): Enable profiler, find hotspots
   → Use **profiler** skill

7. **Optimize**: Fix code based on profiler output
   → Use **instrument** skill for code changes

---

## Reference Index

### Core Operations (Primary)

| Reference | Purpose |
|-----------|---------|
| `references/snowpark-authoring.md` | Pipeline authoring: session setup, loading data, transformations, saving results, UDF/UDTF, performance, local testing |
| `references/snowpark-deployment.md` | Deploy Python code as Snowflake stored procedures or UDFs |

### Observability

| Reference | Purpose | Status |
|-----------|---------|--------|
| `event-table/SKILL.md` | Create Event Tables, enable telemetry, query logs/traces | Available |
| `instrument/SKILL.md` | Add logging and tracing to Python code | Available |
| `profiler/SKILL.md` | Profile procedures (GA) or UDFs (Limited Access) for CPU/memory hotspots | Available |
| `alert/SKILL.md` | Create alerts on Event Table data, set up notifications | Available |

### Operational (Secondary)

| Reference | Purpose |
|-----------|---------|
| Write Tests | Write tests with pytest (only when user asks) | Not yet supported |
| Troubleshooting | Debug errors, diagnose failures, fix issues | Not yet supported |

---

## Quick Observability Diagnostic

For immediate triage before routing to an observability sub-skill:

**Check if Event Table exists:**
```sql
SHOW PARAMETERS LIKE 'EVENT_TABLE' IN ACCOUNT;
```

**Check telemetry settings on an object:**
```sql
SHOW PARAMETERS LIKE 'LOG_LEVEL' IN PROCEDURE <db>.<schema>.<proc>();
SHOW PARAMETERS LIKE 'TRACE_LEVEL' IN PROCEDURE <db>.<schema>.<proc>();

-- Check current session profiler settings
SHOW PARAMETERS LIKE 'ACTIVE_PYTHON_PROFILER' IN SESSION;
SHOW PARAMETERS LIKE 'PYTHON_PROFILER_TARGET_STAGE' IN SESSION;
```

**Quick log check:**
```sql
SELECT TIMESTAMP, RECORD_TYPE, VALUE
FROM <event_table>
WHERE TIMESTAMP > DATEADD('hour', -1, CURRENT_TIMESTAMP())
ORDER BY TIMESTAMP DESC
LIMIT 10;
```

---

## Key Observability Concepts

### Event Tables
- Customer-owned tables storing telemetry (logs, traces, metrics)
- OpenTelemetry-compatible schema
- Configured at account, database, or object level

### LOG_LEVEL / TRACE_LEVEL
- Parameters on UDFs and procedures controlling what telemetry is captured
- LOG_LEVEL: OFF, TRACE, DEBUG, INFO, WARN, ERROR, FATAL
- TRACE_LEVEL: OFF, ALWAYS, ON_EVENT

### snowflake-telemetry-python
- Package that must be included in PACKAGES clause
- Provides `telemetry.add_event()` and `telemetry.set_span_attribute()`
- For custom spans, also include `opentelemetry-api` and use `trace.get_tracer()`
- Works with standard Python `logging` module

### Python Profiler
- LINE mode: CPU time per line
- MEMORY mode: Memory allocation per line
- **Stored Procedure Profiler**: GA, output to stage
- **UDF Profiler**: Limited Access (Preview), output to internal event table
- Enabled via session parameter: `ACTIVE_PYTHON_PROFILER`

---

## Stopping Points Summary

All references follow this philosophy: **NO changes without explicit user approval.**

- **READ-ONLY queries**: Can run freely (diagnostics, monitoring, telemetry queries)
- **ANY mutation**: Requires stopping point and user approval

See individual references and sub-skills for specific stopping points.
