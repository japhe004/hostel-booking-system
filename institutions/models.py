from django.db import models


class University(models.Model):
    class InstitutionType(models.TextChoices):
        UNIVERSITY = "university", "University"
        COLLEGE = "college", "College"
        TECHNICAL = "technical", "Technical Institute"

    name = models.CharField(max_length=200)
    institution_type = models.CharField(max_length=20, choices=InstitutionType.choices)
    county = models.CharField(max_length=100)
    town = models.CharField(max_length=100)
    physical_address = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    website = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

# Create your models here.
