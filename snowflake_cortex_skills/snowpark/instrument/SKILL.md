---
name: snowpark-instrument
description: "Add logging and tracing to Snowpark Python code. Use when: instrumenting UDFs or stored procedures, adding debug logging, tracking execution with trace events and spans. Triggers: add logging, instrument code, add tracing, trace events, snowflake-telemetry, observability code."
---

# Instrument Snowpark Code

Add logging and tracing to Snowpark Python UDFs and stored procedures using standard Python logging and the `snowflake-telemetry-python` package.

References:
- [Python Logging Documentation](https://docs.snowflake.com/en/developer-guide/logging-tracing/logging-python)
- [Python Tracing Documentation](https://docs.snowflake.com/en/developer-guide/logging-tracing/tracing-python)

## When to Use

Use this skill when users want to:
- Add logging to debug UDFs or stored procedures
- Add trace events to track execution milestones
- Add span attributes for context
- Create custom spans to measure specific operations
- Understand best practices for what/when to log

## Prerequisites

Telemetry data requires an Event Table to be configured. If not already set up, refer to the **event-table** skill first.

---

## Workflow

### Step 1: Understand the Code

**Goal:** Review the code to instrument

**Actions:**

1. **Ask user** for the code they want to instrument:
   ```
   Please share the Python UDF or stored procedure you want to instrument.
   What kind of telemetry do you need?
   1. Logging (debug messages, errors)
   2. Trace events (milestones, key operations)
   3. Custom spans (measure specific operations with OpenTelemetry)
   4. All of the above
   ```

2. **Identify instrumentation points:**
   - Function entry/exit
   - Error handling (try/except blocks)
   - Important business logic steps
   - Loops processing multiple items

---

### Step 2: Add Logging

**Goal:** Add structured logging using Python's standard logging module

**Pattern:**

```python
CREATE OR REPLACE PROCEDURE my_procedure(input_param STRING)
RETURNS STRING
LANGUAGE PYTHON
RUNTIME_VERSION = '3.10'
PACKAGES = ('snowflake-snowpark-python', 'snowflake-telemetry-python')
HANDLER = 'main'
AS
$$
import logging

# Use a named logger for filtering in event table queries
logger = logging.getLogger("my_procedure")

def main(session, input_param):
    logger.info(f"Starting procedure with input: {input_param}")
    
    try:
        df = session.table('MY_TABLE').filter(col('ID') == input_param)
        count = df.count()
        logger.info(f"Found {count} records", extra={'record_count': count})
        
        logger.info("Procedure completed successfully")
        return f"Processed {count} records"
        
    except Exception as e:
        logger.error(f"Procedure failed: {str(e)}", exc_info=True)
        raise
$$;
```

**Tip:** Use a named logger (e.g., `"my_procedure"`) instead of `__name__` to make it easier to filter logs in the event table using `SCOPE['name']`.

**Logging Levels:**

| Python Level | Snowflake Level | When to Use |
|--------------|-----------------|-------------|
| `logger.debug()` | DEBUG | Detailed diagnostic info |
| `logger.info()` | INFO | Normal operation milestones |
| `logger.warning()` | WARN | Something unexpected but recoverable |
| `logger.error()` | ERROR | Errors that need attention |
| `logger.critical()` | FATAL | Critical failures |

**Add Custom Attributes to Logs:**

Use the `extra` keyword to add custom attributes stored in RECORD_ATTRIBUTES:

```python
logger.info("Processing batch", extra={
    'batch_id': batch_id,
    'record_count': count,
    'source_table': 'ORDERS'
})
```

**Override Log Levels in Python:**

Override SQL-configured LOG_LEVEL for specific loggers:

```python
# Set threshold for a specific logger
my_logger = logging.getLogger('my_module')
my_logger.setLevel(logging.DEBUG)  # Override to capture DEBUG and above

# Reduce noise from Snowpark internals
snowpark_logger = logging.getLogger('snowflake.snowpark')
snowpark_logger.setLevel(logging.WARNING)  # Only WARN and above
```

---

### Step 3: Add Trace Events and Span Attributes

**Goal:** Add trace events and attributes using Snowflake's telemetry API

The `snowflake.telemetry` package provides:
- `telemetry.add_event(name, attributes)` - Emit named trace events
- `telemetry.set_span_attribute(key, value)` - Set attributes on the current span

**Pattern:**

```python
CREATE OR REPLACE PROCEDURE etl_pipeline(batch_date DATE)
RETURNS STRING
LANGUAGE PYTHON
RUNTIME_VERSION = '3.10'
PACKAGES = ('snowflake-snowpark-python', 'snowflake-telemetry-python')
HANDLER = 'main'
AS
$$
import logging
from snowflake import telemetry

logger = logging.getLogger(__name__)

def main(session, batch_date):
    # Set span attributes for context
    telemetry.set_span_attribute("batch_date", str(batch_date))
    telemetry.set_span_attribute("pipeline", "etl_pipeline")
    
    # Emit trace event at start
    telemetry.add_event("pipeline_start", {"batch_date": str(batch_date)})
    
    # Extract phase
    telemetry.add_event("extract_start")
    df = session.table('SOURCE').filter(col('DATE') == batch_date)
    record_count = df.count()
    telemetry.add_event("extract_complete", {"record_count": record_count})
    
    # Transform phase
    telemetry.add_event("transform_start")
    transformed = df.with_column('PROCESSED_AT', current_timestamp())
    telemetry.add_event("transform_complete")
    
    # Load phase
    telemetry.add_event("load_start")
    transformed.write.mode('append').save_as_table('TARGET')
    telemetry.add_event("load_complete", {"rows_loaded": record_count})
    
    telemetry.set_span_attribute("total_records", record_count)
    telemetry.add_event("pipeline_complete")
    
    return f"Loaded {record_count} rows"
$$;
```

**Best Practices:**
- Use descriptive event names (verb_noun: "extract_start", "load_complete")
- Add attributes for key context (counts, IDs, parameters)
- Set span attributes for values you want to filter/group by
- Keep attribute cardinality low

---

### Step 4: Add Custom Spans (Optional)

**Goal:** Create custom spans using OpenTelemetry for fine-grained timing

For custom spans, you need the `opentelemetry-api` package in addition to `snowflake-telemetry-python`.

**⚠️ Important:** Custom spans MUST close before the handler completes, or their data won't be captured.

**Pattern:**

```python
CREATE OR REPLACE PROCEDURE process_with_custom_spans()
RETURNS STRING
LANGUAGE PYTHON
RUNTIME_VERSION = '3.10'
PACKAGES = ('snowflake-snowpark-python', 'snowflake-telemetry-python', 'opentelemetry-api')
HANDLER = 'main'
AS
$$
import logging
from snowflake import telemetry
from opentelemetry import trace

logger = logging.getLogger(__name__)
tracer = trace.get_tracer("my.pipeline")

def main(session):
    # Set attributes on the default span
    telemetry.set_span_attribute("handler", "process_with_custom_spans")
    
    # Create custom span for a specific operation
    with tracer.start_as_current_span("heavy_computation") as span:
        span.set_attribute("operation", "data_transform")
        
        # Do the heavy work
        result = expensive_operation(session)
        
        span.add_event("computation_complete", {"result_size": len(result)})
    
    # Custom span for another operation
    with tracer.start_as_current_span("data_load") as span:
        span.set_attribute("target", "OUTPUT_TABLE")
        load_data(session, result)
        span.add_event("load_complete")
    
    return "Success"

def expensive_operation(session):
    # ... computation logic
    return []

def load_data(session, data):
    # ... load logic
    pass
$$;
```

**Custom Span Notes:**
- Use `with` statement to ensure span closes properly
- Span data is only captured if span ends before handler returns
- `span.add_event()` adds events within the custom span
- `span.set_attribute()` sets attributes on the custom span

---

### Step 5: UDF Instrumentation

**Goal:** Instrument UDFs (note: events emit per row!)

**⚠️ Warning:** For UDFs, trace events are emitted **per row processed**. Be careful with high-volume tables.

**Pattern:**

```python
CREATE OR REPLACE FUNCTION process_value(input_val VARIANT)
RETURNS VARIANT
LANGUAGE PYTHON
RUNTIME_VERSION = '3.10'
PACKAGES = ('snowflake-telemetry-python')
HANDLER = 'process'
AS
$$
from snowflake import telemetry

def process(input_val):
    # Set span attribute (once per invocation)
    telemetry.set_span_attribute("function", "process_value")
    
    # Add event (emits per row - use sparingly!)
    telemetry.add_event("processing_row", {"input_type": type(input_val).__name__})
    
    result = transform(input_val)
    
    return result

def transform(val):
    return {"processed": val}
$$;
```

**Best Practice for UDFs:**
- Avoid emitting events for every row on large tables
- Use conditional logging: only emit events for errors or anomalies
- Set span attributes rather than events when possible

---

### Step 6: Deploy and Verify

**Goal:** Deploy instrumented code and verify telemetry

**Actions:**

1. **Present the instrumented code** for user approval

2. **Deploy the code** (after approval)

3. **Ensure telemetry is enabled on the object:**
   ```sql
   ALTER PROCEDURE <database>.<schema>.<procedure_name>()
     SET LOG_LEVEL = INFO, TRACE_LEVEL = ON_EVENT;
   ```

4. **Test execution:**
   ```sql
   CALL <database>.<schema>.<procedure_name>(<args>);
   ```

5. **Verify telemetry in Event Table:**
   ```sql
   -- Check trace events
   SELECT 
     TIMESTAMP,
     RECORD['name']::STRING AS event_name,
     RECORD_ATTRIBUTES AS attributes
   FROM <event_table>
   WHERE RECORD_TYPE = 'SPAN_EVENT'
     AND RESOURCE_ATTRIBUTES['snow.query.id'] = '<query_id>'
   ORDER BY TIMESTAMP ASC;
   
   -- Check span attributes
   SELECT 
     RECORD['name']::STRING AS span_name,
     RECORD_ATTRIBUTES AS span_attributes
   FROM <event_table>
   WHERE RECORD_TYPE = 'SPAN'
     AND RESOURCE_ATTRIBUTES['snow.query.id'] = '<query_id>';
   ```

**⚠️ MANDATORY CHECKPOINT**: Present instrumented code for approval before deploying.

---

## Required Packages

| Capability | Required Package |
|------------|------------------|
| Logging | `snowflake-telemetry-python` (enables log capture) |
| Trace events & span attributes | `snowflake-telemetry-python` |
| Custom spans | `snowflake-telemetry-python` + `opentelemetry-api` |

```sql
-- Basic instrumentation
PACKAGES = ('snowflake-snowpark-python', 'snowflake-telemetry-python')

-- With custom spans
PACKAGES = ('snowflake-snowpark-python', 'snowflake-telemetry-python', 'opentelemetry-api')
```

---

## Limits

- Maximum **128 trace events** per span (older events dropped in Python)
- Maximum **128 span attributes** per span
- Custom spans must close before handler completes

---

## What NOT to Log

- Passwords, API keys, tokens
- Personal Identifiable Information (PII)
- Full data payloads (log counts/summaries instead)
- High-frequency debug logs in production
- Events for every row in high-volume UDFs

---

## Stopping Points

- ✋ **Step 1**: After understanding requirements
- ✋ **Step 6**: Before deploying instrumented code

---

## Output

- Instrumented Python code with logging and/or tracing
- Deployed UDF or stored procedure
- Verification that telemetry is being captured
