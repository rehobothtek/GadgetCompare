from decimal import Decimal, ROUND_HALF_UP
from datetime import timedelta
import json
import re
import urllib.parse
import urllib.request
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db.models import Q
from django.utils import timezone
from .models import Currency, Device, ExchangeRate, Notification, PriceAlert, PriceRecord, SellerListing

RATE_CACHE_SECONDS = 60 * 60
RATE_MAX_AGE = timedelta(hours=48)

USE_CASE_WEIGHTS = {
    'gaming': {'processor': 18, 'refresh': 12, 'battery': 10, 'ram': 8, 'graphics': 12},
    'photography': {'camera': 22, 'display': 8, 'storage': 8, 'processor': 8},
    'programming': {'processor': 16, 'ram': 16, 'storage': 10, 'display': 6, 'battery': 5},
    'business': {'battery': 12, 'processor': 10, 'storage': 8, 'display': 6, 'weight': 8},
    'education': {'battery': 12, 'storage': 8, 'display': 8, 'price': 10},
    'content creation': {'processor': 16, 'ram': 14, 'display': 12, 'camera': 10, 'storage': 10},
    'everyday use': {'battery': 12, 'display': 8, 'storage': 8, 'price': 10},
    'travel': {'battery': 14, 'weight': 14, 'storage': 6, 'display': 5},
}
CATEGORY_BONUS = {
    'gaming': {'laptops': 10, 'smartphones': 8, 'gaming-consoles': 12},
    'programming': {'laptops': 12, 'tablets': 2},
    'content creation': {'laptops': 10, 'cameras': 12, 'smartphones': 6},
    'photography': {'cameras': 14, 'smartphones': 10},
    'business': {'laptops': 10, 'smartphones': 5},
    'education': {'laptops': 8, 'tablets': 10},
    'travel': {'smartphones': 8, 'tablets': 5},
}

def _latest_rate(source_code, target_code):
    cache_key = f'gc-rate:{source_code}:{target_code}'
    cached = cache.get(cache_key)
    if cached is not None: return Decimal(str(cached))
    try:
        cutoff = timezone.now() - RATE_MAX_AGE
        rate = ExchangeRate.objects.filter(base_currency__code=source_code, quote_currency__code=target_code, observed_at__gte=cutoff).order_by('-observed_at').values_list('rate', flat=True).first()
    except Exception:
        rate = None
    if rate is not None: cache.set(cache_key, str(rate), RATE_CACHE_SECONDS)
    return rate

def convert(amount, source_code, target_code):
    amount = Decimal(str(amount))
    places = Currency.objects.filter(code=target_code).values_list('minor_unit', flat=True).first() or 2
    quantizer = Decimal('1').scaleb(-places)
    if source_code == target_code: return amount.quantize(quantizer, rounding=ROUND_HALF_UP)
    rate = _latest_rate(source_code, target_code)
    if rate is None: return None
    return (amount * Decimal(str(rate))).quantize(quantizer, rounding=ROUND_HALF_UP)

def format_money(amount, currency_code):
    currency = Currency.objects.filter(code=currency_code).first()
    if amount is None: return 'Unavailable'
    places = currency.minor_unit if currency else 2
    symbol = currency.symbol if currency and currency.symbol else currency_code
    prefix = symbol if symbol not in {'CHF', 'kr', 'CFA', 'FCFA'} else f'{symbol} '
    return f'{prefix}{Decimal(str(amount)):,.{places}f}'

def price_summary(device, target_code, country_code=None, condition=None):
    records = device.prices.filter(is_verified=True).select_related('currency', 'country').order_by('created_at')
    if country_code: records = records.filter(country__code=country_code)
    if condition: records = records.filter(condition=condition)
    values = [convert(item.price, item.currency.code, target_code) for item in records]
    values = [value for value in values if value is not None]
    latest = records.last()
    if not values or latest is None: return {'latest': None, 'lowest': None, 'highest': None, 'trend_percent': None, 'fresh': False, 'record_count': 0}
    trend = None
    if len(values) > 1 and values[0]: trend = ((values[-1] - values[0]) / values[0] * Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return {'latest': values[-1], 'lowest': min(values), 'highest': max(values), 'trend_percent': trend, 'fresh': latest.created_at >= timezone.now() - timedelta(days=7), 'record_count': len(values)}

def refresh_rates(base_code='USD'):
    """Fetch and persist rates only when an authorised provider is configured."""
    providers = [url for url in [getattr(settings, 'EXCHANGE_RATE_API_URL', ''), getattr(settings, 'EXCHANGE_RATE_FALLBACK_URL', '')] if url]
    if not providers: return 0
    payload = None
    for provider_url in providers:
        try:
            query = urllib.parse.urlencode({'base': base_code, 'apikey': getattr(settings, 'EXCHANGE_RATE_API_KEY', '')})
            request_url = f'{provider_url}?{query}'
            with urllib.request.urlopen(request_url, timeout=10) as response:
                payload = json.loads(response.read().decode('utf-8'))
            if payload.get('rates'): break
        except (OSError, ValueError, TypeError):
            payload = None
    if not payload or not payload.get('rates'): return 0
    rates = payload.get('rates', {})
    base = Currency.objects.get(code=base_code)
    now = timezone.now()
    saved = 0
    for code, value in rates.items():
        try:
            quote = Currency.objects.get(code=code); rate = Decimal(str(value))
            if not rate.is_finite() or rate <= 0: continue
        except (Currency.DoesNotExist, ValueError, TypeError, ArithmeticError): continue
        ExchangeRate.objects.update_or_create(base_currency=base, quote_currency=quote, observed_at=now, defaults={'rate': rate, 'source': provider_url})
        cache.set(f'gc-rate:{base_code}:{code}', str(rate), RATE_CACHE_SECONDS); saved += 1
    return saved

def money_for(device, target_code, country_code=None, condition=None):
    if country_code:
        listing_query = SellerListing.objects.filter(device=device, country__code=country_code, seller__status='approved', seller__is_verified=True, moderation_status='approved', is_verified=True).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).select_related('currency').order_by('price')
        if condition: listing_query = listing_query.filter(condition=condition)
        listing = listing_query.first()
        if listing:
            return convert(listing.price, listing.currency.code, target_code), listing.currency.code, True
    records = device.prices.select_related('currency', 'country')
    if condition: records = records.filter(condition=condition)
    if country_code:
        local = records.filter(country__code=country_code).order_by('-is_verified', '-created_at').first()
        record = local or records.filter(country__isnull=True).order_by('-is_verified', '-created_at').first()
    else:
        record = records.order_by('-is_verified', '-created_at').first()
    if record:
        converted = convert(record.price, record.currency.code, target_code)
        return converted, record.currency.code, record.is_verified
    if device.launch_price and device.launch_currency:
        converted = convert(device.launch_price, device.launch_currency.code, target_code)
        return converted, device.launch_currency.code, False
    return None, None, False

def price_origin(device, target_code, country_code=None, condition=None):
    if country_code:
        listing_query = SellerListing.objects.filter(device=device, country__code=country_code, seller__status='approved', seller__is_verified=True, moderation_status='approved', is_verified=True).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
        if condition: listing_query = listing_query.filter(condition=condition)
        if listing_query.exists(): return 'verified_local'
    records = device.prices.filter(is_verified=True)
    if country_code: records = records.filter(country__code=country_code)
    if condition: records = records.filter(condition=condition)
    if records.exists(): return 'verified_price_record'
    if device.launch_price and device.launch_currency and convert(device.launch_price, device.launch_currency.code, target_code) is not None: return 'launch_price'
    return 'unavailable'

def evaluate_price_alerts(price_record):
    """Create in-app notifications for matching, reliable price records."""
    if not price_record.is_verified: return 0
    sent = 0
    alerts = PriceAlert.objects.filter(device=price_record.device, is_active=True).select_related('currency', 'country', 'user')
    for alert in alerts:
        if alert.country_id and alert.country_id != price_record.country_id: continue
        if alert.condition and alert.condition != price_record.condition: continue
        converted = convert(price_record.price, price_record.currency.code, alert.currency.code)
        if converted is None or converted > alert.target_price: continue
        dedupe_key = f'price-alert:{alert.id}:{price_record.id}'
        notification, created = Notification.objects.get_or_create(dedupe_key=dedupe_key, defaults={'user': alert.user, 'kind': 'price_alert', 'title': f'Price alert: {price_record.device.display_name}', 'body': f'A verified price of {converted} {alert.currency.code} meets your target.'})
        if created and getattr(settings, 'EMAIL_HOST_USER', '') and alert.user.email:
            send_mail(f'GadgetCompare price alert: {price_record.device.display_name}', f'A verified price of {converted} {alert.currency.code} meets your target.', settings.DEFAULT_FROM_EMAIL, [alert.user.email], fail_silently=True)
        alert.is_active = False; alert.last_triggered_at = timezone.now(); alert.save(update_fields=['is_active', 'last_triggered_at', 'updated_at']); sent += 1
    return sent

def _spec_text(device):
    return ' '.join(f'{s.specification_type.name} {s.value}'.lower() for s in device.specifications.select_related('specification_type').all())

def _feature_match(feature, text):
    numbers = [Decimal(value) for value in re.findall(r'\d+(?:\.\d+)?', text)]
    if feature == 'ram': return any(value >= 8 for value in numbers) and 'ram' in text
    if feature == 'storage': return any(value >= 128 for value in numbers) and 'storage' in text
    if feature == 'refresh': return any(value >= 90 for value in numbers) and ('refresh' in text or 'hz' in text)
    if feature == 'battery': return 'battery' in text and any(value >= 3000 for value in numbers)
    if feature == 'weight': return 'weight' in text and any(value <= 2 for value in numbers)
    if feature == 'price': return True
    return feature in text

def recommend_devices(*, category_slug='', brand_slugs=None, use_case='', target_currency='USD', country_code=None, condition=None, minimum=None, maximum=None, priorities=None):
    priorities = priorities or {}
    devices = Device.objects.select_related('brand', 'category').prefetch_related('specifications__specification_type', 'prices__currency')
    if category_slug: devices = devices.filter(category__slug=category_slug)
    if brand_slugs: devices = devices.filter(brand__slug__in=brand_slugs)
    results = []
    for device in devices:
        amount, _, _ = money_for(device, target_currency, country_code, condition)
        if amount is None: continue
        if minimum is not None and amount < Decimal(str(minimum)): continue
        if maximum is not None and amount > Decimal(str(maximum)): continue
        text = _spec_text(device)
        score = Decimal('40'); reasons = []; strengths = []; weaknesses = []
        weights = USE_CASE_WEIGHTS.get(use_case.lower(), {})
        category_bonus = CATEGORY_BONUS.get(use_case.lower(), {}).get(device.category.slug, 0)
        if category_bonus: score += Decimal(str(category_bonus)); reasons.append(f'{device.category.name} is a strong category fit for {use_case}.')
        matched = 0
        for feature, weight in weights.items():
            if _feature_match(feature, text) and (feature != 'price' or amount is not None):
                score += Decimal(str(weight)); matched += 1; strengths.append(f'{feature.title()} information supports {use_case}.')
            else:
                weaknesses.append(f'No reliable {feature} information is available.')
        if matched: reasons.append(f'Matched {matched} weighted {use_case} priorities using available catalogue data.')
        for key, weight in priorities.items():
            if key.lower() in text: score += Decimal(str(weight)); strengths.append(f'Has information relevant to {key}.')
        if amount and maximum and amount <= Decimal(str(maximum)): reasons.append('Fits within the selected budget using an available price or conversion.')
        if not device.specifications.exists(): weaknesses.append('Limited specifications are available.')
        if not strengths: strengths.append('Price and core catalogue information are available.')
        score = min(score, Decimal('99'))
        results.append({'device': device, 'score': score, 'price': amount, 'reasons': reasons, 'strengths': strengths, 'weaknesses': weaknesses})
    return sorted(results, key=lambda item: (-item['score'], item['price']))
