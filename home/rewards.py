from django.db import transaction

from home.models import CoinWallet, CoinTransaction


def get_wallet(profile):
    wallet, created = CoinWallet.objects.get_or_create(profile=profile)
    return wallet


@transaction.atomic
def award_coins(profile, amount, reason, task=None):
    if not profile or amount <= 0:
        return None

    task_id = task.id if task else None

    already_exists = CoinTransaction.objects.filter(
        profile=profile,
        transaction_type="earn",
        reason=reason,
        task_id=task_id,
    ).exists()

    if already_exists:
        return None

    wallet = get_wallet(profile)
    wallet.add_coins(amount)

    transaction_obj = CoinTransaction.objects.create(
        profile=profile,
        amount=amount,
        transaction_type="earn",
        reason=reason,
        task_id=task_id,
    )

    return transaction_obj


@transaction.atomic
def spend_coins(profile, amount, reason):
    wallet = get_wallet(profile)
    wallet.spend_coins(amount)

    transaction_obj = CoinTransaction.objects.create(
        profile=profile,
        amount=-amount,
        transaction_type="spend",
        reason=reason,
    )

    return transaction_obj

@transaction.atomic
def refund_coins(profile, amount, reason):
    if not profile or amount <= 0:
        return None

    wallet = get_wallet(profile)

    wallet.balance += amount
    wallet.save(update_fields=["balance", "updated"])

    transaction_obj = CoinTransaction.objects.create(
        profile=profile,
        amount=amount,
        transaction_type="refund",
        reason=reason,
    )

    return transaction_obj