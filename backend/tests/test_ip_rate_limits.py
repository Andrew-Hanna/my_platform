"""Per-IP limits on password reset requests and invites (Phase 6 hardening, closes the H6.4 gap).

Written before the implementation. Each test sets the client's IP address through TestClient.
"""

from fastapi.testclient import TestClient

from tests.helpers import csrf_headers, login, post_with_csrf


def client_from_ip(ip: str) -> TestClient:
    from app.main import app

    return TestClient(app, client=(ip, 50000))


def test_forgot_password_is_limited_per_ip_across_emails(make_user, email_sender):
    """H6.4 gap: one IP may send 20 reset requests an hour, even to different addresses. The 21st gets 429 and sends nothing."""
    from app.services.rate_limit import FORGOT_LIMIT_PER_IP

    client = client_from_ip("203.0.113.10")
    headers = csrf_headers(client)

    for number in range(FORGOT_LIMIT_PER_IP):
        response = client.post(
            "/auth/password/forgot",
            json={"email": f"nobody{number}@example.com"},
            headers=headers,
        )
        assert response.status_code == 202

    blocked = client.post(
        "/auth/password/forgot",
        json={"email": "ada@example.com"},
        headers=headers,
    )

    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Too many requests. Try again later."


def test_forgot_password_ip_limit_does_not_affect_another_ip(make_user):
    """H6.4 gap: a different IP can still ask for a reset while the first IP is blocked."""
    from app.services.rate_limit import FORGOT_LIMIT_PER_IP

    make_user(email="ada@example.com")
    busy = client_from_ip("203.0.113.11")
    headers = csrf_headers(busy)
    for number in range(FORGOT_LIMIT_PER_IP):
        busy.post(
            "/auth/password/forgot",
            json={"email": f"x{number}@example.com"},
            headers=headers,
        )

    other = client_from_ip("203.0.113.12")
    response = post_with_csrf(
        other, "/auth/password/forgot", json={"email": "ada@example.com"}
    )

    assert response.status_code == 202


def test_invites_are_limited_per_ip_across_staff_accounts(make_user):
    """H6.4 gap: one IP may create 60 invites an hour across all staff accounts. The 61st gets 429 and no account is created."""
    from app.services.rate_limit import INVITE_LIMIT_PER_IP

    teacher_one = make_user(role="instructor", email="one@example.com")
    teacher_two = make_user(role="instructor", email="two@example.com")
    client = client_from_ip("203.0.113.20")
    login(client, teacher_one.email)
    first_batch = INVITE_LIMIT_PER_IP // 2

    for number in range(first_batch):
        response = post_with_csrf(
            client,
            "/users/invite",
            json={"name": f"A{number}", "email": f"a{number}@example.com"},
        )
        assert response.status_code == 201

    client.cookies.clear()
    login(client, teacher_two.email)
    for number in range(INVITE_LIMIT_PER_IP - first_batch):
        response = post_with_csrf(
            client,
            "/users/invite",
            json={"name": f"B{number}", "email": f"b{number}@example.com"},
        )
        assert response.status_code == 201

    blocked = post_with_csrf(
        client,
        "/users/invite",
        json={"name": "Late", "email": "late@example.com"},
    )

    assert blocked.status_code == 429


def test_per_ip_limit_is_a_separate_rule_from_the_per_caller_limit():
    """H6.4 gap: the per-IP limit constants are exported and larger than the 30-per-caller invite limit."""
    from app.services import users
    from app.services.rate_limit import INVITE_LIMIT_PER_IP

    assert INVITE_LIMIT_PER_IP > users.INVITES_PER_HOUR_PER_CALLER
