import ipaddress
import json

from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import default_token_generator, PasswordResetTokenGenerator
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.cache import cache


class EmailChangeTokenGenerator(PasswordResetTokenGenerator):
    """
    メールアドレス変更専用のトークン生成器

    変更先アドレスをハッシュに含めて差し替えを防ぎ、
    key_saltを分けてパスワード再設定などに流用できないようにする
    """
    key_salt = 'Co_fitting.utils.security_utils.EmailChangeTokenGenerator'

    def __init__(self, new_email):
        super().__init__()
        self.new_email = new_email

    def _make_hash_value(self, user, timestamp):
        # 区切りなしで連結すると、別の組み合わせが同じ値になるため、JSONにする
        return json.dumps([super()._make_hash_value(user, timestamp), self.new_email])


class SecurityUtils:
    """セキュリティ関連のユーティリティクラス"""

    @staticmethod
    def is_within_rate_limit(key, limit, seconds):
        """
        回数を1つ数え、期間内の上限以下ならTrueを返す

        カウンターはプロセス内のキャッシュに置くため、再起動すると消える
        """
        cache.add(key, 0, seconds)
        return cache.incr(key) <= limit

    @staticmethod
    def get_client_ip(request):
        """
        リクエストのIPアドレスを取得

        X-Forwarded-Forは、前段のプロキシ（Cloud Run）が末尾に足した値だけを使う。
        それより前の値は、クライアントが自由に書けるため
        """
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            return request.META.get("REMOTE_ADDR")

    @staticmethod
    def generate_confirmation_tokens(user, request, url_name, email=None):
        """確認用のトークンを生成"""
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        generator = EmailChangeTokenGenerator(email) if email else default_token_generator
        token = generator.make_token(user)

        # メールアドレスを決定（指定されていない場合はユーザーのメールアドレス）
        target_email = email or user.email
        encoded_email = urlsafe_base64_encode(force_bytes(target_email))

        # 確認URLを生成
        confirmation_url = reverse(url_name, kwargs={
            'uidb64': uid,
            'token': token,
            'email': encoded_email
        })

        return request.build_absolute_uri(confirmation_url)

    @staticmethod
    def verify_confirmation_tokens(uidb64, token, email=None):
        """確認用のトークンを検証"""
        User = get_user_model()

        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return (None, None) if email else None

        if email:
            # メールアドレス変更用の場合
            try:
                decoded_email = force_str(urlsafe_base64_decode(email))
            except (TypeError, ValueError, OverflowError):
                return None, None
            if not EmailChangeTokenGenerator(decoded_email).check_token(user, token):
                return None, None
            return user, decoded_email

        # サインアップ用の場合
        if not default_token_generator.check_token(user, token):
            return None
        return user
