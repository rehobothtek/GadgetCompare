from django.contrib import admin
from .models import *
for model in [Currency, Country, Brand, Category, Device, SpecificationGroup, SpecificationType, DeviceSpecification, PriceRecord, Favourite, Review, Comparison, ComparisonItem, UserPreference, Guide, ExchangeRate, Seller, SellerApplication, SellerAuditEvent, SellerListing, DeviceAvailability, PriceAlert, Notification, Report]:
    admin.site.register(model)

