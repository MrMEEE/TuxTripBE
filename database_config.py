import os


def database_url():
    return os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "tuxtrip.db")
    )
