from django.db import models
from django.utils.translation import gettext_lazy as _

# Create your models here.

from django.db import models
from django.core.exceptions import ValidationError

from profiles.models import Profile


class CoinWallet(models.Model):
    profile = models.OneToOneField(
        Profile,
        on_delete=models.CASCADE,
        related_name="coin_wallet",
    )

    balance = models.PositiveIntegerField(default=0)
    total_earned = models.PositiveIntegerField(default=0)
    total_spent = models.PositiveIntegerField(default=0)

    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Coin Wallet"
        verbose_name_plural = "Coin Wallets"

    def __str__(self):
        return f"{self.profile.full_name} — {self.balance} coins"

    def add_coins(self, amount):
        if amount <= 0:
            raise ValidationError("Coin amount must be greater than zero.")

        self.balance += amount
        self.total_earned += amount
        self.save(update_fields=["balance", "total_earned", "updated"])

    def spend_coins(self, amount):
        if amount <= 0:
            raise ValidationError("Coin amount must be greater than zero.")

        if self.balance < amount:
            raise ValidationError("Not enough coins.")

        self.balance -= amount
        self.total_spent += amount
        self.save(update_fields=["balance", "total_spent", "updated"])


class CoinTransaction(models.Model):
    TRANSACTION_TYPES = (
        ("earn", _("Earn")),
        ("spend", _("Spend")),
        ("adjust", _("Adjust")),
        ("refund", _("Refund")),
    )

    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="coin_transactions",
    )

    amount = models.IntegerField()
    transaction_type = models.CharField(
        max_length=20,
        choices=TRANSACTION_TYPES,
    )

    reason = models.CharField(max_length=255)
    task_id = models.PositiveIntegerField(null=True, blank=True)

    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]
        verbose_name = "Coin Transaction"
        verbose_name_plural = "Coin Transactions"

    def __str__(self):
        return f"{self.profile.full_name} {self.amount} coins — {self.reason}"


from profiles.models import Profile
from organizations.models import Organization, Branch


class Prize(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="prizes",
        null=True,
        blank=True,
    )

    branch = models.ForeignKey(
        Branch,
        on_delete=models.CASCADE,
        related_name="prizes",
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_prizes",
    )

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    cost = models.PositiveIntegerField()

    stock = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    image = models.ImageField(upload_to="prizes/", blank=True, null=True)

    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["organization__name", "branch__name", "cost", "name"]

    def __str__(self):
        return f"{self.name} — {self.cost} coins"

    @property
    def is_available(self):
        return self.is_active and self.stock > 0

    def clean(self):
        if self.branch and self.organization:
            if self.branch.organization_id != self.organization_id:
                raise ValidationError("Branch does not belong to selected organization.")
            



class PrizeRedemption(models.Model):
    STATUS_CHOICES = (
        ("pending", _("Pending")),
        ("approved", _("Approved")),
        ("rejected", _("Rejected")),
    )

    profile = models.ForeignKey(
        Profile,
        on_delete=models.CASCADE,
        related_name="prize_redemptions",
    )

    prize = models.ForeignKey(
        Prize,
        on_delete=models.CASCADE,
        related_name="redemptions",
    )

    cost = models.PositiveIntegerField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )

    note = models.TextField(blank=True)

    reviewed_by = models.ForeignKey(
        Profile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_prize_redemptions",
    )

    created = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"{self.profile.full_name} requested {self.prize.name}"