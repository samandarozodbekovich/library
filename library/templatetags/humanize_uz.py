from django import template

register = template.Library()


@register.filter
def space_thousands(value):
    """15485 -> '15 485' (o'zbekcha raqam yozuvi)."""
    try:
        return f"{int(value):,}".replace(",", " ")
    except (TypeError, ValueError):
        return value
