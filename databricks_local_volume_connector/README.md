# Databricks Local Volume Connector

Windows desktop app for uploading local files into Databricks Unity Catalog Volumes.

## Features
- Workspace URL and authentication configuration
- Browser-based OAuth, Service Principal, or Personal Access Token
- Choose a local source folder
- Upload existing files (batch)
- Monitor the selected folder for new/modified files
- SHA-256 checksum tracking to skip unchanged files
- CSV, JSON, Parquet or other extensions entered by the user
- Local SQLite state

## Requirements
- Windows 10/11
- Python 3.10+
- A Databricks workspace and Unity Catalog Volume with write permissions

## Run
Double-click `run_app.bat`. The first launch creates a virtual environment and installs dependencies.

## OAuth
OAuth uses the Databricks SDK browser-based login flow. A browser opens for sign-in; the Databricks CLI is not required.

## Service Principal
Provide the workspace URL, client ID, and client secret. The secret is not saved in the app's configuration.

## PAT
Provide workspace URL and token. The token is not saved in the app's configuration.

## Volume permissions
The authenticated identity generally needs permissions such as USE CATALOG, USE SCHEMA and WRITE VOLUME for the target Volume.

Destination example:
`/Volumes/catalog_name/schema_name/volume_name/landing/orders`

## State
Checksum state is stored locally at:
`%USERPROFILE%\\.databricks_local_volume_connector\\connector_state.db`

## Behavior and limitations
- The app monitors the selected folder only (not subfolders).
- Destination uploads use the source filename. Same-named files from different locations would collide; monitoring is currently non-recursive.
- Files are uploaded with overwrite enabled.
- Monitoring reacts to filesystem create/modify events; it does not wait for a file to finish writing, so large files may be attempted before the writer is done.
- OAuth uses the SDK browser-based login and does not require the Databricks CLI.
- This initial version is source code, not a packaged executable.
