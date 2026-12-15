from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import LoginForm, ProfileForm, RegisterForm, VerifyCodeForm
from .models import EmailVerification, Profile

User = get_user_model()
SESSION_KEY = "pending_user_id"


def send_verification_code(user):
    """Yangi kod yaratadi va emailga yuboradi (hozircha console ga chiqadi)."""
    code = EmailVerification.generate_code()
    verification, _ = EmailVerification.objects.get_or_create(user=user)
    verification.set_code(code)
    verification.save()

    send_mail(
        subject="ZarKitob: tasdiqlash kodi",
        message=(
            f"Salom, {user.first_name or user.username}!\n\n"
            f"Ro'yxatdan o'tish uchun tasdiqlash kodingiz: {code}\n"
            f"Kod {settings.VERIFICATION_CODE_TTL_MINUTES} daqiqa amal qiladi.\n\n"
            "Agar siz ro'yxatdan o'tmagan bo'lsangiz, bu xatni e'tiborsiz qoldiring."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )


def register(request):
    if request.user.is_authenticated:
        return redirect("library:book_list")

    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            # Shu username/email bilan tasdiqlanmagan eski urinishlarni tozalaymiz
            User.objects.filter(
                Q(username__iexact=data["username"])
                | Q(email__iexact=data["email"])
                | Q(profile__phone=data["phone"]),
                is_active=False,
            ).delete()
            user = User.objects.create_user(
                username=data["username"],
                email=data["email"],
                password=data["password1"],
                first_name=data["first_name"],
                last_name=data.get("last_name", ""),
                is_active=False,
            )
            profile = Profile(user=user, phone=data["phone"], group=data["group"])
            profile.set_role(data["role"])
            profile.save()
            send_verification_code(user)
        request.session[SESSION_KEY] = user.pk
        messages.info(request, f"{user.email} manziliga 6 xonali kod yuborildi.")
        return redirect("accounts:verify")

    return render(request, "accounts/register.html", {"form": form})


def _pending_user(request):
    user_id = request.session.get(SESSION_KEY)
    if not user_id:
        return None
    return User.objects.filter(pk=user_id, is_active=False).first()


def verify(request):
    user = _pending_user(request)
    if user is None:
        messages.warning(request, "Avval ro'yxatdan o'ting.")
        return redirect("accounts:register")

    verification = getattr(user, "email_verification", None)
    form = VerifyCodeForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        if verification is None or verification.is_expired:
            form.add_error("code", "Kod muddati tugagan. Yangi kod so'rang.")
        elif verification.is_locked:
            form.add_error("code", "Urinishlar soni tugadi. Yangi kod so'rang.")
        elif verification.check_code(form.cleaned_data["code"]):
            user.is_active = True
            user.save(update_fields=["is_active"])
            verification.delete()
            del request.session[SESSION_KEY]
            login(request, user, backend="accounts.backends.EmailOrUsernameBackend")
            messages.success(request, "Email tasdiqlandi. Xush kelibsiz!")
            if user.profile.is_pending_librarian:
                messages.info(
                    request,
                    "Kutubxonachi rolingizni admin tasdiqlashi kerak. Tasdiqlangach, kutubxonachi paneli ochiladi.",
                )
            return redirect("library:book_list")
        else:
            form.add_error("code", "Kod noto'g'ri.")

    return render(request, "accounts/verify.html", {"form": form, "pending_email": user.email})


@require_POST
def resend_code(request):
    user = _pending_user(request)
    if user is None:
        return redirect("accounts:register")
    send_verification_code(user)
    messages.info(request, "Yangi kod yuborildi.")
    return redirect("accounts:verify")


@login_required
def profile(request):
    Profile.objects.get_or_create(user=request.user)
    user = request.user
    borrows = user.borrows.select_related("book", "book__author")
    return render(
        request,
        "accounts/profile.html",
        {
            "profile_user": user,
            "active_borrows": borrows.filter(status__in=["requested", "active", "return_requested"]).order_by("due_date"),
            "total_borrows": borrows.count(),
        },
    )


@login_required
def profile_edit(request):
    Profile.objects.get_or_create(user=request.user)
    form = ProfileForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profil yangilandi.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile_edit.html", {"form": form})


class CustomLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True
