from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from .forms import LoginForm, SignUpForm, SignUpConfirmForm, EmailChangeForm, PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.urls import reverse, reverse_lazy
from django.conf import settings
from .models import User
from Co_fitting.utils.security_utils import SecurityUtils
from Co_fitting.utils.response_helper import ResponseHelper
from Co_fitting.utils.constants import AppConstants


def signup_request(request):
    """サインアップリクエスト（確認メール送信）"""
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            # 使用済みかどうかで応答を変えない
            email = form.cleaned_data["email"]
            if User.objects.is_email_registered(email):
                User.objects.send_already_registered_notice(email)
            else:
                User.objects.create_inactive_user_with_confirmation(form, request)
            messages.success(request, "確認メールを送信しました。登録メールアドレスの受信ボックスを確認してください。メールが届かない場合は、迷惑メールフォルダを確認してみてください。")
            return redirect("mypage")
    else:
        form = SignUpForm()

    return render(request, "users/signup_request.html", {"form": form})


def signup_confirm(request, uidb64, token, email):
    """サインアップの確認（リンク先でパスワードを入力して有効化）"""
    user = SecurityUtils.verify_confirmation_tokens(uidb64, token)

    if user is not None and user.is_active:
        messages.info(request, "アカウントは既に有効化されています。通常通りログインしてください。")
        return redirect("mypage")

    # 一度でもログインしたアカウントは、登録の確認では有効化しない
    if user is None or user.last_login is not None:
        messages.error(request, "無効なリンクです。")
        return redirect("users:signup_request")

    # リンクを開くだけでは有効化しない（メールソフトの自動アクセスや、他人が設定したパスワードでの有効化を防ぐ）
    if request.method == "POST":
        form = SignUpConfirmForm(user, request.POST)
        if form.is_valid():
            User.objects.activate_user(user)
            login(request, user)
            messages.success(request, "ユーザー登録が完了しました。")
            # GA4イベント用のパラメータを追加
            return redirect(reverse('mypage') + '?signup_success=true')
    else:
        form = SignUpConfirmForm(user)

    return render(request, "users/signup_confirm.html", {"form": form})


class CustomLoginView(LoginView):
    authentication_form = LoginForm

    # エラーメッセージの出し方を少し変更
    # 「このメールアドレスは使用済みです」だと、攻撃者からメールが使用可能であることが一目で分かりやすいので避けたい
    def form_invalid(self, form):
        # reCAPTCHAエラーの場合は認証エラーメッセージを出さない
        if 'captcha' not in form.errors:
            messages.error(self.request, "メールアドレスまたはパスワードが正しくありません。")
        return super().form_invalid(form)

    def form_valid(self, form):
        """認証成功時にIPアドレスも含めたログイン通知メールを送信"""
        super().form_valid(form)  # 元クラスの既存form_validメソッドを実行
        user = self.request.user

        ip_address = User.objects.get_client_ip(self.request)
        User.objects.send_login_notification_async(user, ip_address)

        # GA4イベント用のパラメータを追加してリダイレクト
        next_url = self.get_success_url()
        separator = '&' if '?' in next_url else '?'
        return redirect(f"{next_url}{separator}login_success=true")


@login_required
def email_change_request(request):
    """メールアドレス変更リクエスト（確認メール送信）"""
    if request.method == "POST":
        form = EmailChangeForm(request.user, request.POST)
        if form.is_valid():
            new_email = form.cleaned_data["email"]
            user = request.user

            keys = (f"email_change:user:{user.pk}", f"email_change:to:{new_email.lower()}")
            if not all(SecurityUtils.is_within_rate_limit(
                    key, AppConstants.EMAIL_CHANGE_LIMIT, AppConstants.EMAIL_CHANGE_LIMIT_SECONDS)
                    for key in keys):
                # mypage.jsは'error'の値をそのまま表示するため、そこに文章を入れる
                message = "確認メールの送信回数が上限に達しました。時間をおいてから試してください。"
                return ResponseHelper.create_error_response(message, message, status_code=429)

            # 使用済みかどうかで応答を変えない
            if User.objects.is_email_registered(new_email):
                User.objects.send_already_registered_notice(new_email)
            else:
                User.objects.send_email_change_confirmation(user, new_email, request)
            User.objects.send_email_change_requested_notice(user, new_email)

            messages.success(request, "確認メールを送信しました。新しいメールアドレスの受信ボックスを確認してください。")
            return redirect("mypage")
        else:
            return ResponseHelper.create_form_error_response(form.errors)
    else:
        return redirect("mypage")


@login_required
def email_change_confirm(request, uidb64, token, email):
    """メールアドレス変更の確認（リンクをクリック）"""
    user, decoded_email = SecurityUtils.verify_confirmation_tokens(uidb64, token, email)

    # 申請した本人がログインしていて、変更先が未使用の場合だけ変更する
    can_change_email = (
        user == request.user
        and decoded_email is not None
        and not User.objects.is_email_registered(decoded_email)
    )
    if can_change_email:
        User.objects.change_user_email(user, decoded_email)
        messages.success(request, "メールアドレスを変更しました。")
        return redirect("mypage")

    messages.error(request, "無効なリンクです。")
    return redirect("mypage")


@login_required
def password_change_api(request):
    """パスワード変更API（モーダル用）"""
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            new_password = form.cleaned_data['new_password1']
            User.objects.change_user_password(request.user, new_password, request)
            return ResponseHelper.create_success_response(
                'パスワードを変更しました。セキュリティのため、ログアウトされました。新しいパスワードでログインしてください。',
                {'redirect_url': settings.LOGIN_URL}
            )
        else:
            return ResponseHelper.create_form_error_response(form.errors)

    return ResponseHelper.create_error_response('invalid_request', '無効なリクエストです。')


def password_reset_done_redirect(request):
    """パスワードリセット送信完了時にマイページにリダイレクトしてモーダル表示"""
    return redirect(reverse('mypage') + '?password_reset_sent=true')


def password_reset_complete_redirect(request):
    """パスワードリセット完了時にマイページにリダイレクトしてモーダル表示"""
    return redirect(reverse('mypage') + '?password_reset_success=true')


@login_required
def account_delete(request):
    if request.method == 'POST':
        user = request.user
        user.delete()
        logout(request)
        return redirect(reverse_lazy('home'))
    else:
        return ResponseHelper.create_error_response('invalid_request', '無効なリクエストです。')
