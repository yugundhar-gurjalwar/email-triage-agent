def test_health_and_emails(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert len(client.get("/api/emails").json()) == 8


def test_run_stores_an_auditable_trace(client):
    r = client.post("/api/emails/1/run").json()
    assert r["category"] == "order_status" and r["needs_human"] is False
    runs = client.get("/api/emails/1/runs").json()
    assert len(runs) == 1 and runs[0]["trace"][0]["node"] == "classify"
    client.post("/api/emails/1/run")
    assert len(client.get("/api/emails/1/runs").json()) == 2  # history is appended, never overwritten


def test_all_seed_emails_run_and_escalations_are_expected(client):
    results = {i: client.post(f"/api/emails/{i}/run").json() for i in range(1, 9)}
    escalated = {i for i, r in results.items() if r["needs_human"]}
    assert escalated == {7, 8}  # the angry customer and the email with no order number


def test_unknown_email_404(client):
    assert client.post("/api/emails/999/run").status_code == 404
