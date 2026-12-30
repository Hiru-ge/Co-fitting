from django.db import models
from django.contrib.auth.models import BaseUserManager, AbstractBaseUser, PermissionsMixin
from django.contrib.auth import logout
from Co_fitting.services.email_service import EmailService
from Co_fitting.utils.security_utils import SecurityUtils
from Co_fitting.utils.constants import AppConstants


class UserManager(BaseUserManager):

    def create_user(self, username, email, password=None):
        if not email:
            raise ValueError('Enter Email!')
        user = self.model(
            username=username,
            email=email
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None):
        user = self.model(
            username=username,
            email=email,
        )
        user.set_password(password)
        user.is_staff = True
        user.is_active = True
        user.is_superuser = True
        user.save(using=self._db)
        return user

    @staticmethod
    def get_client_ip(request):
        """リクエストのIPアドレスを取得"""
        return SecurityUtils.get_client_ip(request)

    @staticmethod
    def send_login_notification_async(user, ip_address):
        """ログイン通知メールを非同期で送信"""
        EmailService.send_login_notification_async(user, ip_address)

    @staticmethod
    def activate_user(user):
        """ユーザーアカウントを有効化"""
        user.is_active = True
        user.save()
        return user

    def change_user_email(self, user, new_email):
        """ユーザーのメールアドレスを変更し、古いアドレスに知らせる"""
        self.delete_unconfirmed(new_email)
        old_email = user.email
        user.email = new_email
        user.save()
        EmailService.send_email_changed_notice(old_email, new_email)
        return user

    def create_inactive_user_with_confirmation(self, form, request):
        """非アクティブユーザーを作成して確認メールを送信"""
        # 同じアドレスの未確認の登録は置き換える。持ち主が後から登録し直せるようにするため
        self.delete_unconfirmed(form.cleaned_data["email"])
        user = form.save(commit=False)
        user.is_active = False
        form.save()

        # トークン生成とメール送信
        confirmation_link = SecurityUtils.generate_confirmation_tokens(
            user, request, "users:signup_confirm"
        )
        EmailService.send_signup_confirmation_email(user, confirmation_link)

        return user

    @staticmethod
    def send_email_change_confirmation(user, new_email, request):
        """メールアドレス変更確認メールを送信"""
        confirmation_link = SecurityUtils.generate_confirmation_tokens(
            user, request, "users:email_change_confirm", new_email
        )
        EmailService.send_email_change_confirmation_email(user, new_email, confirmation_link)

    def is_email_registered(self, email):
        """そのメールアドレスのアカウントがあるか。メール未確認のアカウントは数えない"""
        return self.filter(email=email).exclude(is_active=False, last_login__isnull=True).exists()

    def delete_unconfirmed(self, email):
        """メール未確認のアカウントを削除して、そのアドレスを空ける"""
        self.filter(email=email, is_active=False, last_login__isnull=True).delete()

    @staticmethod
    def send_already_registered_notice(email):
        """登録済みのアドレスが指定されたことを、そのアドレス宛に知らせる"""
        EmailService.send_already_registered_email(email)

    @staticmethod
    def send_email_change_requested_notice(user, new_email):
        """変更の申請があったことを、現在のアドレスに知らせる"""
        EmailService.send_email_change_requested_notice(user.email, new_email)

    @staticmethod
    def change_user_password(user, new_password, request=None):
        """ユーザーのパスワードを変更し、ログアウト処理を行う"""
        user.set_password(new_password)
        user.save()

        # パスワードが変更されたら、セキュリティのためログアウトする
        logout(request)

        return user

class User(AbstractBaseUser, PermissionsMixin):
    username = models.CharField(max_length=255)
    email = models.EmailField(max_length=255, unique=True)
    is_active = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    class Meta:
        db_table = "User"   # テーブル名

    def __str__(self):
        return self.email

    @property
    def preset_limit_value(self):
        """プリセット枠の上限を返す"""
        return AppConstants.PRESET_LIMIT

    @property
    def share_limit_value(self):
        """共有枠の上限を返す"""
        return AppConstants.SHARE_LIMIT
