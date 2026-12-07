"""Optional Supabase accounts: used only when SUPABASE_URL and SUPABASE_ANON_KEY are set.

Each browser session gets its own client, signed in as that student, so row
level security (database/schema.sql) keeps histories private. The client is
never cached or shared between sessions.
"""
import logging
import os

from database.repo_supabase import make_client


def configured():
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_ANON_KEY"))


def authenticate(email, password, create):
    """(client, user_id, "") on success, otherwise (None, None, why)."""
    try:
        client = make_client()
        credentials = {"email": email, "password": password}
        answer = (client.auth.sign_up(credentials) if create
                  else client.auth.sign_in_with_password(credentials))
    except Exception as error:  # wrong password, paused project, no network...
        logging.getLogger(__name__).warning("cloud sign-in failed: %s", type(error).__name__)
        reason = str(getattr(error, "message", "") or "")
        if reason and len(reason) < 120 and "<" not in reason:
            return None, None, f"Could not sign in: {reason}"
        return None, None, "Could not reach the account service. Try again in a minute."
    if answer.session is None:
        return None, None, "Check your email to confirm the account, then sign in."
    return client, answer.user.id, ""
