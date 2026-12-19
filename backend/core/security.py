from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken


def revoke_all_tokens(user):
    """Blacklist every refresh token the user has, signing them out everywhere (used after a
    password change or reset). Access tokens already issued still work until they expire (30 min)."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)