from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import MAX_ATTEMPTS, EmailVerification, Profile

User = get_user_model()


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    verbose_name_plural = "Profil"
    fields = ("role", "is_approved", "group", "phone")


class PendingLibrarianFilter(admin.SimpleListFilter):
    title = "Kutubxonachi tasdig'i"
    parameter_name = "librarian"

    def lookups(self, request, model_admin):
        return [("pending", "Tasdiq kutayotganlar"), ("approved", "Tasdiqlangan kutubxonachilar")]

    def queryset(self, request, queryset):
        prefix = "profile__" if queryset.model is User else ""
        if self.value() == "pending":
            return queryset.filter(**{f"{prefix}role": Profile.Role.LIBRARIAN, f"{prefix}is_approved": False})
        if self.value() == "approved":
            return queryset.filter(**{f"{prefix}role": Profile.Role.LIBRARIAN, f"{prefix}is_approved": True})
        return queryset


@admin.action(description="Tanlangan kutubxonachilarni tasdiqlash")
def approve_librarians(modeladmin, request, queryset):
    profiles = Profile.objects.filter(
        role=Profile.Role.LIBRARIAN, is_approved=False,
        **({"user__in": queryset} if queryset.model is User else {"pk__in": queryset}),
    )
    count = 0
    for profile in profiles:
        profile.approve()
        count += 1
    modeladmin.message_user(request, f"{count} ta kutubxonachi tasdiqlandi.")


@admin.action(description="Kutubxonachi tasdig'ini bekor qilish")
def revoke_librarians(modeladmin, request, queryset):
    filt = {"user__in": queryset} if queryset.model is User else {"pk__in": queryset}
    count = Profile.objects.filter(role=Profile.Role.LIBRARIAN, **filt).update(is_approved=False, approved_at=None)
    modeladmin.message_user(request, f"{count} ta kutubxonachining tasdig'i bekor qilindi.")


admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = (ProfileInline,)
    list_display = ("username", "email", "first_name", "last_name", "role", "group", "phone", "is_active", "is_staff")
    list_filter = (PendingLibrarianFilter, "profile__role", "is_active", "is_staff")
    search_fields = ("username", "email", "first_name", "last_name", "profile__phone", "profile__group")
    list_select_related = ("profile",)
    actions = (approve_librarians, revoke_librarians)

    @admin.display(description="Rol", ordering="profile__role")
    def role(self, obj):
        return obj.profile.role_label if hasattr(obj, "profile") else "—"

    @admin.display(description="Guruh", ordering="profile__group")
    def group(self, obj):
        return getattr(getattr(obj, "profile", None), "group", "") or "—"

    @admin.display(description="Telefon")
    def phone(self, obj):
        return getattr(getattr(obj, "profile", None), "phone", "") or "—"


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "full_name", "role", "is_approved", "group", "phone", "created_at")
    list_filter = (PendingLibrarianFilter, "role", "is_approved", "group")
    search_fields = ("user__username", "user__first_name", "user__last_name", "user__email", "phone", "group")
    list_select_related = ("user",)
    actions = (approve_librarians, revoke_librarians)
    readonly_fields = ("approved_at",)

    @admin.display(description="Ism-familiya")
    def full_name(self, obj):
        return obj.user.get_full_name() or "—"


@admin.register(EmailVerification)
class EmailVerificationAdmin(admin.ModelAdmin):
    list_display = ("user", "email", "code", "created_at", "expires_at", "status", "attempts")
    search_fields = ("user__username", "user__email", "code")
    readonly_fields = ("user", "email", "code", "created_at", "expires_at", "status", "attempts")
    ordering = ("-created_at",)

    @admin.display(description="Email")
    def email(self, obj):
        return obj.user.email

    @admin.display(description="Amal qiladi")
    def expires_at(self, obj):
        return obj.expires_at

    @admin.display(description="Holati")
    def status(self, obj):
        if obj.is_expired:
            return "Muddati o'tgan"
        if obj.is_locked:
            return f"Bloklangan ({MAX_ATTEMPTS} urinish)"
        return "Faol"

    def has_add_permission(self, request):
        # Kodlar faqat ro'yxatdan o'tishda avtomatik yaratiladi
        return False
