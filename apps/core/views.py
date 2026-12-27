from decimal import Decimal, InvalidOperation
import secrets
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from .forms import PreferenceForm, PriceAlertForm, RegistrationForm, ReportForm, ReviewForm, SellerApplicationForm, SellerListingForm
from .models import Brand, Category, Comparison, ComparisonItem, Country, Currency, Device, Favourite, Guide, Notification, PriceAlert, Report, Review, Seller, SellerApplication, SellerAuditEvent, SellerListing, UserPreference
from .services import format_money, money_for, price_origin, price_summary, recommend_devices

def safe_back(request, fallback='home'):
    candidate = request.META.get('HTTP_REFERER', '')
    return redirect(candidate if url_has_allowed_host_and_scheme(candidate, {request.get_host()}, require_https=request.is_secure()) else fallback)

def home(request):
    featured = Device.objects.select_related('brand', 'category').filter(is_featured=True)[:6]
    if not featured.exists(): featured = Device.objects.select_related('brand', 'category').order_by('-popularity')[:6]
    return render(request, 'home.html', {'featured': featured, 'categories': Category.objects.all()[:8], 'brands': Brand.objects.all()[:10]})

def catalogue(request):
    devices = Device.objects.select_related('brand', 'category').all()
    query = request.GET.get('q', '').strip(); category = request.GET.get('category', ''); brand = request.GET.get('brand', ''); sort = request.GET.get('sort', '-popularity')
    if query: devices = devices.filter(Q(name__icontains=query) | Q(model_number__icontains=query) | Q(brand__name__icontains=query) | Q(specifications__value__icontains=query)).distinct()
    if category: devices = devices.filter(category__slug=category)
    if brand: devices = devices.filter(brand__slug=brand)
    allowed = {'newest': '-created_at', 'oldest': 'created_at', 'rating': '-reviews__rating', 'popular': '-popularity', 'name': 'name'}
    devices = devices.order_by(allowed.get(sort, '-popularity'))
    from django.core.paginator import Paginator
    page = Paginator(devices, 12).get_page(request.GET.get('page'))
    fallback_devices = []
    if not page.object_list.exists() and (query or category or brand):
        fallback_devices = list(Device.objects.select_related('brand', 'category').order_by('-popularity')[:6])
    return render(request, 'devices/catalogue.html', {'page': page, 'fallback_devices': fallback_devices, 'query': query, 'categories': Category.objects.all(), 'brands': Brand.objects.all(), 'active_category': category, 'active_brand': brand, 'sort': sort})

def device_detail(request, slug):
    device = get_object_or_404(Device.objects.select_related('brand', 'category').prefetch_related('specifications__specification_type__group', 'reviews__user', 'prices__currency'), slug=slug)
    if request.session.session_key is None: request.session.create()
    recent = request.session.get('recent_devices', []); request.session['recent_devices'] = [device.id] + [x for x in recent if x != device.id][:7]
    verified_listings = SellerListing.objects.filter(device=device, seller__status='approved', seller__is_verified=True, moderation_status='approved', is_verified=True).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).select_related('seller', 'currency', 'country').order_by('price')
    target_currency = request.session.get('currency', 'USD'); target_country = request.session.get('country'); money = money_for(device, target_currency, target_country)
    return render(request, 'devices/detail.html', {'device': device, 'reviews': device.reviews.filter(is_approved=True), 'price_history': device.prices.select_related('currency', 'country')[:12], 'price_summary': price_summary(device, target_currency, target_country), 'verified_listings': verified_listings, 'money': money, 'money_display': format_money(money[0], target_currency) if money[0] is not None else None, 'price_origin': price_origin(device, target_currency, target_country), 'is_favourite': request.user.is_authenticated and Favourite.objects.filter(user=request.user, device=device).exists()})

def _comparison(request):
    if request.session.session_key is None: request.session.create()
    comparison, _ = Comparison.objects.get_or_create(user=request.user if request.user.is_authenticated else None, session_key='' if request.user.is_authenticated else request.session.session_key)
    return comparison

def compare(request):
    comparison = _comparison(request)
    return _render_comparison(request, comparison)

def _render_comparison(request, comparison):
    devices = list(comparison.devices.select_related('brand', 'category').prefetch_related('specifications__specification_type__group'))
    spec_map = {}
    for device in devices:
        for spec in device.specifications.all():
            spec_map[spec.specification_type_id] = spec.specification_type
    spec_rows = []
    for spec_type in sorted(spec_map.values(), key=lambda item: (item.group.order, item.order, item.name)):
        spec_rows.append({'group': spec_type.group.name, 'label': spec_type.name, 'values': [next((s.value for s in d.specifications.all() if s.specification_type_id == spec_type.id), 'Not available') for d in devices]})
    costs = [{'device': d, 'amount': money_for(d, request.session.get('currency', 'USD'))[0], 'source_currency': money_for(d, request.session.get('currency', 'USD'))[1], 'verified': money_for(d, request.session.get('currency', 'USD'))[2]} for d in devices]
    priced = [item for item in costs if item['amount'] is not None]
    best_value = min(priced, key=lambda item: item['amount']) if priced else None
    if not comparison.share_token:
        comparison.share_token = secrets.token_urlsafe(9).replace('_', '-').replace('~', '-')
        comparison.save(update_fields=['share_token', 'updated_at'])
    return render(request, 'comparisons/compare.html', {'comparison': comparison, 'devices': devices, 'spec_rows': spec_rows, 'costs': costs, 'best_value': best_value, 'all_devices': Device.objects.select_related('brand').order_by('brand__name', 'name')})

def compare_shared(request, token):
    return _render_comparison(request, get_object_or_404(Comparison, share_token=token))

def compare_add(request, device_id):
    if request.method != 'POST':
        messages.info(request, 'Use the selection form to add devices to a comparison.')
        return redirect('compare')
    comparison = _comparison(request)
    if comparison.devices.count() >= 4 and not comparison.devices.filter(id=device_id).exists(): messages.error(request, 'A comparison can contain up to four devices.')
    else: ComparisonItem.objects.get_or_create(comparison=comparison, device_id=device_id); messages.success(request, 'Device added to comparison.')
    return redirect('compare')

def compare_add_selected(request):
    comparison = _comparison(request)
    if request.method == 'POST':
        selected = []
        for value in request.POST.getlist('device_ids'):
            try: selected.append(int(value))
            except ValueError: continue
        selected = list(dict.fromkeys(selected))
        existing = set(comparison.devices.values_list('id', flat=True))
        room = 4 - len(existing)
        additions = [device_id for device_id in selected if device_id not in existing][:max(room, 0)]
        for device_id in additions: ComparisonItem.objects.get_or_create(comparison=comparison, device_id=device_id)
        if len(additions) < len([x for x in selected if x not in existing]): messages.warning(request, 'Only four devices can be compared at once.')
        elif additions: messages.success(request, f'{len(additions)} device(s) added to comparison.')
    return redirect('compare')

def compare_remove(request, device_id):
    if request.method == 'POST': _comparison(request).devices.remove(device_id)
    else: messages.info(request, 'Use the Remove button to change a comparison.')
    return redirect('compare')

def budget_finder(request):
    devices = Device.objects.select_related('brand', 'category').prefetch_related('prices__currency')
    minimum = request.GET.get('min', '').strip(); maximum = request.GET.get('max', '').strip(); category = request.GET.get('category', ''); country = request.GET.get('country', ''); condition = request.GET.get('condition', '')
    if category: devices = devices.filter(category__slug=category)
    if minimum or maximum:
        try:
            min_value = Decimal(minimum or '0'); max_value = Decimal(maximum) if maximum else None
            devices = [d for d in devices if money_for(d, request.session.get('currency', 'USD'), country, condition)[0] is not None and money_for(d, request.session.get('currency', 'USD'), country, condition)[0] >= min_value and (max_value is None or money_for(d, request.session.get('currency', 'USD'), country, condition)[0] <= max_value)]
        except (ValueError, InvalidOperation): messages.error(request, 'Enter a valid budget range.')
    else: devices = list(devices)
    return render(request, 'budget.html', {'devices': devices, 'categories': Category.objects.all(), 'countries': Country.objects.all(), 'conditions': Device.CONDITION_CHOICES, 'minimum': minimum, 'maximum': maximum, 'active_category': category, 'active_country': country, 'active_condition': condition})

def set_currency(request):
    if request.method == 'POST':
        code = request.POST.get('currency', '').upper()
        if Currency.objects.filter(code=code, is_selectable=True).exists():
            request.session['currency'] = code
            if request.user.is_authenticated:
                preference, _ = UserPreference.objects.get_or_create(user=request.user)
                preference.currency_id = Currency.objects.get(code=code).id; preference.save(update_fields=['currency', 'updated_at'])
        else: messages.error(request, 'That currency is not supported.')
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or ''
    if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, require_https=request.is_secure()): next_url = 'home'
    return redirect(next_url)

def register(request):
    form = RegistrationForm(request.POST or None)
    if form.is_valid(): login(request, form.save()); return redirect('dashboard')
    return render(request, 'accounts/register.html', {'form': form})

def logout_view(request):
    if request.method == 'POST': logout(request)
    return redirect('home')

@login_required
def dashboard(request):
    preference, _ = UserPreference.objects.get_or_create(user=request.user)
    form = PreferenceForm(request.POST or None, instance=preference)
    if request.method == 'POST' and form.is_valid():
        form.save();
        if preference.currency: request.session['currency'] = preference.currency.code
        if preference.country: request.session['country'] = preference.country.code
        messages.success(request, 'Your preferences were saved.')
        return redirect('dashboard')
    return render(request, 'dashboard.html', {'favourites': Favourite.objects.filter(user=request.user).select_related('device__brand'), 'reviews': Review.objects.filter(user=request.user).select_related('device'), 'saved_comparisons': Comparison.objects.filter(user=request.user).prefetch_related('devices'), 'notifications': Notification.objects.filter(user=request.user).order_by('-created_at')[:10], 'seller_applications': SellerApplication.objects.filter(applicant=request.user), 'seller_listings': SellerListing.objects.filter(seller__owner=request.user).select_related('device', 'seller'), 'preference_form': form})

@login_required
def mark_notification_read(request, notification_id):
    if request.method == 'POST': Notification.objects.filter(id=notification_id, user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return safe_back(request, 'dashboard')

@login_required
def seller_apply(request):
    form = SellerApplicationForm(request.POST or None)
    if form.is_valid():
        application = form.save(commit=False); application.applicant = request.user; application.save()
        seller, _ = Seller.objects.get_or_create(owner=request.user, name=application.business_name, defaults={'country': application.country, 'website': application.website, 'description': application.description, 'status': 'pending'})
        SellerAuditEvent.objects.create(seller=seller, actor=request.user, action='application_submitted', reason='Seller application submitted by applicant.')
        messages.success(request, 'Seller application submitted for staff review.')
        return redirect('dashboard')
    return render(request, 'seller_application_form.html', {'form': form})

@login_required
def seller_listing_edit(request, listing_id=None):
    seller = Seller.objects.filter(owner=request.user, status='approved').first()
    if not seller:
        messages.error(request, 'Your seller profile must be approved before submitting listings.')
        return redirect('dashboard')
    listing = get_object_or_404(SellerListing, id=listing_id, seller=seller) if listing_id else None
    form = SellerListingForm(request.POST or None, instance=listing)
    if form.is_valid():
        saved = form.save(commit=False); saved.seller = seller; saved.is_verified = False; saved.verified_at = None; saved.moderation_status = 'pending'; saved.rejection_reason = ''; saved.reviewed_at = None; saved.reviewed_by = None; saved.save()
        SellerAuditEvent.objects.create(seller=seller, actor=request.user, listing=saved, action='listing_submitted', reason='Listing submitted or updated by seller; moderation reset.')
        messages.success(request, 'Listing submitted for moderation. It is not marked verified until staff approve it.')
        return redirect('dashboard')
    return render(request, 'seller_listing_form.html', {'form': form, 'listing': listing})

@login_required
def report_listing(request, listing_id):
    listing = get_object_or_404(SellerListing, id=listing_id)
    form = ReportForm(request.POST or None)
    if form.is_valid():
        report = form.save(commit=False); report.seller_listing = listing; report.reporter = request.user; report.save()
        messages.success(request, 'Listing report submitted for moderation.')
        return redirect('dashboard')
    return render(request, 'report_form.html', {'form': form, 'device': listing.device, 'listing': listing})

@login_required
def toggle_favourite(request, device_id):
    if request.method != 'POST':
        messages.info(request, 'Use the Save button to manage favourites.')
        return redirect(request.META.get('HTTP_REFERER') or 'catalogue')
    favourite, created = Favourite.objects.get_or_create(user=request.user, device_id=device_id)
    if not created: favourite.delete(); messages.info(request, 'Removed from favourites.')
    else: messages.success(request, 'Saved to favourites.')
    return safe_back(request, 'catalogue')

@login_required
def add_review(request, slug):
    device = get_object_or_404(Device, slug=slug); form = ReviewForm(request.POST or None, instance=Review.objects.filter(user=request.user, device=device).first())
    if form.is_valid(): review = form.save(commit=False); review.user = request.user; review.device = device; review.save(); messages.success(request, 'Your review was saved.'); return redirect(device.get_absolute_url())
    return render(request, 'reviews/form.html', {'form': form, 'device': device})

@login_required
def create_price_alert(request, slug):
    device = get_object_or_404(Device, slug=slug)
    form = PriceAlertForm(request.POST or None, initial={'currency': request.session.get('currency', 'USD')})
    if form.is_valid():
        PriceAlert.objects.update_or_create(user=request.user, device=device, currency=form.cleaned_data['currency'], country=form.cleaned_data['country'], condition=form.cleaned_data['condition'], defaults={'target_price': form.cleaned_data['target_price'], 'is_active': True})
        messages.success(request, 'Price alert saved. It will notify you when a qualifying price is recorded.')
        return redirect(device.get_absolute_url())
    return render(request, 'price_alert_form.html', {'form': form, 'device': device})

def report_device(request, slug):
    device = get_object_or_404(Device, slug=slug)
    form = ReportForm(request.POST or None)
    if form.is_valid():
        report = form.save(commit=False); report.device = device; report.reporter = request.user if request.user.is_authenticated else None; report.save()
        messages.success(request, 'Thanks. Your report has been submitted for review.')
        return redirect(device.get_absolute_url())
    return render(request, 'report_form.html', {'form': form, 'device': device})

def guides(request): return render(request, 'guides/list.html', {'guides': Guide.objects.filter(is_published=True).order_by('-published_at')})
def guide_detail(request, slug): return render(request, 'guides/detail.html', {'guide': get_object_or_404(Guide, slug=slug, is_published=True)})

def device_api(request):
    data = [{'id': d.id, 'name': d.display_name, 'slug': d.slug, 'brand': d.brand.name, 'category': d.category.name, 'url': request.build_absolute_uri(d.get_absolute_url())} for d in Device.objects.select_related('brand', 'category').all()]
    return JsonResponse({'count': len(data), 'results': data})

def recommendations(request):
    categories = Category.objects.all()
    results = []
    if request.GET:
        try:
            minimum = Decimal(request.GET.get('min') or '0'); maximum = Decimal(request.GET.get('max')) if request.GET.get('max') else None
        except (ValueError, InvalidOperation):
            minimum, maximum = Decimal('0'), None; messages.error(request, 'Enter a valid budget range.')
        results = recommend_devices(category_slug=request.GET.get('category', ''), use_case=request.GET.get('use_case', ''), target_currency=request.session.get('currency', 'USD'), country_code=request.GET.get('country', ''), minimum=minimum, maximum=maximum, priorities={'battery': 8, 'camera': 8} if request.GET.get('priority') else {})[:12]
    return render(request, 'recommendations.html', {'categories': categories, 'countries': Country.objects.all(), 'results': results, 'use_case': request.GET.get('use_case', ''), 'active_category': request.GET.get('category', ''), 'active_country': request.GET.get('country', ''), 'minimum': request.GET.get('min', ''), 'maximum': request.GET.get('max', '')})

