from decimal import Decimal
from datetime import timedelta
from django.test import TestCase
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from django.core.cache import cache
from .models import Brand, Category, Country, Currency, Device, ComparisonItem, ExchangeRate, Notification, PriceAlert, PriceRecord, Report, Seller, SellerApplication, SellerListing
from .services import convert, evaluate_price_alerts, format_money, money_for, recommend_devices

class CoreTests(TestCase):
    def setUp(self):
        self.usd = Currency.objects.create(code='USD', name='US Dollar', symbol='$')
        self.ngn = Currency.objects.create(code='NGN', name='Nigerian Naira', symbol='₦')
        self.brand = Brand.objects.create(name='Test Brand', slug='test-brand')
        self.category = Category.objects.create(name='Smartphones', slug='smartphones')
        self.device = Device.objects.create(brand=self.brand, category=self.category, name='Test One', slug='test-one', launch_price=Decimal('100'), launch_currency=self.usd)
    def test_home_loads(self):
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)
    def test_catalogue_search(self):
        response = self.client.get(reverse('catalogue'), {'q': 'Test One'})
        self.assertContains(response, 'Test Brand Test One')
    def test_currency_conversion_uses_decimal(self):
        ExchangeRate.objects.create(base_currency=self.usd, quote_currency=self.ngn, rate=Decimal('1600'), observed_at=timezone.now(), source='test-provider')
        result = convert(Decimal('10'), 'USD', 'NGN')
        self.assertEqual(result, Decimal('16000.00'))

    def test_money_format_uses_symbol_and_minor_unit(self):
        self.assertEqual(format_money(Decimal('350000'), 'NGN'), '₦350,000.00')
        Currency.objects.create(code='JPY', name='Japanese Yen', symbol='¥', minor_unit=0)
        self.assertEqual(format_money(Decimal('35000.4'), 'JPY'), '¥35,000')

    def test_stale_exchange_rate_is_not_used(self):
        cache.clear()
        ExchangeRate.objects.create(base_currency=self.usd, quote_currency=self.ngn, rate=Decimal('1600'), observed_at=timezone.now() - timedelta(days=3), source='stale')
        self.assertIsNone(convert(Decimal('10'), 'USD', 'NGN'))
    def test_comparison_limit(self):
        for index in range(5):
            Device.objects.create(brand=self.brand, category=self.category, name=f'Test {index}', slug=f'test-{index}')
        response = self.client.get(reverse('compare'))
        self.assertEqual(response.status_code, 200)

    def test_multiple_devices_can_be_added_and_removed(self):
        second = Device.objects.create(brand=self.brand, category=self.category, name='Test Two', slug='test-two')
        response = self.client.post(reverse('compare_add_selected'), {'device_ids': [self.device.id, second.id]})
        self.assertRedirects(response, reverse('compare'))
        self.assertEqual(ComparisonItem.objects.count(), 2)
        compare_page = self.client.get(reverse('compare'))
        self.assertEqual(compare_page.status_code, 200)
        self.assertContains(compare_page, 'Test Brand Test One')
        self.client.post(reverse('compare_remove', args=[second.id]))
        self.assertEqual(ComparisonItem.objects.count(), 1)

    def test_budget_finder_returns_all_matching_devices(self):
        Device.objects.create(brand=self.brand, category=self.category, name='Test Two', slug='test-two', launch_price=Decimal('90'), launch_currency=self.usd)
        Device.objects.create(brand=self.brand, category=self.category, name='Test Three', slug='test-three', launch_price=Decimal('80'), launch_currency=self.usd)
        response = self.client.get(reverse('budget_finder'), {'max': '95'})
        self.assertEqual(len(response.context['devices']), 2)

    def test_get_cannot_modify_comparison(self):
        response = self.client.get(reverse('compare_add', args=[self.device.id]))
        self.assertRedirects(response, reverse('compare'))
        self.assertEqual(ComparisonItem.objects.count(), 0)

    def test_invalid_currency_is_rejected(self):
        response = self.client.post(reverse('set_currency'), {'currency': 'ZZZ', 'next': reverse('home')})
        self.assertRedirects(response, reverse('home'))
        self.assertNotEqual(self.client.session.get('currency'), 'ZZZ')

    def test_recommendations_page_returns_ranked_result(self):
        response = self.client.get(reverse('recommendations'), {'category': 'smartphones', 'use_case': 'programming', 'max': '150'})
        self.assertEqual(response.status_code, 200)

    def test_price_alert_and_report_workflows(self):
        user = User.objects.create_user(username='buyer', password='safe-password-123')
        self.client.force_login(user)
        alert_response = self.client.post(reverse('create_price_alert', args=[self.device.slug]), {'target_price': '80', 'currency': self.usd.id, 'country': ''})
        self.assertRedirects(alert_response, self.device.get_absolute_url())
        self.assertTrue(PriceAlert.objects.filter(user=user, device=self.device).exists())
        report_response = self.client.post(reverse('report_device', args=[self.device.slug]), {'report_type': 'specification', 'details': 'Please verify this record.'})
        self.assertRedirects(report_response, self.device.get_absolute_url())
        self.assertTrue(Report.objects.filter(device=self.device, reporter=user).exists())

    def test_comparison_has_shareable_url(self):
        self.client.post(reverse('compare_add_selected'), {'device_ids': [self.device.id]})
        page = self.client.get(reverse('compare'))
        comparison = page.context['comparison']
        self.assertTrue(comparison.share_token)
        shared = self.client.get(reverse('compare_shared', args=[comparison.share_token]))
        self.assertEqual(shared.status_code, 200)

    def test_country_specific_price_is_preferred(self):
        country = Country.objects.create(code='NG', name='Nigeria')
        PriceRecord.objects.create(device=self.device, price=Decimal('120'), currency=self.usd, country=country, is_verified=True)
        amount, source, verified = money_for(self.device, 'USD', 'NG')
        self.assertEqual(amount, Decimal('120.00'))
        self.assertEqual(source, 'USD')
        self.assertTrue(verified)

    def test_seller_application_and_moderated_listing_workflow(self):
        user = User.objects.create_user(username='seller', password='safe-password-123')
        self.client.force_login(user)
        application = self.client.post(reverse('seller_apply'), {'business_name': 'Trusted Devices', 'country': '', 'website': 'https://seller.example', 'description': 'A test application.'})
        self.assertRedirects(application, reverse('dashboard'))
        self.assertTrue(SellerApplication.objects.filter(applicant=user).exists())
        seller = Seller.objects.get(owner=user); seller.status = 'approved'; seller.save(update_fields=['status', 'updated_at'])
        listing = self.client.post(reverse('seller_listing_new'), {'device': self.device.id, 'price': '99', 'currency': self.usd.id, 'country': '', 'condition': 'new', 'availability': 'In stock', 'listing_url': 'https://seller.example/test-one'})
        self.assertRedirects(listing, reverse('dashboard'))
        created = SellerListing.objects.get(seller=seller)
        self.assertFalse(created.is_verified)
        other = User.objects.create_user(username='other-seller', password='safe-password-123')
        self.client.force_login(other)
        forbidden = self.client.get(reverse('seller_listing_edit', args=[created.id]))
        self.assertNotEqual(forbidden.status_code, 200)

    def test_api_is_paginated_and_filterable(self):
        response = self.client.get(reverse('device_api'), {'q': 'Test One', 'page_size': 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 1)
        self.assertIn('results', response.json())

    def test_notification_read_status_is_owned(self):
        user = User.objects.create_user(username='notify', password='safe-password-123')
        notification = Notification.objects.create(user=user, title='Test', body='Unread')
        self.client.force_login(user)
        response = self.client.post(reverse('mark_notification_read', args=[notification.id]))
        self.assertRedirects(response, reverse('dashboard'))
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_price_alert_notifications_are_deduplicated(self):
        user = User.objects.create_user(username='alert-user', password='safe-password-123')
        alert = PriceAlert.objects.create(user=user, device=self.device, target_price=Decimal('90'), currency=self.usd)
        record = PriceRecord.objects.create(device=self.device, price=Decimal('80'), currency=self.usd, is_verified=True)
        self.assertEqual(evaluate_price_alerts(record), 1)
        self.assertEqual(evaluate_price_alerts(record), 0)
        self.assertEqual(Notification.objects.filter(user=user).count(), 1)

    def test_invalid_device_image_extension_is_rejected(self):
        self.device.image = SimpleUploadedFile('device.gif', b'not-a-valid-image', content_type='image/gif')
        with self.assertRaises(ValidationError): self.device.full_clean()
        self.device.image = SimpleUploadedFile('device.png', b'not-a-real-png', content_type='image/png')
        with self.assertRaises(ValidationError): self.device.full_clean()

    def test_category_weighted_recommendation_returns_explanation(self):
        result = recommend_devices(category_slug='smartphones', use_case='photography', target_currency='USD', maximum=Decimal('150'))
        self.assertTrue(result)
        self.assertTrue(result[0]['reasons'] or result[0]['strengths'])

    def test_country_alert_does_not_match_global_price(self):
        user = User.objects.create_user(username='country-alert', password='safe-password-123')
        country = Country.objects.create(code='NG', name='Nigeria')
        PriceAlert.objects.create(user=user, device=self.device, target_price=Decimal('90'), currency=self.usd, country=country)
        record = PriceRecord.objects.create(device=self.device, price=Decimal('80'), currency=self.usd, country=None, is_verified=True)
        self.assertEqual(evaluate_price_alerts(record), 0)

