from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def create_pool(url: str, *, min_size: int = 1, max_size: int = 5) -> ConnectionPool:
    """Connection pool whose cursors return rows as dicts."""
    return ConnectionPool(
        url,
        min_size=min_size,
        max_size=max_size,
        kwargs={"row_factory": dict_row},
        open=True,
    )
