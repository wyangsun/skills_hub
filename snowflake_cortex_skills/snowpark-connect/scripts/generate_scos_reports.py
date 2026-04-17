#!/usr/bin/env python3
"""
Generate SCOS-compatible CSV reports from SCOS migration outputs.

Reads analysis.json and scanned SCOS comments from migrated files to produce:
  - Reports/Issues.csv
  - Reports/InputFilesInventory.csv
  - Reports/ArtifactDependencyInventory.csv
  - Reports/tool_execution.csv
  - Logs/SCOSMigration-Log-<timestamp>.log

These reports are compatible with dvp-sma-dashboard-generator.

Usage:
    python generate_scos_reports.py \
        --output-dir /path/to/output \
        --analysis /path/to/analysis.json \
        --source-dir /path/to/original/source \
        --project-name "MyProject" \
        --email "user@company.com" \
        --company "Company Inc" \
        --language python
"""

import argparse
import ast
import csv
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

TOOL_VERSION = "scos-migration-1.0.0"

DATA_DIR = Path(__file__).parent / "data"

TECHNOLOGY_MAP = {
    ".py": "Python",
    ".scala": "Scala",
    ".sql": "SQL",
    ".ipynb": "Jupyter",
    ".r": "R",
    ".R": "R",
}

# Well-known third-party Python packages (top-level import name)
KNOWN_THIRD_PARTY_PYTHON = {
    "numpy", "pandas", "scipy", "sklearn", "matplotlib", "seaborn",
    "requests", "flask", "django", "sqlalchemy", "boto3", "botocore",
    "google", "azure", "pyspark", "databricks", "delta", "pyarrow",
    "yaml", "pyyaml", "toml", "dotenv", "pytest", "unittest",
    "snowflake", "cryptography", "paramiko", "jinja2", "click",
    "tqdm", "rich", "loguru", "celery", "redis", "kafka",
    "tensorflow", "torch", "keras", "xgboost", "lightgbm",
}

# Well-known third-party Scala/Java packages (prefix)
KNOWN_THIRD_PARTY_SCALA = {
    "org.apache.spark", "org.apache.hadoop", "org.apache.kafka",
    "com.databricks", "io.delta", "org.scalatest", "org.scalactic",
    "com.typesafe", "akka", "play", "cats", "zio",
    "com.snowflake", "net.snowflake",
}

# Python stdlib top-level modules (subset covering the most common)
PYTHON_STDLIB = {
    "abc", "argparse", "ast", "asyncio", "base64", "bisect",
    "calendar", "cmath", "codecs", "collections", "colorsys",
    "concurrent", "configparser", "contextlib", "copy", "csv",
    "ctypes", "dataclasses", "datetime", "decimal", "difflib",
    "dis", "email", "enum", "errno", "fcntl", "filecmp",
    "fnmatch", "fractions", "functools", "gc", "getpass", "glob",
    "gzip", "hashlib", "heapq", "hmac", "html", "http",
    "importlib", "inspect", "io", "itertools", "json", "keyword",
    "linecache", "locale", "logging", "lzma", "math", "mimetypes",
    "multiprocessing", "numbers", "operator", "os", "pathlib",
    "pickle", "pkgutil", "platform", "pprint", "profile",
    "queue", "random", "re", "reprlib", "resource",
    "secrets", "select", "shelve", "shlex", "shutil", "signal",
    "site", "socket", "sqlite3", "ssl", "stat", "statistics",
    "string", "struct", "subprocess", "sys", "syslog", "tempfile",
    "textwrap", "threading", "time", "timeit", "token", "tokenize",
    "traceback", "types", "typing", "unicodedata", "unittest",
    "urllib", "uuid", "venv", "warnings", "weakref", "xml",
    "xmlrpc", "zipfile", "zipimport", "zlib",
    "__future__", "builtins", "_thread",
}


def load_ewi_mapping(language: str) -> list[dict]:
    """Load EWI code mapping for the given language from CSV.

    Looks in data/<language>/ewi_code_mapping.csv first (new layout),
    then falls back to the legacy data/ewi_code_mapping.csv if the
    language-specific file does not exist.
    """
    lang_dir = DATA_DIR / language / "ewi_code_mapping.csv"
    if lang_dir.exists():
        mapping_path = lang_dir
    else:
        mapping_path = DATA_DIR / "ewi_code_mapping.csv"

    entries = []
    with open(mapping_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["language"] == language:
                entries.append(row)
    return entries


def resolve_ewi_code(
    mapping: list[dict],
    category: str,
    root_cause: str | None,
    element: str = "",
) -> dict:
    """
    Resolve the best EWI code for an issue based on category and root_cause keywords.

    Returns dict with: ewi_code, sma_category, description, doc_url
    """
    root_cause_lower = (root_cause or "").lower()

    # First pass: try keyword-based matching for specific codes
    for entry in mapping:
        kw = entry.get("keyword_pattern", "")
        if not kw:
            continue
        keywords = [k.strip().lower() for k in kw.split("|")]
        if any(k in root_cause_lower for k in keywords):
            desc = entry["description_template"].replace("{element}", element)
            return {
                "ewi_code": entry["ewi_code"],
                "sma_category": entry["sma_category"],
                "description": desc,
                "doc_url": entry["doc_url"],
            }

    # Second pass: match by snowpark_connect_category
    category_normalized = category.strip()
    for entry in mapping:
        if entry["snowpark_connect_category"] == category_normalized and not entry.get("keyword_pattern"):
            desc = entry["description_template"].replace("{element}", element)
            return {
                "ewi_code": entry["ewi_code"],
                "sma_category": entry["sma_category"],
                "description": desc,
                "doc_url": entry["doc_url"],
            }

    # Fallback to Generic
    for entry in mapping:
        if entry["snowpark_connect_category"] == "Generic":
            desc = entry["description_template"].replace("{element}", element)
            return {
                "ewi_code": entry["ewi_code"],
                "sma_category": entry["sma_category"],
                "description": desc,
                "doc_url": entry["doc_url"],
            }

    # Absolute fallback — use language-appropriate code prefix
    fallback_prefix = "SPRKCNTSCL" if any(
        e.get("ewi_code", "").startswith("SPRKCNTSCL") for e in mapping
    ) else "SPRKCNTPY"
    return {
        "ewi_code": f"{fallback_prefix}1000",
        "sma_category": "Conversion Error",
        "description": f"The element '{element}' is not supported for Snowpark Connect",
        "doc_url": "",
    }


def classify_analysis_issue(issue: dict) -> str:
    """Determine the SCOS category from an analysis.json issue entry."""
    root_cause = (issue.get("root_cause") or "").lower()
    explanation = (issue.get("explanation") or "").lower()
    combined = root_cause + " " + explanation

    if any(kw in combined for kw in ["rdd", "parallelize", "sparkcontext.", ".rdd"]):
        return "RDD"
    if any(kw in combined for kw in ["pyspark.ml", "spark.ml", "org.apache.spark.ml", "ml pipeline", "vectorassembler"]):
        if "mllib" in combined:
            return "Unsupported Module"
        return "Unsupported Module"
    if any(kw in combined for kw in ["streaming", "dstream", "streamingcontext", "org.apache.spark.streaming"]):
        return "Unsupported Module"
    if any(kw in combined for kw in ["pyspark.mllib", "spark.mllib", "org.apache.spark.mllib"]):
        return "Unsupported Module"
    if any(kw in combined for kw in ["graphx", "org.apache.spark.graphx"]):
        return "Unsupported Module"
    if any(kw in combined for kw in ["sparksession", "getorcreate", "session.builder"]):
        return "SparkSession"
    if any(kw in combined for kw in ["sparkcontext"]):
        return "SparkContext"
    if any(kw in combined for kw in ["avro", "orc ", "delta format", "binaryfile"]):
        return "Unsupported Format"
    if "save mode" in combined:
        return "Unsupported Save Mode"
    if "no-op" in combined or "no op" in combined or "silently ignored" in combined:
        return "No-Op Config"
    if any(kw in combined for kw in ["udf", "cloudpickle", "serializ"]):
        return "UDF Serialization"
    if any(kw in combined for kw in ["performance", "stage", "slower"]):
        return "Performance Optimization"
    if "snowflake connector" in combined or "snowflakesession" in combined:
        return "Recommended Improvement"

    return "Generic"


def parse_scos_comment(line: str, line_num: int, file_path: str, language: str) -> dict | None:
    """Parse a SCOS comment line and return an issue dict, or None."""
    prefix = "//" if language == "scala" else "#"

    pattern = rf"^\s*{re.escape(prefix)}\s*SCOS:\s*(.*)"
    m = re.match(pattern, line)
    if not m:
        return None

    body = m.group(1).strip()

    if body.startswith("TODO -") or body.startswith("TODO:"):
        return {
            "snowpark_connect_category": "Snowpark Connect TODO",
            "description": body,
            "line": line_num,
            "file": file_path,
        }
    elif body.startswith("Performance tip -") or body.startswith("Performance tip:"):
        return {
            "snowpark_connect_category": "Snowpark Connect Performance",
            "description": body,
            "line": line_num,
            "file": file_path,
        }
    else:
        return {
            "snowpark_connect_category": "Snowpark Connect Fix",
            "description": body,
            "line": line_num,
            "file": file_path,
        }


def scan_scos_comments(migrated_dir: str, language: str) -> list[dict]:
    """Scan migrated files for SCOS comments and return issue dicts."""
    issues = []
    ext = ".scala" if language == "scala" else ".py"

    for root, _dirs, files in os.walk(migrated_dir):
        for fname in files:
            if not fname.endswith(ext):
                continue
            fpath = os.path.join(root, fname)
            rel_path = os.path.relpath(fpath, migrated_dir)
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    for i, line in enumerate(f, start=1):
                        parsed = parse_scos_comment(line, i, rel_path, language)
                        if parsed:
                            issues.append(parsed)
            except OSError:
                continue
    return issues


def generate_issues_csv(
    analysis_path: str,
    migrated_dir: str,
    output_dir: str,
    language: str,
    mapping: list[dict],
) -> int:
    """Generate Reports/Issues.csv. Returns count of rows written."""
    reports_dir = os.path.join(output_dir, "Reports")
    os.makedirs(reports_dir, exist_ok=True)
    csv_path = os.path.join(reports_dir, "Issues.csv")

    rows = []

    # Source 1: analysis.json
    if os.path.exists(analysis_path):
        with open(analysis_path, "r", encoding="utf-8") as f:
            analysis = json.load(f)

        for issue in analysis:
            category = classify_analysis_issue(issue)
            code_snippet = issue.get("code", "")
            element = code_snippet[:80] if code_snippet else ""
            resolved = resolve_ewi_code(mapping, category, issue.get("root_cause"), element)

            lines_str = issue.get("lines", "")
            line_num = ""
            if lines_str:
                line_num = lines_str.split("-")[0]

            file_id = issue.get("file", "")
            if migrated_dir and file_id.startswith(migrated_dir):
                file_id = os.path.relpath(file_id, migrated_dir)
            file_id = file_id.replace("\\", "/").lstrip("/")

            description = issue.get("root_cause") or issue.get("explanation") or resolved["description"]

            rows.append({
                "Code": resolved["ewi_code"],
                "Description": description,
                "Category": resolved["sma_category"],
                "FileId": file_id,
                "Line": line_num,
                "Column": "",
                "Url": resolved["doc_url"],
            })

    # Source 2: SCOS comments in migrated files
    if migrated_dir and os.path.isdir(migrated_dir):
        comments = scan_scos_comments(migrated_dir, language)
        for c in comments:
            resolved = resolve_ewi_code(mapping, c["snowpark_connect_category"], c["description"], "")
            rows.append({
                "Code": resolved["ewi_code"],
                "Description": c["description"],
                "Category": resolved["sma_category"],
                "FileId": c["file"].replace("\\", "/").lstrip("/"),
                "Line": str(c["line"]),
                "Column": "",
                "Url": resolved["doc_url"],
            })

    fieldnames = ["Code", "Description", "Category", "FileId", "Line", "Column", "Url"]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"  Issues.csv: {len(rows)} rows written to {csv_path}")
    return len(rows)


def generate_input_files_inventory(
    source_dir: str,
    output_dir: str,
    project_name: str,
    execution_id: str,
) -> int:
    """Generate Reports/InputFilesInventory.csv. Returns count of rows."""
    reports_dir = os.path.join(output_dir, "Reports")
    os.makedirs(reports_dir, exist_ok=True)
    csv_path = os.path.join(reports_dir, "InputFilesInventory.csv")

    rows = []
    for root, _dirs, files in os.walk(source_dir):
        for fname in files:
            fpath = os.path.join(root, fname)
            rel_path = os.path.relpath(fpath, source_dir).replace("\\", "/")
            ext = os.path.splitext(fname)[1].lower()
            tech = TECHNOLOGY_MAP.get(ext, "Other")

            try:
                stat = os.stat(fpath)
                byte_size = stat.st_size
            except OSError:
                byte_size = 0

            loc = 0
            char_len = 0
            parse_result = "Parsed"
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    char_len = len(content)
                    loc = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
            except OSError:
                parse_result = "Error"

            rows.append({
                "Element": fname,
                "ProjectId": project_name,
                "FileId": rel_path,
                "Count": 1,
                "SessionId": execution_id,
                "Extension": ext,
                "Technology": tech,
                "Bytes": byte_size,
                "CharacterLength": char_len,
                "LinesOfCode": loc,
                "ParseResult": parse_result,
                "Ignored": "False",
                "OriginFilePath": fpath,
            })

    fieldnames = [
        "Element", "ProjectId", "FileId", "Count", "SessionId", "Extension",
        "Technology", "Bytes", "CharacterLength", "LinesOfCode", "ParseResult",
        "Ignored", "OriginFilePath",
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"  InputFilesInventory.csv: {len(rows)} rows written to {csv_path}")
    return len(rows)


def extract_python_imports(file_path: str) -> list[tuple[str, str]]:
    """Extract import statements from a Python file. Returns list of (module, full_statement)."""
    imports = []
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append((alias.name, f"import {alias.name}"))
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module:
                    imports.append((module, f"from {module} import ..."))
    except (SyntaxError, OSError):
        pass
    return imports


def extract_scala_imports(file_path: str) -> list[tuple[str, str]]:
    """Extract import statements from a Scala file. Returns list of (package, full_statement)."""
    imports = []
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                m = re.match(r"^\s*import\s+([\w.]+(?:\.\{[^}]+\}|\.\*|\._)?)", line)
                if m:
                    full_import = m.group(1)
                    base = full_import.split(".{")[0].split("._")[0].split(".*")[0]
                    imports.append((base, f"import {full_import}"))
    except OSError:
        pass
    return imports


def classify_dependency(module: str, language: str, source_files: set[str]) -> str:
    """Classify a dependency as UserCodeFile, ThirdPartyLibraries, or UnknownLibraries."""
    if language == "python":
        top_level = module.split(".")[0]

        # Check if it's a local file in the project
        module_as_path = module.replace(".", "/")
        candidates = [
            module_as_path + ".py",
            module_as_path + "/__init__.py",
            os.path.join(module_as_path, "__init__.py"),
        ]
        for c in candidates:
            if c in source_files:
                return "UserCodeFile"

        if top_level in PYTHON_STDLIB:
            return "ThirdPartyLibraries"
        if top_level in KNOWN_THIRD_PARTY_PYTHON:
            return "ThirdPartyLibraries"
        return "UnknownLibraries"

    else:  # scala
        for prefix in KNOWN_THIRD_PARTY_SCALA:
            if module.startswith(prefix):
                return "ThirdPartyLibraries"
        # Check if it matches a local file
        module_as_path = module.replace(".", "/") + ".scala"
        if module_as_path in source_files:
            return "UserCodeFile"
        return "UnknownLibraries"


def generate_artifact_dependency_inventory(
    source_dir: str,
    output_dir: str,
    language: str,
    execution_id: str,
) -> int:
    """Generate Reports/ArtifactDependencyInventory.csv. Returns count of rows."""
    reports_dir = os.path.join(output_dir, "Reports")
    os.makedirs(reports_dir, exist_ok=True)
    csv_path = os.path.join(reports_dir, "ArtifactDependencyInventory.csv")

    ext = ".scala" if language == "scala" else ".py"
    extract_fn = extract_scala_imports if language == "scala" else extract_python_imports

    # Build set of all source files (relative paths)
    source_files = set()
    for root, _dirs, files in os.walk(source_dir):
        for fname in files:
            rel = os.path.relpath(os.path.join(root, fname), source_dir).replace("\\", "/")
            source_files.add(rel)

    rows = []
    for root, _dirs, files in os.walk(source_dir):
        for fname in files:
            if not fname.endswith(ext):
                continue
            fpath = os.path.join(root, fname)
            rel_path = os.path.relpath(fpath, source_dir).replace("\\", "/")

            imports = extract_fn(fpath)
            for module, _stmt in imports:
                dep_type = classify_dependency(module, language, source_files)
                rows.append({
                    "ExecutionId": execution_id,
                    "FileId": rel_path,
                    "Dependency": module,
                    "Type": dep_type,
                    "Success": "True",
                    "StatusDetail": "Parsed",
                    "Arguments": "",
                    "Location": "",
                    "IndirectDependencies": "",
                    "TotalIndirectDependencies": 0,
                    "DirectParents": "",
                    "TotalDirectParents": 0,
                    "IndirectParents": "",
                    "TotalIndirectParents": 0,
                })

    fieldnames = [
        "ExecutionId", "FileId", "Dependency", "Type", "Success", "StatusDetail",
        "Arguments", "Location", "IndirectDependencies", "TotalIndirectDependencies",
        "DirectParents", "TotalDirectParents", "IndirectParents", "TotalIndirectParents",
    ]
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"  ArtifactDependencyInventory.csv: {len(rows)} rows written to {csv_path}")
    return len(rows)


def generate_tool_execution_csv(output_dir: str, execution_id: str) -> None:
    """Generate Reports/tool_execution.csv."""
    reports_dir = os.path.join(output_dir, "Reports")
    os.makedirs(reports_dir, exist_ok=True)
    csv_path = os.path.join(reports_dir, "tool_execution.csv")

    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["ExecutionId", "ToolVersion"])
        writer.writeheader()
        writer.writerow({"ExecutionId": execution_id, "ToolVersion": TOOL_VERSION})

    print(f"  tool_execution.csv: written to {csv_path}")


def generate_log_file(
    output_dir: str,
    project_name: str,
    email: str,
    company: str,
    execution_id: str,
    source_dir: str,
    language: str = "python",
) -> None:
    """Generate Logs/<Language>SnowConvert-Log-<timestamp>.log."""
    logs_dir = os.path.join(output_dir, "Logs")
    os.makedirs(logs_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d.%H%M%S")
    lang_label = "Scala" if language == "scala" else "Python"
    log_path = os.path.join(logs_dir, f"{lang_label}SnowConvert-Log-{timestamp}.log")

    with open(log_path, "w", encoding="utf-8") as f:
        f.write(f"SCOS Migration Log\n")
        f.write(f"==================\n")
        f.write(f"Timestamp: {datetime.now().isoformat()}\n")
        f.write(f"ExecutionId: {execution_id}\n")
        f.write(f"ToolVersion: {TOOL_VERSION}\n")
        f.write(f"ProjectName: {project_name}\n")
        f.write(f"OwnerEmail: {email}\n")
        f.write(f"OwnerCompany: {company}\n")
        f.write(f"SourceDirectory: {source_dir}\n")
        f.write(f"OutputDirectory: {output_dir}\n")

    print(f"  Log file: written to {log_path}")


def main():
    parser = argparse.ArgumentParser(description="Generate SCOS-compatible reports from SCOS migration outputs")
    parser.add_argument("--output-dir", required=True, help="Root output directory (Reports/ and Logs/ will be created here)")
    parser.add_argument("--analysis", default="analysis.json", help="Path to analysis.json (default: analysis.json)")
    parser.add_argument("--source-dir", required=True, help="Original source code directory (for InputFilesInventory)")
    parser.add_argument("--migrated-dir", default=None, help="Migrated _scos directory to scan for SCOS comments (auto-detected if not set)")
    parser.add_argument("--project-name", default="SCOS Migration", help="Project name")
    parser.add_argument("--email", default="", help="Customer email")
    parser.add_argument("--company", default="", help="Customer company")
    parser.add_argument("--language", choices=["python", "scala"], default="python", help="Source language (default: python)")

    args = parser.parse_args()

    output_dir = os.path.abspath(args.output_dir)
    source_dir = os.path.abspath(args.source_dir)
    analysis_path = os.path.abspath(args.analysis)

    # Auto-detect migrated directory
    migrated_dir = args.migrated_dir
    if migrated_dir is None:
        candidate = source_dir + "_scos"
        if os.path.isdir(candidate):
            migrated_dir = candidate
        else:
            migrated_dir = output_dir
    migrated_dir = os.path.abspath(migrated_dir) if migrated_dir else None

    execution_id = str(uuid.uuid4())

    print(f"SCOS Report Generator")
    print(f"=====================")
    print(f"  Output:    {output_dir}")
    print(f"  Analysis:  {analysis_path}")
    print(f"  Source:    {source_dir}")
    print(f"  Migrated:  {migrated_dir}")
    print(f"  Language:  {args.language}")
    print(f"  Execution: {execution_id}")
    print()

    # Load EWI mapping
    print("Loading EWI code mapping...")
    mapping = load_ewi_mapping(args.language)
    print(f"  Loaded {len(mapping)} mapping entries for {args.language}")
    print()

    # Generate all reports
    print("Generating reports...")

    issues_count = generate_issues_csv(
        analysis_path, migrated_dir, output_dir, args.language, mapping
    )

    files_count = generate_input_files_inventory(
        source_dir, output_dir, args.project_name, execution_id
    )

    deps_count = generate_artifact_dependency_inventory(
        source_dir, output_dir, args.language, execution_id
    )

    generate_tool_execution_csv(output_dir, execution_id)

    generate_log_file(
        output_dir, args.project_name, args.email, args.company,
        execution_id, source_dir, args.language
    )

    print()
    print(f"Report generation complete!")
    print(f"  Issues:       {issues_count}")
    print(f"  Input files:  {files_count}")
    print(f"  Dependencies: {deps_count}")
    print(f"  Reports at:   {os.path.join(output_dir, 'Reports')}")
    print(f"  Logs at:      {os.path.join(output_dir, 'Logs')}")


if __name__ == "__main__":
    sys.exit(main() or 0)
