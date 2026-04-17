---
name: snowpark-event-table
description: "Set up and query Event Tables for Snowpark observability. Use when: enabling logging/tracing for UDFs or stored procedures, querying telemetry data, debugging Snowpark code, monitoring error rates. Triggers: event table, enable logging, capture logs, view traces, debug UDF, telemetry, LOG_LEVEL, TRACE_LEVEL."
---

# Snowpark Event Table Observability

Set up Event Tables to capture logs and traces from Snowpark code, then query telemetry data to debug issues and monitor application health.

## When to Use

Use this skill when users want to:
- Enable logging or tracing for Python UDFs or stored procedures
- Create and configure Event Tables
- Query logs and traces to debug failures
- Monitor error rates or performance trends
- Set up alerts on telemetry data
- Understand Event Table costs

## Workflow

### Step 1: Understand Current State

**Goal:** Determine what's already configured

**Actions:**

1. **Check if account has an Event Table configured**:
   ```sql
   SHOW PARAMETERS LIKE 'EVENT_TABLE' IN ACCOUNT;
   ```

2. **List existing Event Tables:**
   ```sql
   -- Fast: Check specific schema
   SHOW EVENT TABLES IN SCHEMA <database>.<schema>;
   
   -- Fast: Check specific database
   SHOW EVENT TABLES IN DATABASE <database_name>;
   
   -- Fast: Filter by name pattern
   SHOW EVENT TABLES LIKE '%telemetry%' IN DATABASE <database_name>;
   
   -- ⚠️ SLOW (can take 10+ minutes): Account-wide search
   -- Only use if you don't know where the event table is
   SHOW EVENT TABLES IN ACCOUNT;
   ```

3. **If targeting a specific UDF/procedure, check its telemetry settings**:
   ```sql
   -- For a stored procedure
   SHOW PARAMETERS LIKE 'LOG_LEVEL' IN PROCEDURE <database>.<schema>.<procedure_name>();
   SHOW PARAMETERS LIKE 'TRACE_LEVEL' IN PROCEDURE <database>.<schema>.<procedure_name>();
   
   -- For a UDF
   SHOW PARAMETERS LIKE 'LOG_LEVEL' IN FUNCTION <database>.<schema>.<function_name>(<arg_types>);
   ```

**Present findings** to user before proceeding.

---

### Step 2: Create Event Table (if needed)

**Goal:** Create an Event Table to store telemetry data

**Actions:**

1. **Ask user** for Event Table location:
   ```
   Where should the Event Table be created?
   - Database: (e.g., TELEMETRY)
   - Schema: (e.g., EVENTS)
   - Table name: (e.g., APP_EVENTS)
   ```

2. **Create the Event Table**:
   ```sql
   CREATE DATABASE IF NOT EXISTS <database>;
   CREATE SCHEMA IF NOT EXISTS <database>.<schema>;
   
   CREATE EVENT TABLE IF NOT EXISTS <database>.<schema>.<table_name>
     DATA_RETENTION_TIME_IN_DAYS = 14;  -- Adjust as needed
   ```

3. **Set as account or database default**:
   ```sql
   -- Option A: Account-level (all objects use this Event Table)
   ALTER ACCOUNT SET EVENT_TABLE = '<database>.<schema>.<table_name>';
   
   -- Option B: Database-level (only objects in this database)
   ALTER DATABASE <target_database> SET EVENT_TABLE = '<database>.<schema>.<table_name>';
   ```

**⚠️ MANDATORY CHECKPOINT**: Present the SQL to user for approval before executing.

---

### Step 3: Enable Telemetry on Target Objects

**Goal:** Configure LOG_LEVEL and TRACE_LEVEL on UDFs/procedures

**Actions:**

1. **Determine appropriate log level**:

   | Level | Use Case |
   |-------|----------|
   | `TRACE` | Detailed debugging (high volume) |
   | `DEBUG` | Development debugging |
   | `INFO` | Standard operational logging |
   | `WARN` | Warnings and above |
   | `ERROR` | Errors only |
   | `OFF` | Disable logging |

2. **Enable logging on the target object**:
   ```sql
   -- For a stored procedure
   ALTER PROCEDURE <database>.<schema>.<procedure_name>()
     SET LOG_LEVEL = INFO;
   
   -- For a UDF
   ALTER FUNCTION <database>.<schema>.<function_name>(<arg_types>)
     SET LOG_LEVEL = INFO;
   ```

3. **Enable tracing** (optional, for span data):
   ```sql
   ALTER PROCEDURE <database>.<schema>.<procedure_name>()
     SET TRACE_LEVEL = ON_EVENT;
   
   -- TRACE_LEVEL options:
   -- OFF: No tracing
   -- ALWAYS: Always emit spans
   -- ON_EVENT: Emit spans when events (logs/metrics) are emitted
   ```

**⚠️ MANDATORY CHECKPOINT**: Present the SQL to user for approval before executing.

---

### Step 4: Test Telemetry Collection

**Goal:** Verify logs/traces are being captured

**Actions:**

1. **Execute the target UDF/procedure**:
   ```sql
   -- Run your procedure or query using the UDF
   CALL <database>.<schema>.<procedure_name>();
   -- or
   SELECT <database>.<schema>.<function_name>(col) FROM <table> LIMIT 10;
   ```

2. **Query the Event Table** (wait a few seconds for data):
   ```sql
   SELECT 
     TIMESTAMP,
     RECORD_TYPE,
     RECORD['severity_text']::STRING AS severity,
     VALUE AS message,
     RESOURCE_ATTRIBUTES['snow.executable.name']::STRING AS executable_name
   FROM <database>.<schema>.<event_table>
   WHERE TIMESTAMP > DATEADD('minute', -5, CURRENT_TIMESTAMP())
   ORDER BY TIMESTAMP DESC
   LIMIT 20;
   ```

3. **Verify data appears** in the Event Table

---

### Step 5: Query Logs for Debugging

**Goal:** Find and analyze log entries

**Common Queries:**

1. **All errors in last 24 hours**:
   ```sql
   SELECT 
     TIMESTAMP,
     RESOURCE_ATTRIBUTES['snow.executable.name']::STRING AS source,
     RECORD['severity_text']::STRING AS severity,
     VALUE AS message
   FROM <database>.<schema>.<event_table>
   WHERE RECORD_TYPE = 'LOG'
     AND RECORD['severity_text'] IN ('ERROR', 'FATAL')
     AND TIMESTAMP > DATEADD('hour', -24, CURRENT_TIMESTAMP())
   ORDER BY TIMESTAMP DESC;
   ```

2. **Logs from a specific procedure**:
   ```sql
   SELECT 
     TIMESTAMP,
     RECORD['severity_text']::STRING AS severity,
     VALUE AS message
   FROM <database>.<schema>.<event_table>
   WHERE RECORD_TYPE = 'LOG'
     AND RESOURCE_ATTRIBUTES['snow.executable.name'] = '<PROCEDURE_NAME>'
   ORDER BY TIMESTAMP DESC
   LIMIT 50;
   ```

3. **Logs from a specific query execution**:
   ```sql
   SELECT 
     TIMESTAMP,
     RECORD['severity_text']::STRING AS severity,
     VALUE AS message
   FROM <database>.<schema>.<event_table>
   WHERE RECORD_TYPE = 'LOG'
     AND RESOURCE_ATTRIBUTES['snow.query.id'] = '<query_id>'
   ORDER BY TIMESTAMP ASC;
   ```

---

### Step 6: Query Traces for Performance Analysis

**Goal:** Analyze execution spans to find bottlenecks

**Common Queries:**

1. **Get all spans for a query**:
   ```sql
   SELECT 
     TIMESTAMP,
     RECORD['name']::STRING AS span_name,
     RECORD['status']['code']::STRING AS status,
     DATEDIFF('millisecond', 
       RECORD['start_time']::TIMESTAMP_NTZ,
       RECORD['end_time']::TIMESTAMP_NTZ
     ) AS duration_ms
   FROM <database>.<schema>.<event_table>
   WHERE RECORD_TYPE = 'SPAN'
     AND RESOURCE_ATTRIBUTES['snow.query.id'] = '<query_id>'
   ORDER BY RECORD['start_time'] ASC;
   ```

2. **Find slowest spans**:
   ```sql
   SELECT 
     RESOURCE_ATTRIBUTES['snow.executable.name']::STRING AS source,
     RECORD['name']::STRING AS span_name,
     AVG(DATEDIFF('millisecond', 
       RECORD['start_time']::TIMESTAMP_NTZ,
       RECORD['end_time']::TIMESTAMP_NTZ
     )) AS avg_duration_ms,
     COUNT(*) AS occurrences
   FROM <database>.<schema>.<event_table>
   WHERE RECORD_TYPE = 'SPAN'
     AND TIMESTAMP > DATEADD('hour', -24, CURRENT_TIMESTAMP())
   GROUP BY 1, 2
   ORDER BY avg_duration_ms DESC
   LIMIT 20;
   ```

---

### Step 7: Monitor Event Table Costs

**Goal:** Understand ingestion volume and costs

**Query:**

```sql
SELECT 
  TO_DATE(START_TIME) AS date,
  TABLE_NAME,
  SUM(EVENT_COUNT) AS total_events,
  SUM(BILLABLE_BYTES) / 1024 / 1024 AS billable_mb
FROM SNOWFLAKE.ACCOUNT_USAGE.EVENT_USAGE_HISTORY
WHERE START_TIME > DATEADD('day', -30, CURRENT_TIMESTAMP())
GROUP BY 1, 2
ORDER BY date DESC, billable_mb DESC;
```

**Cost Optimization Tips:**
- Use `LOG_LEVEL = WARN` or `ERROR` in production
- Set `TRACE_LEVEL = OFF` unless actively debugging
- Reduce `DATA_RETENTION_TIME_IN_DAYS` on Event Table
- Be selective about which objects have telemetry enabled

---

## Event Table Schema Reference

Event Tables follow the OpenTelemetry schema:

| Column | Description |
|--------|-------------|
| `TIMESTAMP` | When the event was recorded |
| `RECORD_TYPE` | `LOG`, `SPAN`, or `SPAN_EVENT` |
| `RECORD` | VARIANT containing event data |
| `RECORD_ATTRIBUTES` | Event-specific attributes |
| `RESOURCE_ATTRIBUTES` | Source metadata (query_id, executable name, etc.) |
| `VALUE` | Log message text (for LOG type) |
| `SCOPE` | Instrumentation scope info |

**Key Resource Attributes:**
- `snow.query.id` - Query that generated the event
- `snow.executable.name` - UDF/procedure name
- `snow.executable.type` - PROCEDURE, FUNCTION, etc.
- `snow.database.name` - Database context
- `snow.schema.name` - Schema context

---

## Stopping Points

- ✋ **Step 2**: Before creating Event Table (DDL approval)
- ✋ **Step 3**: Before enabling telemetry on objects (ALTER approval)
- ✋ After any query that reveals issues - offer to investigate further

---

## Troubleshooting

**No events appearing in Event Table:**
1. Verify Event Table is set at account/database level
2. Check LOG_LEVEL is not OFF on the target object
3. Ensure enough time has passed (events may take a few seconds)
4. Verify you have SELECT privileges on the Event Table

**Too many events / high costs:**
1. Reduce LOG_LEVEL to WARN or ERROR
2. Set TRACE_LEVEL = OFF
3. Only enable telemetry on objects that need debugging

**Cannot set EVENT_TABLE parameter:**
- Requires ACCOUNTADMIN role (for account-level)
- Or ownership on the database (for database-level)

---

## Output

- Event Table created and configured
- Telemetry enabled on target UDFs/procedures
- Queries for debugging logs and traces
- Understanding of Event Table costs

