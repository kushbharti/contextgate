"""Seed the synthetic documents through the real API.

The API must be running. Start the worker too, so the files get parsed.

    uv run python -m contextgate.corpus.seed           (add what is missing)
    uv run python -m contextgate.corpus.seed --reset   (delete the corpus documents first)

Passwords are read from environment variables named CORPUS_PASSWORD_<TENANT>, for
example CORPUS_PASSWORD_ACME_HOSPITAL. If a variable is missing, the script asks for it.
Running it twice is safe: documents that already exist (same owner and title) are skipped.
"""

import getpass
import os
import sys
import time

import httpx

from contextgate.corpus.documents import DOCUMENTS
from contextgate.corpus.files import build_file

API_URL = os.environ.get("CORPUS_API_URL", "http://127.0.0.1:8000")

# The user who uploads (and so owns) the documents of each tenant.
OWNERS = {
    "acme-hospital": "admin@acme.test",
    "beta-clinic": "admin@beta.test",
}

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "md": "text/markdown",
    "txt": "text/plain",
}

WAIT_SECONDS = 90


def fail(message: str) -> None:
    print(message)
    sys.exit(1)


def ask_password(tenant: str, email: str) -> str:
    variable = "CORPUS_PASSWORD_" + tenant.upper().replace("-", "_")
    password = os.environ.get(variable)
    if not password:
        password = getpass.getpass(f"Password for {email} ({tenant}): ")
    return password


def login(client: httpx.Client, tenant: str) -> dict:
    """Log in as the owner of the tenant and return the Authorization header."""
    email = OWNERS[tenant]
    body = {
        "tenant_slug": tenant,
        "email": email,
        "password": ask_password(tenant, email),
    }
    response = client.post("/auth/login", json=body)
    if response.status_code != 200:
        fail(f"Login failed for {email} in {tenant} (HTTP {response.status_code}).")
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def my_documents(client: httpx.Client, headers: dict) -> dict:
    """Return {title: id} for the documents this user owns."""
    response = client.get("/documents", params={"limit": 200}, headers=headers)
    if response.status_code != 200:
        fail(f"Could not list documents (HTTP {response.status_code}).")
    result = {}
    for document in response.json():
        if document["is_owner"]:
            result[document["title"]] = document["id"]
    return result


def delete_document(client: httpx.Client, headers: dict, document_id: str) -> None:
    response = client.delete(f"/documents/{document_id}", headers=headers)
    if response.status_code != 204:
        fail(f"Could not delete document {document_id} (HTTP {response.status_code}).")


def upload(client: httpx.Client, headers: dict, url: str, filename: str,
           doc_format: str, text: str, form: dict) -> dict:
    """Upload one file (new document or new version) and return the JSON answer."""
    file_bytes = build_file(doc_format, text)
    files = {"file": (filename, file_bytes, CONTENT_TYPES[doc_format])}
    response = client.post(url, files=files, data=form, headers=headers)
    if response.status_code != 201:
        fail(f"Upload of {filename} failed (HTTP {response.status_code}): {response.text}")
    return response.json()


def share(client: httpx.Client, headers: dict, document_id: str, body: dict) -> None:
    response = client.post(f"/documents/{document_id}/acl", json=body, headers=headers)
    # 409 means "already shared", which is fine.
    if response.status_code not in (201, 409):
        fail(f"Sharing failed (HTTP {response.status_code}): {response.text}")


def create_document(client: httpx.Client, headers: dict, doc: dict) -> str:
    """Upload a document with all its versions, then share it. Returns the document id."""
    form = {"title": doc["title"], "visibility": doc["visibility"]}
    first = upload(client, headers, "/documents", doc["filename"], doc["format"], doc["text"], form)
    document_id = first["id"]

    name, extension = os.path.splitext(doc["filename"])
    for number, text in enumerate(doc.get("later_versions", []), start=2):
        version_filename = f"{name}-v{number}{extension}"
        upload(client, headers, f"/documents/{document_id}/versions",
               version_filename, doc["format"], text, {})

    for role in doc["share_roles"]:
        share(client, headers, document_id, {"role": role})
    for email in doc["share_users"]:
        share(client, headers, document_id, {"user_email": email})

    print(f"  created  {doc['title']} ({doc['format']}, {doc['visibility']})")
    return document_id


def wait_for_processing(client: httpx.Client, headers_by_tenant: dict, items: list) -> None:
    """Poll until every version is parsed (ready or failed), or until the time is up."""
    deadline = time.time() + WAIT_SECONDS
    while True:
        waiting = 0
        for item in items:
            headers = headers_by_tenant[item["tenant"]]
            response = client.get(f"/documents/{item['id']}", headers=headers)
            versions = response.json()["versions"]
            item["statuses"] = [version["status"] for version in versions]
            if any(status in ("uploaded", "processing") for status in item["statuses"]):
                waiting += 1
        if waiting == 0:
            return
        if time.time() > deadline:
            print(f"\n{waiting} documents are still waiting. Is the worker running?")
            return
        time.sleep(2)


def print_summary(items: list) -> None:
    print()
    print(f"{'tenant':15} {'title':26} {'format':6} {'visibility':11} version status")
    for item in items:
        statuses = ", ".join(item["statuses"])
        print(f"{item['tenant']:15} {item['title']:26} {item['format']:6} "
              f"{item['visibility']:11} {statuses}")


def seed() -> None:
    reset = "--reset" in sys.argv
    items = []

    with httpx.Client(base_url=API_URL, timeout=60) as client:
        headers_by_tenant = {}
        for tenant in OWNERS:
            headers_by_tenant[tenant] = login(client, tenant)
            print(f"[{tenant}] logged in as {OWNERS[tenant]}")

        for tenant, headers in headers_by_tenant.items():
            print(f"[{tenant}] seeding documents")
            existing = my_documents(client, headers)
            tenant_docs = [doc for doc in DOCUMENTS if doc["tenant"] == tenant]

            if reset:
                for doc in tenant_docs:
                    if doc["title"] in existing:
                        delete_document(client, headers, existing.pop(doc["title"]))
                        print(f"  deleted  {doc['title']}")

            for doc in tenant_docs:
                if doc["title"] in existing:
                    print(f"  exists   {doc['title']}")
                    document_id = existing[doc["title"]]
                else:
                    document_id = create_document(client, headers, doc)
                items.append({
                    "tenant": tenant,
                    "title": doc["title"],
                    "format": doc["format"],
                    "visibility": doc["visibility"],
                    "id": document_id,
                    "statuses": [],
                })

        wait_for_processing(client, headers_by_tenant, items)

    print_summary(items)


if __name__ == "__main__":
    try:
        seed()
    except httpx.ConnectError:
        fail(f"Cannot reach the API at {API_URL}. Is it running?")