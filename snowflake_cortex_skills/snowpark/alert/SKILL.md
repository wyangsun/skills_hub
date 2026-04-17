---
name: snowpark-alert
description: "Create alerts on Event Table telemetry data. Use when: alerting on errors, monitoring logs for warnings, notifying on failures, setting up Slack/email alerts. Triggers: create alert, alert on error, notify on failure, email alert, Slack webhook, monitor logs."
parent_skill: snowpark-observability
---

# Alert on Telemetry Data

Create Snowflake Alerts that trigger when specific conditions appear in your Event Table (e.g., warnings, errors, failures).

References:
- [CREATE ALERT](https://docs.snowflake.com/en/sql-reference/sql/create-alert)
- [Setting up alerts](https://docs.snowflake.com/en/user-guide/alerts)
- [Notifications](https://docs.snowflake.com/en/user-guide/notifications/about-notifications)

## When to Use

Use this skill when users want to:
- Get notified when errors or warnings appear in logs
- Set up email/Slack/webhook alerts on Event Table data
- Monitor for specific log patterns or error conditions
- Create scheduled or real-time alerts

## Prerequisites

1. **Event Table configured** - Telemetry data must be captured (see **event-table** skill)
2. **Logging enabled** - Objects must have `LOG_LEVEL` set appropriately
3. **Appropriate privileges** - Role needs:
   - `EXECUTE ALERT` on account
   - `EXECUTE MANAGED ALERT` on account (for serverless alerts)
   - `CREATE ALERT` on schema
   - `USAGE` on warehouse (if not serverless)

---

## Workflow

### Step 1: Understand Alert Requirements

**Goal:** Determine what to alert on and how to notify

**Actions:**

1. **Ask user:**
   ```
   What would you like to alert on?
   1. Error-level logs (ERROR, FATAL)
   2. Warning-level logs (WARN and above)
   3. Specific log message patterns
   4. Custom condition

   How should you be notified?
   1. Email
   2. Slack/Teams webhook
   3. Just log to a table (no external notification)
   ```

2. **Identify Event Table location:**
   ```sql
   SHOW PARAMETERS LIKE 'EVENT_TABLE' IN ACCOUNT;
   ```

---

### Step 2: Choose Alert Type

**Goal:** Select scheduled vs on-new-data alert

| Type | When to Use | Pros | Cons |
|------|-------------|------|------|
| **Scheduled** | Periodic checks | Can use complex queries, joins | Not real-time, runs even if no data |
| **On New Data** | Real-time alerting | Triggers only when new rows appear | Single table only, no joins/CTEs |

**On New Data Requirements:**
- Change tracking must be enabled on the Event Table
- Condition can only query ONE table (no joins)
- No stored procedure calls in condition

```sql
-- Enable change tracking (required for on-new-data alerts)
ALTER TABLE <event_table> SET CHANGE_TRACKING = TRUE;
```

---

### Step 3: Set Up Notification Integration (if needed)

**Goal:** Configure how alerts deliver notifications

#### Option A: Email Notification

```sql
-- Create email notification integration
CREATE OR REPLACE NOTIFICATION INTEGRATION my_email_alerts
  TYPE = EMAIL
  ENABLED = TRUE
  ALLOWED_RECIPIENTS = ('user@example.com', 'team@example.com');
```

**Note:** Recipients must be verified Snowflake users or allowed in account settings.

#### Option B: Webhook (Slack/Teams/PagerDuty)

```sql
-- Create secret for webhook URL
CREATE OR REPLACE SECRET my_webhook_secret
  TYPE = GENERIC_STRING
  SECRET_STRING = '<your-webhook-url>';

-- Create webhook notification integration
CREATE OR REPLACE NOTIFICATION INTEGRATION my_slack_alerts
  TYPE = WEBHOOK
  ENABLED = TRUE
  WEBHOOK_URL = 'https://hooks.slack.com/services/SNOWFLAKE_WEBHOOK_SECRET'
  WEBHOOK_SECRET = <db>.<schema>.my_webhook_secret
  WEBHOOK_BODY_TEMPLATE = '{"text": "SNOWFLAKE_WEBHOOK_MESSAGE"}'
  WEBHOOK_HEADERS = ('Content-Type' = 'application/json');
```

**⚠️ MANDATORY STOPPING POINT**: Present integration setup to user for approval before creating.

---

### Step 4: Create the Alert

**Goal:** Create alert with condition and action

#### Pattern A: Alert on Errors (Scheduled)

```sql
CREATE OR REPLACE ALERT error_log_alert
  WAREHOUSE = <warehouse_name>
  SCHEDULE = '5 MINUTE'
  IF (
    EXISTS (
      SELECT 1
      FROM <event_table>
      WHERE RECORD['severity_text'] IN ('ERROR', 'FATAL')
        AND TIMESTAMP > DATEADD('minute', -5, CURRENT_TIMESTAMP())
    )
  )
  THEN
    CALL SYSTEM$SEND_EMAIL(
      'my_email_alerts',
      'team@example.com',
      'Snowflake Alert: Errors Detected',
      'One or more ERROR/FATAL logs detected in the event table. Check Snowsight for details.'
    );
```

#### Pattern B: Alert on Warnings (On New Data)

```sql
CREATE OR REPLACE ALERT warning_log_alert
  WAREHOUSE = <warehouse_name>
  -- No SCHEDULE = on-new-data alert
  IF (
    EXISTS (
      SELECT 1
      FROM <event_table>
      WHERE RECORD['severity_text'] IN ('WARN', 'ERROR', 'FATAL')
    )
  )
  THEN
    CALL SYSTEM$SEND_SNOWFLAKE_NOTIFICATION(
      SNOWFLAKE.NOTIFICATION.TEXT_PLAIN(
        '⚠️ Warning or error detected in Snowpark code'
      ),
      SNOWFLAKE.NOTIFICATION.INTEGRATION('my_slack_alerts')
    );
```

#### Pattern C: Alert on Specific Logger/Component

```sql
CREATE OR REPLACE ALERT order_processor_alert
  WAREHOUSE = <warehouse_name>
  SCHEDULE = '1 MINUTE'
  IF (
    EXISTS (
      SELECT 1
      FROM <event_table>
      WHERE RECORD['severity_text'] IN ('WARN', 'ERROR', 'FATAL')
        AND SCOPE['name'] = 'order_processor'
        AND TIMESTAMP > DATEADD('minute', -1, CURRENT_TIMESTAMP())
    )
  )
  THEN
    CALL SYSTEM$SEND_SNOWFLAKE_NOTIFICATION(
      SNOWFLAKE.NOTIFICATION.TEXT_PLAIN(
        '⚠️ Order processor warning/error detected'
      ),
      SNOWFLAKE.NOTIFICATION.INTEGRATION('my_slack_alerts')
    );
```

#### Pattern D: Serverless Alert (no warehouse)

```sql
CREATE OR REPLACE ALERT serverless_error_alert
  -- Omit WAREHOUSE for serverless compute
  SCHEDULE = '5 MINUTE'
  IF (
    EXISTS (
      SELECT 1
      FROM <event_table>
      WHERE RECORD['severity_text'] IN ('ERROR', 'FATAL')
        AND TIMESTAMP > DATEADD('minute', -5, CURRENT_TIMESTAMP())
    )
  )
  THEN
    CALL SYSTEM$SEND_EMAIL(
      'my_email_alerts',
      'team@example.com',
      'Snowflake Alert: Errors Detected',
      'Errors detected. Check Snowsight for details.'
    );
```

**⚠️ MANDATORY STOPPING POINT**: Present alert definition to user for approval before creating.

---

### Step 5: Activate the Alert

**Goal:** Resume the alert (alerts are suspended by default)

```sql
-- Alerts are SUSPENDED by default after creation
ALTER ALERT <alert_name> RESUME;
```

**Verify alert is active:**
```sql
SHOW ALERTS LIKE '<alert_name>' IN SCHEMA;
```

---

### Step 6: Test and Monitor

**Goal:** Verify alert works correctly

**Test by triggering a log event:**
```sql
-- Example: Call a procedure that logs a warning
CALL my_procedure_that_logs_warning();

-- Wait a moment, then check if alert triggered
SELECT *
FROM TABLE(INFORMATION_SCHEMA.ALERT_HISTORY(
  SCHEDULED_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP())
))
WHERE NAME = '<ALERT_NAME>'
ORDER BY SCHEDULED_TIME DESC;
```

**Monitor alert health:**
```sql
-- View recent alert executions
SELECT 
  NAME,
  SCHEDULED_TIME,
  STATE,
  CONDITION_QUERY_START_TIME,
  ACTION_QUERY_START_TIME,
  ERROR_MESSAGE
FROM TABLE(INFORMATION_SCHEMA.ALERT_HISTORY(
  SCHEDULED_TIME_RANGE_START => DATEADD('day', -1, CURRENT_TIMESTAMP())
))
ORDER BY SCHEDULED_TIME DESC
LIMIT 20;
```

---

## Alert Management

### Suspend/Resume

```sql
ALTER ALERT <alert_name> SUSPEND;
ALTER ALERT <alert_name> RESUME;
```

### Modify Alert

```sql
-- Change schedule
ALTER ALERT <alert_name> SET SCHEDULE = '10 MINUTE';

-- Change warehouse
ALTER ALERT <alert_name> SET WAREHOUSE = <new_warehouse>;
```

### Drop Alert

```sql
DROP ALERT <alert_name>;
```

### List Alerts

```sql
SHOW ALERTS IN SCHEMA;
SHOW ALERTS IN DATABASE;
SHOW ALERTS IN ACCOUNT;
```

---

## End-to-End Demo

**CUJ:** "Alert me via Slack when my order processor logs a WARNING"

### 1. Instrument code (instrument skill)
```python
logger = logging.getLogger("order_processor")
logger.warning(f"No orders found for batch {batch_id}")
```

### 2. Ensure LOG_LEVEL captures WARN
```sql
ALTER PROCEDURE process_orders(STRING) SET LOG_LEVEL = WARN;
```

### 3. Enable change tracking
```sql
ALTER TABLE my_db.public.my_events SET CHANGE_TRACKING = TRUE;
```

### 4. Create Slack webhook integration
```sql
CREATE SECRET slack_secret TYPE = GENERIC_STRING SECRET_STRING = 'https://hooks.slack.com/...';

CREATE NOTIFICATION INTEGRATION slack_alerts
  TYPE = WEBHOOK ENABLED = TRUE
  WEBHOOK_URL = 'https://hooks.slack.com/services/SNOWFLAKE_WEBHOOK_SECRET'
  WEBHOOK_SECRET = my_db.public.slack_secret
  WEBHOOK_BODY_TEMPLATE = '{"text": "SNOWFLAKE_WEBHOOK_MESSAGE"}'
  WEBHOOK_HEADERS = ('Content-Type' = 'application/json');
```

### 5. Create alert
```sql
CREATE ALERT order_warning_alert
  WAREHOUSE = my_wh
  IF (EXISTS (
    SELECT 1 FROM my_db.public.my_events
    WHERE RECORD['severity_text'] IN ('WARN', 'ERROR', 'FATAL')
      AND SCOPE['name'] = 'order_processor'
  ))
  THEN CALL SYSTEM$SEND_SNOWFLAKE_NOTIFICATION(
    SNOWFLAKE.NOTIFICATION.TEXT_PLAIN('⚠️ Order processor warning'),
    SNOWFLAKE.NOTIFICATION.INTEGRATION('slack_alerts')
  );

ALTER ALERT order_warning_alert RESUME;
```

### 6. Test
```sql
CALL process_orders('NONEXISTENT_BATCH');  -- Triggers warning

-- Check alert history
SELECT * FROM TABLE(INFORMATION_SCHEMA.ALERT_HISTORY(
  SCHEDULED_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP())
)) WHERE NAME = 'ORDER_WARNING_ALERT';
```

---

## Troubleshooting

**Alert not firing:**
- Check alert is RESUMED (`SHOW ALERTS`)
- Verify condition returns rows (`SELECT` the condition manually)
- Check `ALERT_HISTORY` for errors
- Ensure warehouse is available (if not serverless)

**Permission errors:**
- Role needs `EXECUTE ALERT` and `EXECUTE MANAGED ALERT` on account
- Role needs `CREATE ALERT` on schema
- Role needs access to Event Table

**Notifications not received:**
- Verify notification integration is enabled
- Check webhook URL/secret is correct
- For email: verify recipients are allowed

---

## Stopping Points

- ✋ Before creating notification integration
- ✋ Before creating alert
- ✋ Before resuming alert (final activation)

**Resume rule:** Upon user approval, proceed directly without re-asking.

## Output

- Configured notification integration
- Active alert monitoring Event Table
- Alert triggers notifications on matching conditions

