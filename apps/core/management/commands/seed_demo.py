from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.text import slugify
from apps.core.models import Brand, Category, Currency, Device, DeviceSpecification, SpecificationGroup, SpecificationType

class Command(BaseCommand):
    help = 'Load clearly labelled demo GadgetCompare catalogue data.'
    def handle(self, *args, **options):
        currencies = {'USD': ('US Dollar', '$'), 'NGN': ('Nigerian Naira', '₦'), 'GBP': ('British Pound', '£'), 'EUR': ('Euro', '€'), 'GHS': ('Ghanaian Cedi', 'GH₵'), 'KES': ('Kenyan Shilling', 'KSh'), 'ZAR': ('South African Rand', 'R'), 'INR': ('Indian Rupee', '₹'), 'CAD': ('Canadian Dollar', 'C$'), 'AUD': ('Australian Dollar', 'A$'), 'JPY': ('Japanese Yen', '¥'), 'CNY': ('Chinese Yuan', '¥'), 'AED': ('UAE Dirham', 'د.إ'), 'SAR': ('Saudi Riyal', '﷼')}
        cur = {code: Currency.objects.update_or_create(code=code, defaults={'name': name, 'symbol': symbol})[0] for code, (name, symbol) in currencies.items()}
        cats = {}
        for name, icon in [('Smartphones', 'smartphone'), ('Laptops', 'laptop'), ('Tablets', 'tablet'), ('Headphones', 'headphones'), ('Cameras', 'camera'), ('Gaming Consoles', 'gamepad-2')]: cats[name] = Category.objects.update_or_create(slug=slugify(name), defaults={'name': name, 'icon': icon})[0]
        names = ['Samsung', 'Apple', 'Google', 'Xiaomi', 'Tecno', 'Infinix', 'OPPO', 'OnePlus', 'Motorola', 'Dell', 'Lenovo', 'ASUS', 'HP', 'Acer', 'MSI', 'Microsoft', 'Sony', 'JBL', 'Canon', 'Nintendo']
        brands = {n: Brand.objects.update_or_create(slug=slugify(n), defaults={'name': n})[0] for n in names}
        specs = [('Performance', ['Processor', 'RAM', 'Storage']), ('Display', ['Display', 'Refresh rate']), ('Battery', ['Battery']), ('Camera', ['Main camera'])]
        types = {}
        for order, (group_name, type_names) in enumerate(specs):
            group, _ = SpecificationGroup.objects.get_or_create(name=group_name, defaults={'order': order})
            for index, type_name in enumerate(type_names): types[type_name] = SpecificationType.objects.get_or_create(group=group, key=slugify(type_name), defaults={'name': type_name, 'order': index})[0]
        products = [
            ('Samsung', 'Galaxy S24', 'Smartphones', 'Snapdragon 8 Gen 3', '8 GB', '799'), ('Samsung', 'Galaxy A55', 'Smartphones', 'Exynos 1480', '8 GB', '449'), ('Samsung', 'Galaxy A15', 'Smartphones', 'MediaTek Helio G99', '6 GB', '179'),
            ('Apple', 'iPhone 15', 'Smartphones', 'A16 Bionic', '6 GB', '799'), ('Apple', 'iPhone 15 Pro', 'Smartphones', 'A17 Pro', '8 GB', '999'), ('Apple', 'iPhone SE', 'Smartphones', 'A15 Bionic', '4 GB', '429'),
            ('Google', 'Pixel 8 Pro', 'Smartphones', 'Tensor G3', '12 GB', '999'), ('Google', 'Pixel 8a', 'Smartphones', 'Tensor G3', '8 GB', '499'),
            ('Xiaomi', '14 Ultra', 'Smartphones', 'Snapdragon 8 Gen 3', '16 GB', '999'), ('Xiaomi', 'Redmi Note 13 Pro', 'Smartphones', 'Snapdragon 7s Gen 2', '8 GB', '329'),
            ('Tecno', 'Camon 30 Pro', 'Smartphones', 'MediaTek Dimensity 8200', '12 GB', '349'), ('Tecno', 'Spark 20', 'Smartphones', 'MediaTek Helio G85', '8 GB', '149'),
            ('Infinix', 'Note 40 Pro', 'Smartphones', 'MediaTek Helio G99', '8 GB', '259'), ('OPPO', 'Reno 11', 'Smartphones', 'MediaTek Dimensity 7050', '8 GB', '399'), ('OnePlus', '12R', 'Smartphones', 'Snapdragon 8 Gen 2', '16 GB', '499'), ('Motorola', 'Edge 50 Fusion', 'Smartphones', 'Snapdragon 7s Gen 2', '12 GB', '399'),
            ('Dell', 'XPS 14', 'Laptops', 'Intel Core Ultra 7', '32 GB', '1499'), ('Dell', 'Inspiron 14', 'Laptops', 'Intel Core i5', '16 GB', '649'), ('Lenovo', 'ThinkPad E14', 'Laptops', 'AMD Ryzen 7', '16 GB', '699'), ('Lenovo', 'IdeaPad Slim 3', 'Laptops', 'AMD Ryzen 5', '8 GB', '449'), ('ASUS', 'ROG Zephyrus G14', 'Laptops', 'AMD Ryzen 9', '32 GB', '1599'), ('ASUS', 'Vivobook 15', 'Laptops', 'Intel Core i5', '16 GB', '599'), ('HP', 'Pavilion 14', 'Laptops', 'Intel Core i5', '16 GB', '649'), ('Acer', 'Swift Go 14', 'Laptops', 'Intel Core Ultra 5', '16 GB', '749'), ('MSI', 'Katana 15', 'Laptops', 'Intel Core i7', '16 GB', '1199'), ('Microsoft', 'Surface Laptop 6', 'Laptops', 'Intel Core Ultra 7', '16 GB', '1399'),
            ('Samsung', 'Galaxy Tab S9 FE', 'Tablets', 'Exynos 1380', '6 GB', '449'), ('Apple', 'iPad Air', 'Tablets', 'Apple M2', '8 GB', '599'), ('Xiaomi', 'Pad 6', 'Tablets', 'Snapdragon 870', '8 GB', '349'),
            ('Sony', 'WH-1000XM5', 'Headphones', 'Integrated processor', 'N/A', '349'), ('JBL', 'Live 770NC', 'Headphones', 'JBL sound driver', 'N/A', '199'), ('Canon', 'EOS R50', 'Cameras', 'APS-C sensor', 'N/A', '679'), ('Nintendo', 'Switch OLED', 'Gaming Consoles', 'Custom NVIDIA processor', 'N/A', '349')
        ]
        for brand, name, category, processor, ram, price in products:
            device, _ = Device.objects.update_or_create(slug=slugify(f'{brand}-{name}'), defaults={'brand': brands[brand], 'category': cats[category], 'name': name, 'description': f'Demo record for development. {brand} {name} is sample catalogue data and should be replaced with verified production sources.', 'launch_price': price, 'launch_currency': cur['USD'], 'is_demo': True, 'is_featured': True, 'last_verified_at': timezone.now()})
            for typ, value in [('Processor', processor), ('RAM', ram), ('Storage', '256 GB'), ('Display', 'High-resolution display'), ('Battery', 'All-day battery')]: DeviceSpecification.objects.update_or_create(device=device, specification_type=types[typ], defaults={'value': value, 'is_verified': False, 'source': 'Demo data — verify before production'})
        self.stdout.write(self.style.SUCCESS('Demo catalogue loaded. Records are labelled as demo data.'))

