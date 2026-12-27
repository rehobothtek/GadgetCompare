from decimal import Decimal
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator, FileExtensionValidator
from django.db import models
from django.urls import reverse
from PIL import Image, UnidentifiedImageError

class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta: abstract = True

def validate_image_size(image):
    if image.size > 5 * 1024 * 1024: raise ValidationError('Images must be 5 MB or smaller.')

def validate_image_content(image):
    try:
        image.seek(0); checked = Image.open(image); checked.verify(); image.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError('Upload a valid image file.')

class Currency(models.Model):
    code = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=80)
    symbol = models.CharField(max_length=5, default='$')
    minor_unit = models.PositiveSmallIntegerField(default=2)
    is_selectable = models.BooleanField(default=True)
    class Meta: ordering = ['code']
    def __str__(self): return f'{self.code} — {self.name}'

class Country(models.Model):
    code = models.CharField(max_length=2, unique=True)
    name = models.CharField(max_length=80)
    currency = models.ForeignKey(Currency, null=True, blank=True, on_delete=models.SET_NULL)
    currencies = models.ManyToManyField(Currency, blank=True, related_name='countries')
    def __str__(self): return self.name

class Brand(TimeStamped):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    logo = models.ImageField(upload_to='brands/', blank=True, validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp']), validate_image_size, validate_image_content])
    description = models.TextField(blank=True)
    def __str__(self): return self.name

class Category(TimeStamped):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    icon = models.CharField(max_length=40, default='sparkles')
    def __str__(self): return self.name

class Device(TimeStamped):
    CONDITION_CHOICES = [('new', 'New'), ('used', 'Used'), ('refurbished', 'Refurbished')]
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name='devices')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='devices')
    name = models.CharField(max_length=180)
    slug = models.SlugField(unique=True)
    model_number = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    release_date = models.DateField(null=True, blank=True)
    launch_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    launch_currency = models.ForeignKey(Currency, null=True, blank=True, on_delete=models.SET_NULL, related_name='launch_devices')
    condition = models.CharField(max_length=20, choices=CONDITION_CHOICES, default='new')
    image = models.ImageField(upload_to='devices/', blank=True, validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp']), validate_image_size, validate_image_content])
    is_demo = models.BooleanField(default=False)
    is_featured = models.BooleanField(default=False)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    popularity = models.PositiveIntegerField(default=0)
    def __str__(self): return f'{self.brand.name} {self.name}'
    def get_absolute_url(self): return reverse('device_detail', args=[self.slug])
    @property
    def display_name(self): return f'{self.brand.name} {self.name}'

class SpecificationGroup(models.Model):
    name = models.CharField(max_length=100)
    order = models.PositiveIntegerField(default=0)
    class Meta: ordering = ['order', 'name']
    def __str__(self): return self.name

class SpecificationType(models.Model):
    group = models.ForeignKey(SpecificationGroup, on_delete=models.CASCADE, related_name='types')
    name = models.CharField(max_length=100)
    key = models.SlugField()
    order = models.PositiveIntegerField(default=0)
    class Meta: unique_together = [('group', 'key')]; ordering = ['order', 'name']
    def __str__(self): return self.name

class DeviceSpecification(models.Model):
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='specifications')
    specification_type = models.ForeignKey(SpecificationType, on_delete=models.CASCADE, related_name='values')
    value = models.CharField(max_length=500)
    is_verified = models.BooleanField(default=False)
    source = models.CharField(max_length=240, blank=True)
    class Meta: unique_together = [('device', 'specification_type')]

class PriceRecord(TimeStamped):
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='prices')
    price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT)
    country = models.ForeignKey(Country, null=True, blank=True, on_delete=models.SET_NULL)
    seller_name = models.CharField(max_length=160, blank=True)
    listing_url = models.URLField(blank=True)
    condition = models.CharField(max_length=20, choices=Device.CONDITION_CHOICES, default='new')
    availability = models.CharField(max_length=80, blank=True)
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['device', 'country', 'condition', '-created_at']), models.Index(fields=['is_verified', '-created_at'])]

class Favourite(TimeStamped):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favourites')
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='favourited_by')
    class Meta: constraints = [models.UniqueConstraint(fields=['user', 'device'], name='unique_favourite')]

class Review(TimeStamped):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reviews')
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=160)
    body = models.TextField()
    is_approved = models.BooleanField(default=True)
    class Meta: constraints = [models.UniqueConstraint(fields=['user', 'device'], name='unique_review')]; ordering = ['-created_at']

class Comparison(TimeStamped):
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name='comparisons')
    session_key = models.CharField(max_length=40, blank=True)
    title = models.CharField(max_length=160, blank=True)
    share_token = models.SlugField(unique=True, null=True, blank=True)
    devices = models.ManyToManyField(Device, through='ComparisonItem')
    class Meta: ordering = ['-updated_at']

class ComparisonItem(models.Model):
    comparison = models.ForeignKey(Comparison, on_delete=models.CASCADE)
    device = models.ForeignKey(Device, on_delete=models.CASCADE)
    position = models.PositiveSmallIntegerField(default=0)
    class Meta: constraints = [models.UniqueConstraint(fields=['comparison', 'device'], name='unique_comparison_device')]

class UserPreference(TimeStamped):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='preference')
    country = models.ForeignKey(Country, null=True, blank=True, on_delete=models.SET_NULL)
    currency = models.ForeignKey(Currency, null=True, blank=True, on_delete=models.SET_NULL)
    theme = models.CharField(max_length=20, default='dark')

class ExchangeRate(TimeStamped):
    base_currency = models.ForeignKey(Currency, on_delete=models.CASCADE, related_name='base_rates')
    quote_currency = models.ForeignKey(Currency, on_delete=models.CASCADE, related_name='quote_rates')
    rate = models.DecimalField(max_digits=20, decimal_places=10, validators=[MinValueValidator(Decimal('0'))])
    observed_at = models.DateTimeField()
    source = models.CharField(max_length=120)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['base_currency', 'quote_currency', 'observed_at'], name='unique_exchange_observation')]
        ordering = ['-observed_at']

class Seller(TimeStamped):
    STATUS_CHOICES = [('pending', 'Pending review'), ('approved', 'Approved'), ('rejected', 'Rejected')]
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='seller_profiles')
    name = models.CharField(max_length=160, unique=True)
    country = models.ForeignKey(Country, null=True, blank=True, on_delete=models.SET_NULL)
    website = models.URLField(blank=True)
    description = models.TextField(blank=True)
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    verification_notes = models.TextField(blank=True)
    def __str__(self): return self.name

class SellerListing(TimeStamped):
    MODERATION_CHOICES = [('pending', 'Pending moderation'), ('approved', 'Approved'), ('rejected', 'Rejected')]
    seller = models.ForeignKey(Seller, on_delete=models.CASCADE, related_name='listings')
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='seller_listings')
    price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT)
    country = models.ForeignKey(Country, null=True, blank=True, on_delete=models.SET_NULL)
    condition = models.CharField(max_length=20, choices=Device.CONDITION_CHOICES, default='new')
    availability = models.CharField(max_length=80, blank=True)
    listing_url = models.URLField()
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    moderation_status = models.CharField(max_length=20, choices=MODERATION_CHOICES, default='pending')
    rejection_reason = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='reviewed_seller_listings')
    expires_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['seller', 'device', 'listing_url'], name='unique_seller_listing')]

class SellerApplication(TimeStamped):
    STATUS_CHOICES = [('pending', 'Pending review'), ('approved', 'Approved'), ('rejected', 'Rejected')]
    applicant = models.ForeignKey(User, on_delete=models.CASCADE, related_name='seller_applications')
    business_name = models.CharField(max_length=160)
    country = models.ForeignKey(Country, null=True, blank=True, on_delete=models.SET_NULL)
    website = models.URLField(blank=True)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='reviewed_seller_applications')

class SellerAuditEvent(TimeStamped):
    seller = models.ForeignKey(Seller, on_delete=models.CASCADE, related_name='audit_events')
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='seller_audit_events')
    action = models.CharField(max_length=40)
    reason = models.TextField(blank=True)
    listing = models.ForeignKey('SellerListing', null=True, blank=True, on_delete=models.SET_NULL, related_name='audit_events')

class DeviceAvailability(TimeStamped):
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='regional_availability')
    country = models.ForeignKey(Country, on_delete=models.CASCADE)
    status = models.CharField(max_length=30, choices=[('available', 'Available'), ('limited', 'Limited'), ('unknown', 'Unknown'), ('unavailable', 'Unavailable')], default='unknown')
    model_notes = models.CharField(max_length=240, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    class Meta: constraints = [models.UniqueConstraint(fields=['device', 'country'], name='unique_device_country_availability')]

class PriceAlert(TimeStamped):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='price_alerts')
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='price_alerts')
    target_price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    currency = models.ForeignKey(Currency, on_delete=models.PROTECT)
    country = models.ForeignKey(Country, null=True, blank=True, on_delete=models.SET_NULL)
    condition = models.CharField(max_length=20, choices=Device.CONDITION_CHOICES, blank=True)
    is_active = models.BooleanField(default=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    class Meta: constraints = [models.UniqueConstraint(fields=['user', 'device', 'currency', 'country', 'condition'], name='unique_price_alert')]

class Notification(TimeStamped):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=180)
    body = models.TextField()
    kind = models.CharField(max_length=40, default='platform')
    read_at = models.DateTimeField(null=True, blank=True)
    dedupe_key = models.CharField(max_length=240, unique=True, null=True, blank=True)

class Report(TimeStamped):
    REPORT_TYPES = [('price', 'Incorrect price'), ('specification', 'Incorrect specification'), ('listing', 'Suspicious listing'), ('link', 'Broken link'), ('other', 'Other')]
    reporter = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    device = models.ForeignKey(Device, null=True, blank=True, on_delete=models.SET_NULL)
    seller_listing = models.ForeignKey(SellerListing, null=True, blank=True, on_delete=models.SET_NULL)
    report_type = models.CharField(max_length=30, choices=REPORT_TYPES)
    details = models.TextField()
    status = models.CharField(max_length=20, choices=[('open', 'Open'), ('reviewing', 'Reviewing'), ('resolved', 'Resolved'), ('dismissed', 'Dismissed')], default='open')

class Guide(TimeStamped):
    title = models.CharField(max_length=180); slug = models.SlugField(unique=True)
    summary = models.TextField(); content = models.TextField(); author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    is_published = models.BooleanField(default=False); published_at = models.DateTimeField(null=True, blank=True)
    def get_absolute_url(self): return reverse('guide_detail', args=[self.slug])

