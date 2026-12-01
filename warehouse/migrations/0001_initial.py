import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Location',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=2, unique=True)),
                ('column', models.CharField(max_length=1)),
                ('row', models.PositiveSmallIntegerField()),
                ('kind', models.CharField(choices=[('transfer', 'Transfer point'), ('storage', 'Storage')], max_length=10)),
            ],
            options={
                'ordering': ['row', 'column'],
                'constraints': [models.UniqueConstraint(fields=('column', 'row'), name='unique_grid_cell')],
            },
        ),
        migrations.CreateModel(
            name='Pallet',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('pallet_number', models.CharField(max_length=20)),
                ('barcode', models.CharField(max_length=14)),
                ('product_name', models.CharField(max_length=80)),
                ('quantity', models.PositiveIntegerField()),
                ('status', models.CharField(choices=[('in_stock', 'In stock'), ('dispatched', 'Dispatched')], default='in_stock', max_length=12)),
                ('loaded_at', models.DateTimeField()),
                ('unloaded_at', models.DateTimeField(blank=True, null=True)),
                ('loaded_by', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('location', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='pallets', to='warehouse.location')),
                ('unloaded_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-loaded_at'],
            },
        ),
        migrations.CreateModel(
            name='Movement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(choices=[('load', 'Load'), ('unload', 'Unload')], max_length=8)),
                ('username', models.CharField(max_length=150)),
                ('created_at', models.DateTimeField()),
                ('location', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='warehouse.location')),
                ('user', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('pallet', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='movements', to='warehouse.pallet')),
            ],
            options={
                'ordering': ['-created_at', '-id'],
            },
        ),
        migrations.CreateModel(
            name='Shuttle',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=16, unique=True)),
                ('name', models.CharField(max_length=40)),
                ('status', models.CharField(choices=[('idle', 'Idle'), ('busy', 'Busy'), ('charging', 'Charging'), ('offline', 'Offline'), ('fault', 'Fault')], default='idle', max_length=10)),
                ('battery_percent', models.PositiveSmallIntegerField()),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('position', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='warehouse.location')),
            ],
        ),
        migrations.AddIndex(
            model_name='pallet',
            index=models.Index(fields=['status', 'loaded_at'], name='warehouse_p_status_52365a_idx'),
        ),
        migrations.AddIndex(
            model_name='pallet',
            index=models.Index(fields=['unloaded_at'], name='warehouse_p_unloade_b9d6fb_idx'),
        ),
        migrations.AddConstraint(
            model_name='pallet',
            constraint=models.UniqueConstraint(condition=models.Q(('status', 'in_stock')), fields=('location',), name='one_pallet_per_location'),
        ),
        migrations.AddConstraint(
            model_name='pallet',
            constraint=models.UniqueConstraint(condition=models.Q(('status', 'in_stock')), fields=('pallet_number',), name='unique_pallet_number_in_stock'),
        ),
        migrations.AddConstraint(
            model_name='pallet',
            constraint=models.UniqueConstraint(condition=models.Q(('status', 'in_stock')), fields=('barcode',), name='unique_barcode_in_stock'),
        ),
        migrations.AddConstraint(
            model_name='pallet',
            constraint=models.CheckConstraint(condition=models.Q(('quantity__gte', 1), ('quantity__lte', 10000)), name='quantity_in_range'),
        ),
        migrations.AddConstraint(
            model_name='shuttle',
            constraint=models.CheckConstraint(condition=models.Q(('battery_percent__lte', 100)), name='battery_0_100'),
        ),
    ]
