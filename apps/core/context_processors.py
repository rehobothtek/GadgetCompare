from .models import Country, Currency
def site_context(request):
    selected = request.session.get('currency')
    if request.user.is_authenticated:
        preference = getattr(request.user, 'preference', None)
        if preference and preference.currency: selected = preference.currency.code
    country = request.session.get('country')
    if request.user.is_authenticated:
        preference = getattr(request.user, 'preference', None)
        if preference and preference.country: country = preference.country.code
    return {'currencies': Currency.objects.filter(is_selectable=True), 'countries': Country.objects.all(), 'selected_currency': selected or 'USD', 'selected_country': country or ''}

