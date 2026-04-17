---
name: snowpark-profiler
description: "Profile Python UDFs and stored procedures to identify performance bottlenecks. Use when: UDF is slow, procedure takes too long, need to optimize Python code, memory issues, CPU hotspots. Triggers: profile UDF, profile procedure, slow UDF, slow procedure, performance bottleneck, ACTIVE_PYTHON_PROFILER, line profiler, memory profiler."
---

# Profile Snowpark Python Code

Use the Python profiler to identify CPU and memory hotspots in UDFs and stored procedures, then optimize based on findings.

## When to Use

Use this skill when users want to:
- Find why a UDF or stored procedure is slow
- Identify which lines of code consume the most CPU
- Debug memory issues or leaks
- Optimize Python code performance
- Get line-by-line execution timing

## Two Profilers

Snowflake has **two separate profilers** with different mechanisms:

| Feature | Stored Procedure Profiler | UDF Profiler |
|---------|---------------------------|--------------|
| **Status** | GA | **Limited Access (Preview)** |
| **Output** | User-specified stage | Internal event table |
| **Setup** | Create stage, set `PYTHON_PROFILER_TARGET_STAGE` | Grant application roles |
| **Retrieve** | `SNOWFLAKE.CORE.GET_PYTHON_PROFILER_OUTPUT()` | `SNOWFLAKE.LOCAL.GET_PYTHON_UDF_PROFILER_OUTPUT()` |
| **Additional modules** | `PYTHON_PROFILER_MODULES` | `PYTHON_UDF_PROFILER_MODULES` |
| **Results delay** | Immediate | 15-20 seconds |

**Both use:** `ALTER SESSION SET ACTIVE_PYTHON_PROFILER = 'LINE'` or `'MEMORY'`

---

## Workflow

### Step 1: Determine Object Type and Check Access

**Ask user** what they want to profile, then check access:

```sql
-- Check if user has UDF profiler access (Limited Access feature)
-- Try to call the function - if it fails, UDF profiler is not available
SELECT * FROM TABLE(SNOWFLAKE.LOCAL.GET_PYTHON_UDF_PROFILER_OUTPUT('00000000-0000-0000-0000-000000000000')) LIMIT 0;
```

**If the query succeeds** (even with empty results): UDF profiler is available.

**If the query fails** with "Unknown function" or "Object does not exist": UDF profiler is NOT available for this account.

**Alternative check** - see if the application role exists:
```sql
SHOW APPLICATION ROLES IN APPLICATION SNOWFLAKE;
-- Look for PROFILER_USER or PROFILER_EVENTS_ADMIN in results
```

**Route based on results:**
- Stored Procedure → Always available (GA), use stage-based profiler
- UDF + access confirmed → Use Limited Access profiler
- UDF + no access → Offer alternatives:
  ```
  The UDF profiler is in Limited Access (Preview) and not available for your account.
  
  Options:
  1. Convert your UDF to a stored procedure temporarily for profiling (I can help with this)
  2. Add logging/tracing to your UDF to identify bottlenecks
  3. Contact Snowflake support to request UDF profiler access
  
  Would you like me to help convert your UDF to a stored procedure for profiling?
  ```
  
  **If user wants conversion:** Create a wrapper stored procedure that calls the UDF logic, profile it, then help convert findings back to UDF optimizations.

---

# Stored Procedure Profiler (GA)

Use this section for **stored procedures**.

### Step 2a: Set Up Profiler Output Stage

**Create a stage** for profiler output:

```sql
-- Temporary stage (output only for this session)
CREATE TEMPORARY STAGE profiler_output;

-- OR permanent stage (preserve output across sessions)
CREATE STAGE IF NOT EXISTS <database>.<schema>.profiler_output;
```

**Set the profiler target stage:**

```sql
ALTER SESSION SET PYTHON_PROFILER_TARGET_STAGE = '<database>.<schema>.profiler_output';
```

### Step 3a: Enable Profiling

```sql
-- LINE profiler (CPU time per line)
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = 'LINE';

-- OR MEMORY profiler (memory per line)
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = 'MEMORY';
```

### Step 4a: Execute and Retrieve

```sql
-- Call your procedure
CALL <database>.<schema>.<procedure_name>(<args>);

-- Get profiler output
SELECT SNOWFLAKE.CORE.GET_PYTHON_PROFILER_OUTPUT(LAST_QUERY_ID());
```

**Output file location:** `@<stage>/<query_id>_<sproc_name>.lprof` or `.mprof`

### Step 5a: Disable Profiling

```sql
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = '';
ALTER SESSION UNSET PYTHON_PROFILER_TARGET_STAGE;
```

---

# UDF Profiler (Limited Access)

Use this section for **UDFs**. This feature is in **Limited Access (Preview)**.

Reference: [UDF Profiler Documentation](https://docs.snowflake.com/en/LIMITEDACCESS/udf-profiler/developer-guide/udf/python/profiling-udf-handlers)

### Step 2b: Grant Required Roles

The UDF profiler uses an internal event table. Grant the required application role:

```sql
USE ROLE ACCOUNTADMIN;
CREATE ROLE PROFILER_ROLE;
GRANT APPLICATION ROLE SNOWFLAKE.PROFILER_USER TO ROLE PROFILER_ROLE;
GRANT ROLE PROFILER_ROLE TO USER <username>;
```

**Roles:**
- `PROFILER_USER` - Read profiler results
- `PROFILER_EVENTS_ADMIN` - Manage data in the event table (select, truncate, drop)

### Step 3b: Enable Profiling

```sql
-- LINE profiler (CPU time per line)
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = 'LINE';

-- OR MEMORY profiler (memory per line)
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = 'MEMORY';
```

### Step 4b: Execute and Retrieve

```sql
-- Execute your UDF
SELECT <database>.<schema>.<function_name>(col) FROM <table> LIMIT 100;

-- Wait 15-20 seconds for results to be available

-- Get profiler output
SELECT * FROM TABLE(SNOWFLAKE.LOCAL.GET_PYTHON_UDF_PROFILER_OUTPUT('<query_id>'));
```

**Note:** Results are stored in `SNOWFLAKE.LOCAL.PROFILER_EVENTS_RAW` and typically available 15-20 seconds after execution.

### Step 5b: Disable Profiling

```sql
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = '';
```

---

## Profile Additional Modules

To include imported modules in profiling:

**For Stored Procedures:**
```sql
ALTER SESSION SET PYTHON_PROFILER_MODULES = 'my_module, other_module';
```

**For UDFs:**
```sql
ALTER SESSION SET PYTHON_UDF_PROFILER_MODULES = 'my_module, other_module';
```

---

## Interpret LINE Profiler Results

**Sample output:**

```
Handler Name: main
Python Runtime Version: 3.12
Modules Profiled: ['main_module']
Timer Unit: 0.001 s

Total Time: 8.96127 s
File: _udf_code.py
Function: main at line 4

Line #      Hits        Time  Per Hit   % Time  Line Contents
==============================================================
     4                                           def main(session, last_n, total):
     8         2       7248.4   3624.2     80.9      session.sql('''...''').collect()
    20         1       1528.4   1528.4     17.1      pandas_df = df.to_pandas()
```

| Column | Meaning |
|--------|---------|
| Hits | Number of times line executed |
| Time | Total time (milliseconds) |
| Per Hit | Average time per execution |
| % Time | Percentage of total time |

**Focus on:** Lines with highest `% Time` values.

---

## Interpret MEMORY Profiler Results

**Sample output:**

```
Line #   Mem usage    Increment  Occurrences  Line Contents
=============================================================
     4    245.3 MiB    245.3 MiB           1   def main(session, last_n, total):
    20    327.9 MiB     82.1 MiB           1       pandas_df = df.to_pandas()
    22    320.9 MiB     -8.0 MiB           1       del pandas_df
```

| Column | Meaning |
|--------|---------|
| Mem usage | Total memory at this point |
| Increment | Memory allocated (negative = freed) |

**Focus on:** Lines with large positive `Increment` values.

---

## Common Optimizations

| Pattern | Symptom | Fix |
|---------|---------|-----|
| SQL in loop | `.collect()` high % time | Batch operations |
| `to_pandas()` | Large memory increment | Process in chunks |
| Import inside function | Import shows high % time | Move to module level |
| String concatenation | `+=` in loop | Use `''.join()` |

---

## Limitations

**Both profilers:**
- Recursive profiling not supported (only top-level functions)
- SPROCs/UDFs created via `Session.sproc.register` / `Session.udf.register` not supported
- Functions running in parallel through `joblib` not profiled

**UDF Profiler (Limited Access):**
- 15-20 second delay before results available
- Profiling third-party modules not supported
- Output not saved if UDF execution fails

---

## Quick Reference

### Stored Procedure (GA)
```sql
CREATE TEMPORARY STAGE profiler_output;
ALTER SESSION SET PYTHON_PROFILER_TARGET_STAGE = 'db.schema.profiler_output';
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = 'LINE';
CALL my_procedure();
SELECT SNOWFLAKE.CORE.GET_PYTHON_PROFILER_OUTPUT(LAST_QUERY_ID());
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = '';
```

### UDF (Limited Access)
```sql
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = 'LINE';
SELECT my_udf(col) FROM my_table LIMIT 100;
-- Wait 15-20 seconds
SELECT * FROM TABLE(SNOWFLAKE.LOCAL.GET_PYTHON_UDF_PROFILER_OUTPUT('<query_id>'));
ALTER SESSION SET ACTIVE_PYTHON_PROFILER = '';
```

---

## Stopping Points

- ✋ **Step 1**: Confirm object type (procedure vs UDF)
- ✋ **Step 2a/2b**: Before setup (DDL/role grants)
- ✋ After analysis, before suggesting code changes
- ✋ Remind to disable profiling when done

---

## Output

- Profiler enabled via session parameters
- Code executed with profiling
- Results retrieved and analyzed
- Hotspots identified
- Optimization recommendations
- Profiler disabled
