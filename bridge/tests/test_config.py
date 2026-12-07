import pytest

from g2c_bridge.config import DEFAULT_MODEL, ConfigError, Settings


def test_defaults():
    settings = Settings.from_env({})

    assert settings == Settings()
    assert settings.model == DEFAULT_MODEL
    assert settings.effort == "low"
    assert settings.fallbacks is True


def test_overrides():
    settings = Settings.from_env(
        {
            "G2C_MODEL": " claude-haiku-5-5 ",
            "G2C_EFFORT": "medium",
            "G2C_MAX_TOKENS": "4096",
            "G2C_FALLBACKS": "OFF",
            "G2C_HISTORY_TURNS": "0",
        }
    )

    assert settings == Settings(
        model="claude-haiku-5-5", effort="medium", max_tokens=4096, fallbacks=False, history_turns=0
    )


def test_blank_model_falls_back_to_the_default():
    assert Settings.from_env({"G2C_MODEL": "  "}).model == DEFAULT_MODEL


@pytest.mark.parametrize(
    ("env", "reason"),
    [
        ({"G2C_EFFORT": "extreme"}, "G2C_EFFORT must be one of"),
        ({"G2C_FALLBACKS": "maybe"}, "G2C_FALLBACKS must be"),
        ({"G2C_MAX_TOKENS": "lots"}, "G2C_MAX_TOKENS must be a whole number"),
        ({"G2C_MAX_TOKENS": "10"}, "G2C_MAX_TOKENS must be between 1024 and 64000"),
        ({"G2C_HISTORY_TURNS": "51"}, "G2C_HISTORY_TURNS must be between 0 and 50"),
    ],
)
def test_bad_values_are_rejected(env, reason):
    with pytest.raises(ConfigError, match=reason):
        Settings.from_env(env)
