from django.db.models import Q
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny
from .models import Device

def api_root(request):
    return Response({'devices': request.build_absolute_uri('/api/devices/'), 'device_detail': request.build_absolute_uri('/api/devices/{slug}/'), 'authentication': 'Session or Basic authentication is available; device reads are public.'})

class DeviceSerializer(serializers.ModelSerializer):
    brand = serializers.CharField(source='brand.name', read_only=True)
    category = serializers.CharField(source='category.name', read_only=True)
    url = serializers.SerializerMethodField()
    specifications = serializers.SerializerMethodField()
    class Meta:
        model = Device
        fields = ['id', 'name', 'slug', 'brand', 'category', 'model_number', 'description', 'release_date', 'condition', 'last_verified_at', 'url', 'specifications']
    def get_url(self, obj): return self.context['request'].build_absolute_uri(obj.get_absolute_url())
    def get_specifications(self, obj): return [{'name': item.specification_type.name, 'value': item.value, 'verified': item.is_verified} for item in obj.specifications.select_related('specification_type').all()]

class DeviceListAPI(ListAPIView):
    serializer_class = DeviceSerializer
    permission_classes = [AllowAny]
    queryset = Device.objects.select_related('brand', 'category').prefetch_related('specifications__specification_type').order_by('-popularity', 'name')
    def get_queryset(self):
        queryset = super().get_queryset()
        query = self.request.query_params.get('q', '').strip()
        if query: queryset = queryset.filter(Q(name__icontains=query) | Q(model_number__icontains=query) | Q(brand__name__icontains=query) | Q(specifications__value__icontains=query)).distinct()
        if self.request.query_params.get('category'): queryset = queryset.filter(category__slug=self.request.query_params['category'])
        if self.request.query_params.get('brand'): queryset = queryset.filter(brand__slug=self.request.query_params['brand'])
        return queryset

class DeviceDetailAPI(RetrieveAPIView):
    serializer_class = DeviceSerializer
    permission_classes = [AllowAny]
    queryset = Device.objects.select_related('brand', 'category').prefetch_related('specifications__specification_type')
