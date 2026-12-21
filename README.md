# Databricks_Ingestion_tool


## Overview

The **Databricks Local File Ingestion Connector** is a Python-based desktop application that automatically monitors files in a local Windows directory and uploads new or modified files to a Databricks Unity Catalog Volume.

The application simplifies data ingestion from on-premises or local environments into Databricks by eliminating the need for users to manually upload files.

It continuously tracks file changes, detects newly added or modified files, and transfers them to the configured Databricks destination.

## Key Features

- **Databricks Connectivity:** Connects to a Databricks workspace using configured authentication credentials.
- **Local Folder Monitoring:** Monitors a user-defined local directory for new and modified files.
- **Automatic File Upload:** Automatically uploads detected files to a specified Unity Catalog Volume.
- **Duplicate Detection:** Uses SHA-256 file hashing to identify unchanged files and prevent unnecessary re-uploads.
- **Modified File Detection:** Detects changes in existing files and uploads updated versions.
- **Bulk Upload:** Supports uploading existing files from the source directory when monitoring begins.
- **Start/Stop Monitoring:** Provides controls to start and stop the file monitoring process.
- **Connection Status:** Displays the current Databricks connection status.
- **Upload Tracking:** Maintains file-processing states to avoid repeatedly uploading unchanged files.

## Architecture

The application follows a simple local-to-cloud ingestion architecture.


+---------------------------+
|     Local Windows PC      |
|                           |
|  Source Directory         |
|  C:\Data\Orders           |
+-------------+-------------+
              |
              v
+---------------------------+
|   Python Desktop App      |
|                           |
|  1. Monitor Directory     |
|  2. Detect File Changes   |
|  3. Calculate SHA-256     |
|  4. Check File State      |
|  5. Upload New/Modified   |
+-------------+-------------+
              |
              v
+---------------------------+
|    Databricks Workspace   |
|                           |
|  Unity Catalog Volume     |
|                           |
|  /Volumes/catalog/schema/ |
|  volume/landing/          |
+---------------------------+


## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Application development |
| Databricks SDK | Databricks workspace connectivity and file operations |
| Unity Catalog Volumes | Cloud file storage destination |
| SHA-256 | File change detection |
| Watchdog / File Monitoring | Local directory monitoring |
| JSON / Local State | Tracking previously processed files |
| Batch Script | Application startup on Windows |



## How It Works

### 1. Connect to Databricks
The user provides the Databricks workspace details and authentication credentials. The application establishes a connection with the workspace.

### 2. Select the Local Directory
The application monitors a configured local directory containing files that need to be ingested.

Example:

```text
C:\DatabricksConnector\source\orders\
```

### 3. Monitor File Changes
The application continuously monitors the source directory for:
- Newly created files.
- Modified existing files.
- Files that have not previously been uploaded.

### 4. Detect Duplicate Files
The application calculates a SHA-256 hash for each file and compares it with the previously recorded hash.

- If the file is new, it is uploaded.
- If the file has changed, it is uploaded again.
- If the file is unchanged, the upload is skipped.

This avoids unnecessary data transfers.

### 5. Upload Files to Databricks
Detected files are uploaded to the configured Unity Catalog Volume.

Example destination:

```text
/Volumes/databricks-connector/volume/volume/landing/on-prem/app_orders/
```

### 6. Track Upload Status
The application maintains file-processing information so that unchanged files are not uploaded repeatedly.

## Application Usage

1. Launch the application.
2. Enter the Databricks workspace connection details.
3. Click **Connect**.
4. Configure or select the local source directory.
5. Configure the destination Unity Catalog Volume.
6. Click **Upload Existing Files** to upload files already present in the directory.
7. Click **Start Monitoring** to enable automatic file detection and uploads.
8. Use **Stop Monitoring** when automatic ingestion is no longer required.

## Installation and Setup

### Prerequisites

- Windows operating system.
- Python installed and available in the system PATH.
- Access to a Databricks workspace.
- Appropriate permissions to write files to the destination Unity Catalog Volume.
- Valid Databricks authentication credentials.

### Run the Application

The startup script handles the application environment and required dependencies according to the project configuration.


## Example Use Case

Consider an organization that receives daily order files from an on-premises application.

Instead of manually uploading each file to Databricks:

1. The order files are placed in a local folder.
2. The connector detects newly added files.
3. It checks whether the file has already been uploaded or modified.
4. New or modified files are automatically transferred to Databricks.
5. The files become available in the Unity Catalog Volume for downstream ingestion pipelines.

This enables a simple and automated bridge between local file systems and Databricks.

## Future Enhancements

- Support for multiple source directories.
- Configurable file extensions and filtering rules.
- Upload retry mechanism and improved error handling.
- Detailed ingestion logs and reporting.
- Support for additional authentication mechanisms.
- Integration with Databricks Auto Loader for downstream processing.

## Important Notes

- The application requires an active internet connection to communicate with Databricks.
- The configured Databricks identity must have the required permissions on the destination Volume.
- Avoid storing credentials directly in source code or committing them to Git.
- Large files should be tested against the configured upload and network limits.
- File uploads should be completed before downstream ingestion processes consume the files.
