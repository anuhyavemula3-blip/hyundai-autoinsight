from app.config import Settings


def _url(raw: str) -> str:
    return Settings(database_url=raw, _env_file=None).database_url


def test_database_url_tolerates_paste_artifacts():
    good = "postgresql://user:pw@host.example/db?sslmode=require&channel_binding=require"
    assert _url(good) == good
    assert _url(f'"{good}"') == good
    assert _url(f"DATABASE_URL={good}\r\n") == good
    assert _url("postgresql://user:pw@host.example/db?sslmode=require\r\n&channel_binding=require") == good
    assert _url("   ").startswith("sqlite:///")
