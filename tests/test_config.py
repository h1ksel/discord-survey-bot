import pytest

from config import ConfigError, load_config


def test_missing_token_raises_friendly_error():
    with pytest.raises(ConfigError, match="DISCORD_TOKEN"):
        load_config({})


def test_admin_ids_are_parsed():
    cfg = load_config({"DISCORD_TOKEN": "x", "ADMIN_USER_IDS": "1, 2,,3", "ADMIN_ROLE_ID": "42"})
    assert cfg.admin_user_ids == {1, 2, 3}
    assert cfg.admin_role_id == 42
    assert cfg.mock_llm is True  # safe default: no quota usage


def test_garbage_id_is_reported():
    with pytest.raises(ConfigError, match="ADMIN_ROLE_ID"):
        load_config({"DISCORD_TOKEN": "x", "ADMIN_ROLE_ID": "abc"})


def test_bad_log_level_is_reported():
    with pytest.raises(ConfigError, match="LOG_LEVEL"):
        load_config({"DISCORD_TOKEN": "x", "LOG_LEVEL": "verbose"})


def test_interview_mode_default_and_validation():
    assert load_config({"DISCORD_TOKEN": "x"}).interview_mode == "thread"
    assert load_config({"DISCORD_TOKEN": "x", "INTERVIEW_MODE": "DM"}).interview_mode == "dm"
    with pytest.raises(ConfigError, match="INTERVIEW_MODE"):
        load_config({"DISCORD_TOKEN": "x", "INTERVIEW_MODE": "email"})
