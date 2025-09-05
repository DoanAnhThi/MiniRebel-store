from django.contrib import admin
from django.http import HttpResponse
import csv
from datetime import datetime
from .models import SingleProduct, UserCart, Order, Contact, DigitalBonusProduct, BonusCart, OrderItem


def _get_field_names(admin_model):
    """Find sensible columns to export: prefer list_display, else model fields."""
    if getattr(admin_model, 'list_display', None):
        # Exclude callables that are not field names, keep as-is (we'll str() values)
        return [c for c in admin_model.list_display]
    # Fallback to concrete model fields
    return [f.name for f in admin_model.model._meta.get_fields() if getattr(f, 'concrete', False) and not getattr(f, 'many_to_many', False)]


def _row_from_obj(obj, columns):
    row = []
    for col in columns:
        try:
            value = getattr(obj, col)
            value = value() if callable(value) else value
        except Exception:
            value = ''
        if value is None:
            value = ''
        row.append(str(value))
    return row


def export_queryset_to_csv(admin_model, request, queryset, filename_prefix):
    columns = _get_field_names(admin_model)
    timestamp = datetime.utcnow().strftime('%Y%m%d-%H%M%S')
    filename = f"{filename_prefix}-{timestamp}.csv"
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    # Prepend UTF-8 BOM so Excel opens Unicode correctly
    response.write('\ufeff')
    # Use semicolon delimiter for locales where Excel expects ';'
    writer = csv.writer(response, delimiter=';', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(columns)
    for obj in queryset:
        writer.writerow(_row_from_obj(obj, columns))
    return response


def make_export_action(model_admin_class):
    """Attach a single 'Export CSV' action.
    - If rows are selected, export only selected
    - Otherwise, export the current filtered queryset (current view)
    """
    def export_csv(modeladmin, request, queryset):
        has_selection = bool(request.POST.getlist('_selected_action'))
        if has_selection:
            use_qs = queryset
            suffix = 'selected'
        else:
            use_qs = modeladmin.get_queryset(request)
            suffix = 'filtered'
        return export_queryset_to_csv(modeladmin, request, use_qs, f"{modeladmin.model._meta.model_name}-{suffix}")
    export_csv.short_description = "Export CSV"

    current_actions = list(getattr(model_admin_class, 'actions', []) or [])
    model_admin_class.actions = current_actions + [export_csv]
    return model_admin_class


@admin.register(SingleProduct)
@make_export_action
class SingleProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'currency', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(DigitalBonusProduct)
@make_export_action
class DigitalBonusProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'currency', 'is_active', 'is_digital', 'created_at']
    list_filter = ['is_active', 'is_digital', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(UserCart)
@make_export_action
class UserCartAdmin(admin.ModelAdmin):
    list_display = ['user', 'product', 'quantity', 'total_price', 'created_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'user__email', 'product__name']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(BonusCart)
@make_export_action
class BonusCartAdmin(admin.ModelAdmin):
    list_display = ['user', 'product', 'quantity', 'total_price', 'created_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'user__email', 'product__name']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(Order)
@make_export_action
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'get_product_names', 'get_quantity', 'total_amount', 'currency', 'status', 'gender', 'size', 'personalization', 'created_at']
    list_filter = ['status', 'created_at', 'country']
    search_fields = ['user__username', 'user__email', 'first_name', 'last_name', 'email']
    readonly_fields = ['id', 'created_at', 'updated_at', 'get_product_names', 'get_quantity', 'gender', 'size', 'personalization']

    def get_product_names(self, obj):
        """Display product names from OrderItems"""
        products = []
        for item in obj.order_items.all():
            if item.single_product:
                product_name = f"Main: {item.single_product.name} (x{item.quantity})"
                if item.gender:
                    product_name += f" - {item.gender}"
                if item.size:
                    product_name += f" - {item.size}"
                products.append(product_name)
            elif item.bonus_product:
                products.append(f"Bonus: {item.bonus_product.name} (x{item.quantity})")

        return "; ".join(products) if products else 'N/A'
    get_product_names.short_description = 'Products'

    def get_quantity(self, obj):
        """Display total quantity"""
        return obj.quantity
    get_quantity.short_description = 'Total Quantity'

    fieldsets = (
        ('Order Information', {
            'fields': ('id', 'user', 'get_product_names', 'get_quantity', 'total_amount', 'currency', 'status', 'gender', 'size', 'personalization', 'shirtigo_order_id')
        }),
        ('Customer Information', {
            'fields': ('email', 'first_name', 'last_name', 'phone')
        }),
        ('Shipping Address', {
            'fields': ('address', 'city', 'country', 'postal_code')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(OrderItem)
@make_export_action
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['order', 'product_type', 'get_product_name', 'quantity', 'unit_price', 'total_price', 'gender', 'size', 'personalization', 'created_at']
    list_filter = ['product_type', 'created_at']
    search_fields = ['order__id', 'single_product__name', 'bonus_product__name']
    readonly_fields = ['created_at']

    def get_product_name(self, obj):
        """Display product name based on product type"""
        if obj.single_product:
            return obj.single_product.name
        elif obj.bonus_product:
            return obj.bonus_product.name
        return 'N/A'
    get_product_name.short_description = 'Product Name'


@admin.register(Contact)
@make_export_action
class ContactAdmin(admin.ModelAdmin):
    list_display = ['name', 'email', 'phone', 'created_at', 'is_read']
    list_filter = ['is_read', 'created_at']
    search_fields = ['name', 'email', 'message']
    readonly_fields = ['created_at']
    list_editable = ['is_read']

    fieldsets = (
        ('Contact Information', {
            'fields': ('name', 'email', 'phone', 'message')
        }),
        ('Status', {
            'fields': ('is_read',)
        }),
        ('Timestamps', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )
