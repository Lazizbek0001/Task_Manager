# profiles/models.py
from django.db import models
from django.contrib.auth.models import User

from organizations.models import Branch, Organization

ROLE_CHOICES = (
    ("organization_admin", "Organization Admin"),
    ("branch_admin", "Branch Admin"),
    ("manager", "Manager"),
    ("member", "Member"),
)

class Profile(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        related_name='profile',
        limit_choices_to={'is_superuser': False}  # Prevent superuser from having profile
    )
    
    photo = models.ImageField(upload_to='photos/', blank=True, null=True)
    
    name = models.CharField(max_length=100, blank=True)
    surname = models.CharField(max_length=100, blank=True)
    middle_name = models.CharField(max_length=100, blank=True)
    
    phone = models.CharField(max_length=20, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    pin = models.BigIntegerField(blank=True, null=True, unique=True)

    organization = models.ForeignKey(
        Organization,
            on_delete=models.SET_NULL,
            related_name="profiles",
            null=True,
            blank=True,
        )

    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        related_name="profiles",
        null=True,
        blank=True,
    )
    
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='member')
    
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.get_role_display()}"

    @property
    def full_name(self):
        parts = [self.name, self.middle_name, self.surname]
        return " ".join(part for part in parts if part).strip() or self.user.username

    @property
    def is_manager(self):
        return self.role == 'manager'