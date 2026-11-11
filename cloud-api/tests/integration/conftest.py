"""Vrais services dans Docker (testcontainers). Lancer : pytest -m integration."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text

CLOUD_API = Path(__file__).resolve().parents[2]


def _docker_available() -> bool:
    try:
        import docker

        docker.from_env().ping()
    except Exception:
        return False
    return True


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    here = Path(__file__).parent
    docker_ok: bool | None = None
    for item in items:
        if here not in Path(item.fspath).parents:
            continue
        item.add_marker(pytest.mark.integration)
        if docker_ok is None:
            docker_ok = _docker_available()
        if not docker_ok:
            item.add_marker(pytest.mark.skip(reason="Docker is not running"))


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine", driver="psycopg") as postgres:
        yield postgres.get_connection_url()


@pytest.fixture(scope="session")
def alembic_config(postgres_url: str) -> Config:
    config = Config(str(CLOUD_API / "alembic.ini"))
    config.set_main_option("script_location", str(CLOUD_API / "migrations"))
    config.attributes["database_url"] = postgres_url
    return config


@pytest.fixture(scope="session")
def postgres_engine(postgres_url: str, alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    engine = create_engine(postgres_url)
    yield engine
    engine.dispose()


@pytest.fixture
def clean_engine(postgres_engine: Engine) -> Engine:
    with postgres_engine.begin() as connection:
        connection.execute(text("TRUNCATE alerts"))
    return postgres_engine
