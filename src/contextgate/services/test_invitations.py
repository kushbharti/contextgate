"""Invitation tests. Run:  uv run python -m contextgate.services.test_invitations"""

import hashlib
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from contextgate.api.main import create_app
from contextgate.auth.principal import Principal
from contextgate.core.errors import PermissionDeniedError
from contextgate.db.session import get_admin_session_factory, get_session_factory
from contextgate.security.service import load_principal
from contextgate.services.invitation_service import create_invitation

client = TestClient(create_app())

ACME_ADMIN = ("acme-hospital", "admin@acme.test", "Admin-Acme-2026!")
BETA_ADMIN = ("beta-clinic", "admin@beta.test", "Admin-Beta-2026!")
NEW_PASSWORD = "Employee-Pass-2026!"

passed = []


def run_test(name, test_function):
    try:
        test_function()
        passed.append(True)
        print("PASS  " + name)
    except Exception as error:
        passed.append(False)
        print("FAIL  " + name + "  ->  " + repr(error))


# ---------- helpers ----------

def login(tenant, email, password):
    return client.post(
        "/auth/login", json={"tenant_slug": tenant, "email": email, "password": password}
    )


def token_of(account):
    response = login(*account)
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def headers(token):
    return {"Authorization": "Bearer " + token}


def new_email():
    return "invite-test-" + uuid4().hex[:8] + "@acme.test"


def invite(admin_token, email, role="doctor"):
    return client.post(
        "/users/invitations", headers=headers(admin_token),
        json={"email": email, "role": role, "full_name": "Test Person"},
    )


def accept(token, password=NEW_PASSWORD):
    return client.post("/auth/accept-invite", json={"token": token, "password": password})


def cleanup():
    with get_admin_session_factory()() as admin:
        admin.execute(text("DELETE FROM users WHERE email LIKE 'invite-test-%'"))
        admin.execute(text("DELETE FROM user_invitations WHERE email LIKE 'invite-test-%'"))
        admin.commit()


def sql_count(query, **params):
    with get_admin_session_factory()() as admin:
        return admin.execute(text(query), params).scalar()


# ---------- tests ----------

def test_invite_created():
    response = invite(token_of(ACME_ADMIN), new_email())
    assert response.status_code == 201, response.text
    body = response.json()
    assert "." in body["invitation_token"]
    assert "password" not in str(body).lower()


def test_token_is_stored_hashed():
    token = invite(token_of(ACME_ADMIN), new_email()).json()["invitation_token"]
    hashed = hashlib.sha256(token.encode()).hexdigest()
    assert sql_count("SELECT count(*) FROM user_invitations WHERE token_hash = :t", t=token) == 0
    assert sql_count("SELECT count(*) FROM user_invitations WHERE token_hash = :t", t=hashed) == 1


def test_existing_email_is_refused():
    assert invite(token_of(ACME_ADMIN), "admin@acme.test").status_code == 409


def test_unknown_role_is_refused():
    assert invite(token_of(ACME_ADMIN), new_email(), role="no_such_role").status_code == 404


def test_employee_flow():
    admin = token_of(ACME_ADMIN)
    email = new_email()
    invitation = invite(admin, email).json()

    result = accept(invitation["invitation_token"])
    assert result.status_code == 200, result.text
    assert result.json()["tenant_slug"] == "acme-hospital", result.json()

    employee = login("acme-hospital", email, NEW_PASSWORD)
    assert employee.status_code == 200, employee.text
    employee_token = employee.json()["access_token"]

    me = client.get("/auth/me", headers=headers(employee_token)).json()
    assert "answer:ask" in me["scopes"]
    assert "users:manage" not in me["scopes"]

    # an ordinary employee cannot invite anybody
    assert invite(employee_token, new_email()).status_code == 403
    assert client.get("/users/invitations", headers=headers(employee_token)).status_code == 403

    # the admin switches the employee off: old token and login stop working at once
    user_id = me["user_id"]
    assert client.post(f"/users/{user_id}/deactivate", headers=headers(admin)).status_code == 204
    assert client.get("/auth/me", headers=headers(employee_token)).status_code == 401
    assert login("acme-hospital", email, NEW_PASSWORD).status_code == 401

    # and on again
    assert client.post(f"/users/{user_id}/activate", headers=headers(admin)).status_code == 204
    assert login("acme-hospital", email, NEW_PASSWORD).status_code == 200


def test_token_works_only_once():
    token = invite(token_of(ACME_ADMIN), new_email()).json()["invitation_token"]
    assert accept(token).status_code == 200
    assert accept(token).status_code == 400


def test_wrong_tokens_are_refused():
    token = invite(token_of(ACME_ADMIN), new_email()).json()["invitation_token"]
    secret = token.split(".", 1)[1]
    beta_tenant_id = str(load_principal("beta-clinic", "admin@beta.test").tenant_id)

    assert accept("not-a-token").status_code == 400
    assert accept(token.split(".", 1)[0] + "." + "x" * 43).status_code == 400  # wrong secret
    assert accept(beta_tenant_id + "." + secret).status_code == 400  # right secret, other tenant


def test_expired_invitation_is_refused():
    token = invite(token_of(ACME_ADMIN), new_email()).json()["invitation_token"]
    hashed = hashlib.sha256(token.encode()).hexdigest()
    with get_admin_session_factory()() as admin:
        admin.execute(
            text("UPDATE user_invitations SET expires_at = now() - interval '1 hour' "
                 "WHERE token_hash = :h"), {"h": hashed})
        admin.commit()
    assert accept(token).status_code == 400


def test_cancelled_invitation_is_refused():
    admin = token_of(ACME_ADMIN)
    invitation = invite(admin, new_email()).json()
    response = client.delete("/users/invitations/" + invitation["id"], headers=headers(admin))
    assert response.status_code == 204
    assert accept(invitation["invitation_token"]).status_code == 400


def test_short_password_is_refused():
    token = invite(token_of(ACME_ADMIN), new_email()).json()["invitation_token"]
    assert accept(token, password="short").status_code == 422


def test_invitations_are_private_per_tenant():
    email = new_email()
    invite(token_of(ACME_ADMIN), email)
    response = client.get("/users/invitations", headers=headers(token_of(BETA_ADMIN)))
    assert response.status_code == 200
    assert email not in [item["email"] for item in response.json()]


def test_cannot_give_a_bigger_role():
    admin = load_principal("acme-hospital", "admin@acme.test")
    weak_manager = Principal(
        user_id=admin.user_id, tenant_id=admin.tenant_id, email=admin.email,
        roles=frozenset(), scopes=frozenset({"users:manage"}),
    )
    refused = False
    with get_session_factory()() as session:
        try:
            create_invitation(
                session, weak_manager, email=new_email(), role_name="tenant_admin",
                full_name="Test Person",
            )
        except PermissionDeniedError:
            refused = True
    assert refused, "a limited manager could invite a tenant_admin"


def test_admin_cannot_deactivate_self():
    admin = token_of(ACME_ADMIN)
    me = client.get("/auth/me", headers=headers(admin)).json()
    response = client.post(f"/users/{me['user_id']}/deactivate", headers=headers(admin))
    assert response.status_code == 409


cleanup()
run_test("admin can invite", test_invite_created)
run_test("token is saved only as a hash", test_token_is_stored_hashed)
run_test("existing email is refused", test_existing_email_is_refused)
run_test("unknown role is refused", test_unknown_role_is_refused)
run_test("full flow: accept, login, no admin rights, switch off and on", test_employee_flow)
run_test("token works only once", test_token_works_only_once)
run_test("wrong or other-tenant tokens are refused", test_wrong_tokens_are_refused)
run_test("expired invitation is refused", test_expired_invitation_is_refused)
run_test("cancelled invitation is refused", test_cancelled_invitation_is_refused)
run_test("short password is refused", test_short_password_is_refused)
run_test("invitations are private per tenant", test_invitations_are_private_per_tenant)
run_test("admin cannot give a bigger role than their own", test_cannot_give_a_bigger_role)
run_test("admin cannot switch off their own account", test_admin_cannot_deactivate_self)
cleanup()

print()
print(str(sum(passed)) + " of " + str(len(passed)) + " passed")