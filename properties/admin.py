from django.contrib import admin
from .models import Amenity, Hostel, HostelImage, Room

admin.site.register(Amenity)
admin.site.register(Hostel)
admin.site.register(HostelImage)
admin.site.register(Room)

# Register your models here.
