from django.core.management.base import BaseCommand, CommandError
from apps.core.services import refresh_rates

class Command(BaseCommand):
    help = 'Refresh persisted exchange rates from the configured provider or fallback provider.'
    def add_arguments(self, parser): parser.add_argument('--base', default='USD')
    def handle(self, *args, **options):
        try: count = refresh_rates(options['base'].upper())
        except Exception as exc: raise CommandError(f'Exchange-rate refresh failed safely: {exc}')
        if count: self.stdout.write(self.style.SUCCESS(f'Saved {count} exchange rates.'))
        else: self.stdout.write(self.style.WARNING('No rates saved. Configure a provider and verify its response.'))
