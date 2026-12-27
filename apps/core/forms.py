from django import forms
from django.contrib.auth.models import User
from .models import Country, Review, Currency, UserPreference, PriceAlert, Report, Seller, SellerApplication, SellerListing, Device

class RegistrationForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, min_length=8)
    password_confirm = forms.CharField(widget=forms.PasswordInput)
    class Meta: model = User; fields = ['username', 'email']
    def clean(self):
        data = super().clean()
        if data.get('password') != data.get('password_confirm'): raise forms.ValidationError('Passwords do not match.')
        return data
    def save(self, commit=True):
        user = super().save(commit=False); user.set_password(self.cleaned_data['password'])
        if commit: user.save(); UserPreference.objects.create(user=user)
        return user

class ReviewForm(forms.ModelForm):
    class Meta: model = Review; fields = ['rating', 'title', 'body']; widgets = {'body': forms.Textarea(attrs={'rows': 4})}

class CurrencyForm(forms.Form):
    currency = forms.ModelChoiceField(queryset=Currency.objects.filter(is_selectable=True), empty_label=None)

class PreferenceForm(forms.ModelForm):
    class Meta:
        model = UserPreference
        fields = ['country', 'currency', 'theme']
        widgets = {'country': forms.Select(attrs={'class': 'form-control'}), 'currency': forms.Select(attrs={'class': 'form-control'}), 'theme': forms.Select(choices=[('dark', 'Dark')], attrs={'class': 'form-control'})}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['currency'].queryset = Currency.objects.filter(is_selectable=True)

class PriceAlertForm(forms.ModelForm):
    class Meta:
        model = PriceAlert
        fields = ['target_price', 'currency', 'country', 'condition']
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['currency'].queryset = Currency.objects.filter(is_selectable=True)

class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ['report_type', 'details']

class SellerApplicationForm(forms.ModelForm):
    class Meta:
        model = SellerApplication
        fields = ['business_name', 'country', 'website', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 5})}

class SellerListingForm(forms.ModelForm):
    class Meta:
        model = SellerListing
        fields = ['device', 'price', 'currency', 'country', 'condition', 'availability', 'listing_url']
        widgets = {'listing_url': forms.URLInput(attrs={'placeholder': 'https://your-store.example/product'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['device'].queryset = Device.objects.select_related('brand').order_by('brand__name', 'name')
        self.fields['currency'].queryset = Currency.objects.filter(is_selectable=True)

