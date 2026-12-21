from databricks.sdk import WorkspaceClient

def create_client(host, auth_type, client_id="", client_secret="", token=""):
    host = host.strip().rstrip("/")
    if not host.startswith("https://"):
        raise ValueError("Workspace URL must start with https://")

    if auth_type == "OAuth":
        # SDK's browser-based OAuth flow; no Databricks CLI installation required.
        client = WorkspaceClient(host=host, auth_type="external-browser")
    elif auth_type == "Service Principal":
        if not client_id.strip() or not client_secret:
            raise ValueError("Enter both Service Principal client ID and secret.")
        client = WorkspaceClient(host=host, client_id=client_id.strip(), client_secret=client_secret, auth_type="oauth-m2m")
    elif auth_type == "Personal Access Token":
        if not token.strip():
            raise ValueError("Enter a PAT.")
        client = WorkspaceClient(host=host, token=token.strip(), auth_type="pat")
    else:
        raise ValueError("Select a supported authentication method.")

    client.current_user.me()
    return client
