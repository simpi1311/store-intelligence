import sys
import os
import pytest
import pytest_asyncio

sys.path.insert(0, os.path.dirname(__file__))

from app.database import engine, Base


@pytest.fixture(autouse=True)
async def setup_database():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)