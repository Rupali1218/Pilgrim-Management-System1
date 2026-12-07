from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from . import models

admin.site.register(models.User, UserAdmin)
for m in (models.Pilgrim, models.Package, models.Batch, models.Booking, models.Payment,
          models.Document, models.Transport, models.Accommodation, models.BatchAccommodation):
    admin.site.register(m)
