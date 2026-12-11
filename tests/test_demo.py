from TallTale.demo import run_demo


def test_demo_runs_offline(cfg):
    out = run_demo(cfg)
    assert out["status"] == "approved" and out["plan_versions"] == 2
    assert out["interpret_garbled"] == "reask"
    assert out["interpret_answer"]["branch"] == "share"
