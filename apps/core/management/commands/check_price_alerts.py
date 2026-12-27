from django.core.management.base import BaseCommand
from datetime import timedelta
from django.utils import timezone
from apps.core.models import PriceRecord
from apps.core.services import evaluate_price_alerts

class Command(BaseCommand):
    help = 'Evaluate verified price records against active in-app price alerts.'
    def add_arguments(self, parser): parser.add_argument('--hours', type=int, default=48)
    def handle(self, *args, **options):
        sent = 0
        cutoff = timezone.now() - timedelta(hours=options['hours'])
        for record in PriceRecord.objects.filter(is_verified=True, created_at__gte=cutoff).select_related('device', 'currency', 'country'):
            sent += evaluate_price_alerts(record)
        self.stdout.write(self.style.SUCCESS(f'Created {sent} price-alert notification(s).'))
