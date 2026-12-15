from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm

from .models import Profile, normalize_phone

User = get_user_model()


class ProfileFieldsMixin:
    """Telefon, rol va guruh maydonlarini tekshirish (ro'yxatdan o'tish va profil formasi uchun)."""

    exclude_user = None  # profilni tahrirlashda o'zini hisobga olmaslik uchun

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data["phone"])
        taken = Profile.objects.filter(phone=phone, user__is_active=True)
        if self.exclude_user is not None:
            taken = taken.exclude(user=self.exclude_user)
        if taken.exists():
            raise forms.ValidationError("Bu telefon raqam bilan allaqachon ro'yxatdan o'tilgan.")
        return phone

    def clean_group(self):
        return self.cleaned_data.get("group", "").strip()

    def _clean_role_group(self, cleaned):
        if cleaned.get("role") == Profile.Role.STUDENT:
            if not cleaned.get("group"):
                self.add_error("group", "O'quvchi bo'lsangiz, qaysi guruhda o'qishingizni kiriting.")
        else:
            cleaned["group"] = ""


PHONE_WIDGET = forms.TextInput(
    attrs={"placeholder": "+998 90 123 45 67", "inputmode": "tel", "autocomplete": "tel"}
)
ROLE_WIDGET = forms.RadioSelect(attrs={"class": "role-radio"})
GROUP_WIDGET = forms.TextInput(attrs={"placeholder": "Masalan: 210-guruh"})


class RegisterForm(ProfileFieldsMixin, forms.Form):
    username = forms.CharField(label="Foydalanuvchi nomi", max_length=150)
    first_name = forms.CharField(label="Ism", max_length=150)
    last_name = forms.CharField(label="Familiya", max_length=150, required=False)
    email = forms.EmailField(label="Email")
    phone = forms.CharField(label="Telefon raqam", max_length=20, widget=PHONE_WIDGET)
    role = forms.ChoiceField(
        label="Siz kimsiz?", choices=Profile.Role.choices, initial=Profile.Role.STUDENT, widget=ROLE_WIDGET
    )
    group = forms.CharField(label="Qaysi guruhda o'qiysiz?", max_length=50, required=False, widget=GROUP_WIDGET)
    password1 = forms.CharField(label="Parol", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Parolni takrorlang", widget=forms.PasswordInput)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username, is_active=True).exists():
            raise forms.ValidationError("Bu foydalanuvchi nomi band.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email, is_active=True).exists():
            raise forms.ValidationError("Bu email bilan allaqachon ro'yxatdan o'tilgan.")
        return email

    def clean(self):
        cleaned = super().clean()
        self._clean_role_group(cleaned)
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Parollar mos kelmadi.")
        if p1:
            temp_user = User(
                username=cleaned.get("username", ""),
                email=cleaned.get("email", ""),
                first_name=cleaned.get("first_name", ""),
            )
            try:
                password_validation.validate_password(p1, temp_user)
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return cleaned


class ProfileForm(ProfileFieldsMixin, forms.Form):
    first_name = forms.CharField(label="Ism", max_length=150)
    last_name = forms.CharField(label="Familiya", max_length=150, required=False)
    phone = forms.CharField(label="Telefon raqam", max_length=20, widget=PHONE_WIDGET)
    role = forms.ChoiceField(label="Rol", choices=Profile.Role.choices, widget=ROLE_WIDGET)
    group = forms.CharField(label="Guruh", max_length=50, required=False, widget=GROUP_WIDGET)

    def __init__(self, *args, user, **kwargs):
        self.exclude_user = user
        profile = user.profile
        kwargs.setdefault(
            "initial",
            {
                "first_name": user.first_name,
                "last_name": user.last_name,
                "phone": profile.phone,
                "role": profile.role,
                "group": profile.group,
            },
        )
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        self._clean_role_group(cleaned)
        return cleaned

    def save(self):
        user = self.exclude_user
        data = self.cleaned_data
        user.first_name = data["first_name"]
        user.last_name = data.get("last_name", "")
        user.save(update_fields=["first_name", "last_name"])
        profile = user.profile
        profile.phone = data["phone"]
        profile.set_role(data["role"])
        profile.group = data["group"]
        profile.save()
        return profile


class VerifyCodeForm(forms.Form):
    code = forms.CharField(
        label="Tasdiqlash kodi",
        min_length=6,
        max_length=6,
        widget=forms.TextInput(
            attrs={"autocomplete": "one-time-code", "inputmode": "numeric", "placeholder": "123456"}
        ),
    )

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        if not code.isdigit():
            raise forms.ValidationError("Kod faqat raqamlardan iborat bo'lishi kerak.")
        return code


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Username yoki email", max_length=254)

    error_messages = {
        "invalid_login": "Login yoki parol noto'g'ri.",
        "inactive": "Hisob hali tasdiqlanmagan. Emailingizdagi kodni kiriting.",
    }
