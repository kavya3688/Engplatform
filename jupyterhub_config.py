import os

c = get_config()  # noqa

# ─────────────────────────────────────────────────────────────
# USER TIERS (free vs premium/paid)
# Source of truth for who can log in, and what resources they get.
# For now this is a plain dict you edit by hand. When you're ready to wire
# this up to real payments (Stripe, etc), this dict gets replaced by a
# lookup against your billing DB - the rest of the config doesn't change.
# ─────────────────────────────────────────────────────────────
USER_TIERS = {
    # username (Google email before the @): tier
    "jane": "premium",
    "bob": "free",
    # add users here
}

TIER_RESOURCES = {
    "free":    {"mem_limit": "1G", "cpu_limit": 0.5},
    "premium": {"mem_limit": "4G", "cpu_limit": 2},
}

# ─────────────────────────────────────────────────────────────
# Authentication
#
# Two modes, switched via AUTH_MODE in .env:
#   AUTH_MODE=dummy   -> quick local testing, ANY username + shared password
#                        logs in (as long as it's in USER_TIERS above).
#                        No Google Cloud setup needed. Use this first.
#   AUTH_MODE=google  -> real "Sign in with Google", restricted to explicit
#                        allowed users. Switch to this once Google OAuth
#                        credentials are set up (see README).
# ─────────────────────────────────────────────────────────────
AUTH_MODE = os.environ.get("AUTH_MODE", "dummy")

if AUTH_MODE == "google":
    c.JupyterHub.authenticator_class = "google"
    c.GoogleOAuthenticator.client_id = os.environ["OAUTH_CLIENT_ID"]
    c.GoogleOAuthenticator.client_secret = os.environ["OAUTH_CLIENT_SECRET"]
    c.GoogleOAuthenticator.oauth_callback_url = os.environ["OAUTH_CALLBACK_URL"]
    if os.environ.get("GOOGLE_WORKSPACE_DOMAIN"):
        c.GoogleOAuthenticator.hosted_domain = [os.environ["GOOGLE_WORKSPACE_DOMAIN"]]
    c.GoogleOAuthenticator.login_service = "Google"
    # JupyterHub usernames = the part of the email before @
    c.GoogleOAuthenticator.username_claim = "email"
    c.GoogleOAuthenticator.allow_all = False
else:
    # Dummy auth for local testing: any username, one shared password.
    # Only usernames present in USER_TIERS are allowed to actually log in.
    c.JupyterHub.authenticator_class = "dummy"
    c.DummyAuthenticator.password = os.environ.get("DUMMY_PASSWORD", "test1234")

# Access is by explicit allow-list only - not open to everyone.
# Anyone not in USER_TIERS is rejected at login regardless of auth mode.
c.Authenticator.allowed_users = set(USER_TIERS.keys())

# Admins (can manage users from /hub/admin without editing this file):
# c.Authenticator.admin_users = {"jane"}

# ─────────────────────────────────────────────────────────────
# Spawner: one container per user, running JupyterLab + PySpark.
# Resource limits are set per-user based on their tier above.
# ─────────────────────────────────────────────────────────────
c.JupyterHub.spawner_class = "docker"
c.DockerSpawner.image = "jupyter/pyspark-notebook:latest"
c.DockerSpawner.network_name = "local_jupyterhub_net"
c.DockerSpawner.remove = True

# Persistent per-user storage, so notebooks/.py files survive restarts
c.DockerSpawner.volumes = {"jupyterhub-user-{username}": "/home/jovyan/work"}

# Launch straight into JupyterLab
c.Spawner.default_url = "/lab"

c.JupyterHub.hub_ip = "0.0.0.0"
c.JupyterHub.hub_connect_ip = "hub"

# Default resource limits (used as a fallback if a user has no tier set)
c.DockerSpawner.mem_limit = "1G"
c.DockerSpawner.cpu_limit = 0.5


async def apply_tier_resources(spawner):
    """Set container resource limits based on the logging-in user's tier."""
    tier = USER_TIERS.get(spawner.user.name, "free")
    limits = TIER_RESOURCES.get(tier, TIER_RESOURCES["free"])
    spawner.mem_limit = limits["mem_limit"]
    spawner.cpu_limit = limits["cpu_limit"]
    spawner.log.info(f"Spawning {spawner.user.name} as tier={tier} "
                      f"mem={limits['mem_limit']} cpu={limits['cpu_limit']}")

c.Spawner.pre_spawn_hook = apply_tier_resources
