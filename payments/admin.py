from django.contrib import admin
from .models import Payment, PlatformConfig, Withdrawal

admin.site.register(Payment)
admin.site.register(PlatformConfig)
admin.site.register(Withdrawal)

# Register your models here.
