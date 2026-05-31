from home.models import CoinWallet


def coin_balance(request):
    balance = 0

    if request.user.is_authenticated and not request.user.is_superuser:
        profile = getattr(request.user, "profile", None)

        if profile:
            wallet, created = CoinWallet.objects.get_or_create(profile=profile)
            balance = wallet.balance

    return {
        "coin_balance": balance,
    }