from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_full_game_admin_metrics_and_account_flow(test_env):
    app, _session_factory, _store = test_env
    day = date(2026, 12, 9).isoformat()  # Signal & Horizon pack

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        # 0. Preview today's climb before clicking Fly (clock has not started)
        pre = await client.get(
            "/api/game/climb/today",
            params={"device_id": "player-wordle-1", "day_date": day},
        )
        assert pre.status_code == 200
        assert pre.json()["status"] == "not_started"
        assert pre.json()["current_prompt"] is None

        # 1. Start daily climb
        r = await client.post(
            "/api/game/climb/start",
            json={"device_id": "player-wordle-1", "day_date": day},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "in_progress"
        assert data["total_steps"] == 7
        assert data["scoring_version"] == "scoring_v2"

        # 2. Submit 7 creative connected answers from Signal & Horizon pack
        chain = ["astrolabe", "alpenglow", "squall", "permafrost", "caravel", "parhelion", "monolith"]
        for word in chain:
            r = await client.post(
                "/api/game/climb/answer",
                json={"device_id": "player-wordle-1", "answer": word, "day_date": day},
            )
            assert r.status_code == 200
            data = r.json()

        assert data["status"] == "completed"
        assert data["result"] is not None
        assert data["result"]["total_altitude_km"] > 50.0
        assert data["result"]["rarity_model"] == "prompt-conditioned-v2"
        assert data["result"]["config_hash"] != ""
        assert len(data["result"]["emoji_path"]) >= 7
        assert "KÁRMÁN" in data["result"]["share_text"]
        assert data["streak"]["current_streak"] == 1

        # 3. Link optional account and recover on a new device ID
        link = await client.post(
            "/api/game/account/link",
            json={
                "device_id": "player-wordle-1",
                "handle": "skywalker",
                "email": "sky@example.com",
                "pin": "4242",
            },
        )
        assert link.status_code == 200
        assert link.json()["handle"] == "skywalker"

        rec = await client.post(
            "/api/game/account/recover",
            json={"device_id": "player-phone-new", "handle": "skywalker", "pin": "4242"},
        )
        assert rec.status_code == 200
        assert rec.json()["current_streak"] == 1

        # 4. Admin config read + update without deploy
        cfg_resp = await client.get(
            f"/api/admin/configs/{day}", headers={"X-Admin-Key": "test-admin-key"}
        )
        assert cfg_resp.status_code == 200
        cfg_payload = cfg_resp.json()
        put_resp = await client.put(
            f"/api/admin/configs/{day}",
            headers={"X-Admin-Key": "test-admin-key"},
            json={
                "day_date": day,
                "title": "Updated Without Deploy",
                "scoring_version": "scoring_v2",
                "config": cfg_payload["config"],
            },
        )
        assert put_resp.status_code == 200
        assert put_resp.json()["title"] == "Updated Without Deploy"

        # 5. Metrics dashboard endpoint
        m_resp = await client.get("/api/metrics/overview")
        assert m_resp.status_code == 200
        metrics = m_resp.json()
        assert metrics["total_players"] >= 1
        assert metrics["total_climbs"] >= 1
        assert metrics["overall_rarity_mae"] is not None
