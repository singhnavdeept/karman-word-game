from app.scoring.simulate import simulate_population


def test_simulation_hits_mesosphere_median_and_karman_tail():
    summary = simulate_population(num_players=400, scoring_version="scoring_v2")
    assert 50.0 <= summary["median_km"] <= 80.0
    assert summary["p95_km"] >= 100.0
    assert 0.02 <= summary["karman_rate"] <= 0.20
