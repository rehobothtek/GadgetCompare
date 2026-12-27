from django.urls import path
from django.contrib.auth import views as auth_views
from . import api, views

urlpatterns = [
    path('', views.home, name='home'), path('devices/', views.catalogue, name='catalogue'), path('devices/<slug:slug>/', views.device_detail, name='device_detail'),
    path('compare/', views.compare, name='compare'), path('compare/shared/<slug:token>/', views.compare_shared, name='compare_shared'), path('compare/add/<int:device_id>/', views.compare_add, name='compare_add'), path('compare/add-selected/', views.compare_add_selected, name='compare_add_selected'), path('compare/remove/<int:device_id>/', views.compare_remove, name='compare_remove'),
    path('budget-finder/', views.budget_finder, name='budget_finder'), path('currency/', views.set_currency, name='set_currency'),
    path('register/', views.register, name='register'), path('login/', auth_views.LoginView.as_view(template_name='accounts/login.html'), name='login'), path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'), path('notifications/<int:notification_id>/read/', views.mark_notification_read, name='mark_notification_read'), path('seller/apply/', views.seller_apply, name='seller_apply'), path('seller/listings/new/', views.seller_listing_edit, name='seller_listing_new'), path('seller/listings/<int:listing_id>/edit/', views.seller_listing_edit, name='seller_listing_edit'), path('seller/listings/<int:listing_id>/report/', views.report_listing, name='report_listing'), path('favourite/<int:device_id>/', views.toggle_favourite, name='toggle_favourite'), path('review/<slug:slug>/', views.add_review, name='add_review'), path('price-alert/<slug:slug>/', views.create_price_alert, name='create_price_alert'), path('report/<slug:slug>/', views.report_device, name='report_device'),
    path('guides/', views.guides, name='guides'), path('guides/<slug:slug>/', views.guide_detail, name='guide_detail'), path('recommendations/', views.recommendations, name='recommendations'), path('api/', api.api_root, name='api_root'), path('api/devices/', api.DeviceListAPI.as_view(), name='device_api'), path('api/devices/<slug:slug>/', api.DeviceDetailAPI.as_view(), name='device_detail_api'),
]

