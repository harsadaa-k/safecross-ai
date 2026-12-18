"""Camera-view profiles: a video with config/views/<stem>.yaml gets its own zones/calibration."""
from safecross.config import apply_view_profile, load_config, view_profile_path


def test_real_clip_profile_applies():
    cfg = load_config()
    site_zones = cfg.zones
    path = apply_view_profile(cfg, "data/sample_videos/real/pexels_4834901_crossing_stabilized.mp4")
    assert path is not None
    assert cfg.zones != site_zones and cfg.zones_path.name == "pexels_4834901.zones.json"
    assert cfg.calibration.get("status") == "approximate"
    assert cfg.settings["detector"]["zoom_crossing"] is True
    assert cfg.settings["detector"]["class_map"]          # merged, not replaced


def test_videos_without_profile_keep_site_config():
    cfg = load_config()
    before = (cfg.zones, cfg.calibration, dict(cfg.settings["detector"]))
    assert apply_view_profile(cfg, "data/sample_videos/demo_all_scenarios.mp4") is None
    assert apply_view_profile(cfg, 0) is None              # camera index
    assert (cfg.zones, cfg.calibration, dict(cfg.settings["detector"])) == before
    assert view_profile_path("0") is None
