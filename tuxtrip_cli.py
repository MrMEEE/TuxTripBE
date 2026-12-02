import os

import click
from sqlalchemy import MetaData, Table, create_engine, select, update
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash

from database_config import database_url


@click.group()
def cli():
    """Manage a TuxTrip installation."""


@cli.group()
def user():
    """Manage existing users."""


@user.command("set-password")
@click.argument("username", required=False)
def set_password(username):
    """Set an existing user's password (defaults to the configured admin)."""
    username = username or os.environ.get("ADMIN_USERNAME", "admin")
    engine = None
    try:
        engine = create_engine(database_url())
        with engine.connect() as connection:
            users = Table("user", MetaData(), autoload_with=connection)
            user_id = connection.execute(
                select(users.c.id).where(users.c.username == username)
            ).scalar_one_or_none()
        if user_id is None:
            raise click.ClickException(f"User {username!r} does not exist.")
        password = click.prompt(
            "New password", hide_input=True, confirmation_prompt=True
        )
        if not password:
            raise click.ClickException("Password must not be empty.")
        with engine.begin() as connection:
            result = connection.execute(
                update(users).where(
                    users.c.id == user_id, users.c.username == username
                ).values(
                    password_hash=generate_password_hash(password)
                )
            )
            if result.rowcount != 1:
                raise click.ClickException("User changed during the password update.")
    except SQLAlchemyError as exc:
        raise click.ClickException(f"Database error: {exc}") from exc
    finally:
        if engine is not None:
            engine.dispose()
    click.echo(f"Password updated for {username}.")
