from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """A Gridstock account. `role` decides what the API allows; `is_active=False` means access removed."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        AUDITOR = "auditor", "Auditor"
        TECHNICIAN = "technician", "Technician"

    role = models.CharField(max_length=16, choices=Role.choices, default=Role.TECHNICIAN)

    class Meta:
        ordering = ["username"]

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN
