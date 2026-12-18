from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('workorders', '0003_alter_approvallog_options_alter_workorder_options_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='workorder',
            name='parent',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='children',
                to='workorders.workorder',
                verbose_name='دستورکار پیش‌نیاز',
            ),
        ),
        migrations.AlterField(
            model_name='workorder',
            name='workshop',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='work_orders',
                to='workorders.workshop',
                verbose_name='کارگاه',
            ),
        ),
        migrations.AlterField(
            model_name='approvallog',
            name='work_order',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='approvals',
                to='workorders.workorder',
                verbose_name='دستورکار',
            ),
        ),
        migrations.AlterField(
            model_name='approvallog',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                to=settings.AUTH_USER_MODEL,
                verbose_name='کاربر تأییدکننده',
            ),
        ),
    ]
