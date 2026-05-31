from django.contrib import admin

from .models import CoinWallet, CoinTransaction, Prize, PrizeRedemption


@admin.register(CoinWallet)
class CoinWalletAdmin(admin.ModelAdmin):
    list_display = ("profile", "balance", "total_earned", "total_spent", "updated")
    search_fields = ("profile__name", "profile__surname", "profile__user__username")


@admin.register(CoinTransaction)
class CoinTransactionAdmin(admin.ModelAdmin):
    list_display = ("profile", "amount", "transaction_type", "reason", "task_id", "created")
    list_filter = ("transaction_type", "created")
    search_fields = ("profile__name", "profile__surname", "reason")


@admin.register(Prize)
class PrizeAdmin(admin.ModelAdmin):
    list_display = ("name", "cost", "stock", "is_active", "created")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(PrizeRedemption)
class PrizeRedemptionAdmin(admin.ModelAdmin):
    list_display = ("profile", "prize", "cost", "status", "created", "reviewed_by")
    list_filter = ("status", "created")
    search_fields = ("profile__name", "profile__surname", "prize__name")