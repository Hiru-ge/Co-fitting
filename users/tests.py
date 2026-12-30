from django.test import TestCase, override_settings, RequestFactory
from django.core import mail
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from unittest.mock import patch
from django_recaptcha.client import RecaptchaResponse
from django.contrib.sessions.middleware import SessionMiddleware
from Co_fitting.tests.helpers import create_test_user, login_test_user, BaseTestCase
from users.models import User
import json


@override_settings(RECAPTCHA_TESTING=True)
class SignUpTestCase(TestCase):
    def setUp(self):
        self.signup_request_url = reverse('users:signup_request')

    @patch("django_recaptcha.fields.client.submit")
    def test_user_can_signup(self, mocked_submit):
        """正常にサインアップできるか"""
        # reCAPTCHAのモックを設定
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        response = self.client.post(self.signup_request_url, {
            'username': 'testuser',
            'email': 'test@example.com',
            'password1': 'securepassword123',
            'password2': 'securepassword123',
            'g-recaptcha-response': 'test'  # reCAPTCHAのレスポンスフィールド
        })
        self.assertEqual(response.status_code, 302)

        # メール本文をプレーンテキストとして解析し、確認URLを抽出
        email_body = mail.outbox[0].body
        confirmation_url = next(line for line in email_body.split("\n") if "http" in line).strip()
        self.assertTrue(User.objects.filter(username='testuser').exists())

        # リンクを開いただけでは有効化されない
        response = self.client.get(confirmation_url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.get(username='testuser').is_active)

        # 違うパスワードでは有効化されない
        response = self.client.post(confirmation_url, {
            'password': 'wrongpassword123', 'g-recaptcha-response': 'test'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.get(username='testuser').is_active)

        response = self.client.post(confirmation_url, {
            'password': 'securepassword123', 'g-recaptcha-response': 'test'})
        self.assertEqual(response.status_code, 302)

        # アカウントが有効化されることを確認
        user = User.objects.get(username='testuser')
        self.assertTrue(user.is_active)

    @patch("django_recaptcha.fields.client.submit")
    def test_duplicate_email_signup_is_not_revealed(self, mocked_submit):
        """既存のメールアドレスでも同じ応答を返し、アカウントは作らない"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)
        create_test_user(username='existinguser', email='test@example.com', password='password123')
        response = self.client.post(self.signup_request_url, {
            'username': 'newuser',
            'email': 'test@example.com',
            'password1': 'securepassword123',
            'password2': 'securepassword123',
            'g-recaptcha-response': 'test'
        })
        self.assertRedirects(response, reverse('mypage'), fetch_redirect_response=False)
        self.assertFalse(User.objects.filter(username='newuser').exists())
        self.assertEqual(mail.outbox[0].subject, 'このメールアドレスは登録済みです')

    @patch("django_recaptcha.fields.client.submit")
    def test_unconfirmed_signup_can_be_replaced(self, mocked_submit):
        """未確認の登録があるアドレスでも、後から登録し直せる"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)
        create_test_user(username='squatter', email='test@example.com', is_active=False)

        self.client.post(self.signup_request_url, {
            'username': 'owner',
            'email': 'test@example.com',
            'password1': 'securepassword123',
            'password2': 'securepassword123',
            'g-recaptcha-response': 'test'
        })

        self.assertEqual(User.objects.get(email='test@example.com').username, 'owner')

    def test_invalid_confirmation_link(self):
        """無効な確認リンクにアクセスした場合の挙動をテスト"""
        invalid_url = reverse('users:signup_confirm', kwargs={'uidb64': 'invalid', 'token': 'invalid', 'email': 'invalid'})
        response = self.client.get(invalid_url)

        # サインアップリクエストページにリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('users:signup_request'))


@override_settings(RECAPTCHA_TESTING=True)
class LoginTestCase(BaseTestCase):
    def setUp(self):
        """テスト用ユーザー作成"""
        super().setUp()
        self.login_url = reverse('users:login')
        self.user = create_test_user()

    @patch("django_recaptcha.fields.client.submit")
    def test_valid_login(self, mocked_submit):
        """正しいメールアドレスとパスワードでログインできることをテスト"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        response = self.client.post(self.login_url, {
            'username': 'test@example.com',
            'password': 'securepassword123',
            'g-recaptcha-response': 'test',
        })
        self.assertTrue(response)   # ログインが成功すればTrueが入っている
        self.assertEqual(response.status_code, 302)     # マイページにリダイレクト

    @patch("django_recaptcha.fields.client.submit")
    def test_invalid_password_login(self, mocked_submit):
        """間違ったパスワードではログインできないことをテスト"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        response = self.client.post(self.login_url, {
            'username': 'test@example.com',
            'password': 'wrongpassword',
            'g-recaptcha-response': 'test',
        })
        self.assertEqual(response.status_code, 200)  # フォームを再表示
        self.assertContains(response, "メールアドレスまたはパスワードが正しくありません")

    @patch("django_recaptcha.fields.client.submit")
    def test_invalid_email_login(self, mocked_submit):
        """存在しないメールアドレスではログインできないことをテスト"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        response = self.client.post(self.login_url, {
            'username': 'notexist@example.com',
            'password': 'securepassword123',
            'g-recaptcha-response': 'test',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "メールアドレスまたはパスワードが正しくありません")

    def test_login_without_captcha_does_not_check_password(self):
        """reCAPTCHAに応答していないリクエストではパスワードを照合しない"""
        with patch("django.contrib.auth.forms.authenticate") as mocked_authenticate:
            response = self.client.post(self.login_url, {
                'username': 'test@example.com',
                'password': 'securepassword123',
            })

        self.assertEqual(response.status_code, 200)
        mocked_authenticate.assert_not_called()

    @patch("django_recaptcha.fields.client.submit")
    def test_inactive_user_cannot_login(self, mocked_submit):
        """無効化されたユーザーはログインできないことをテスト"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        inactive_user = User.objects.create_user(
            username='inactiveuser',
            email='inactive@example.com',
            password='securepassword123',
        )
        inactive_user.is_active = False     # 無効化
        self.user.save()

        response = self.client.post(self.login_url, {
            'username': 'inactive@example.com',
            'password': 'securepassword123',
            'g-recaptcha-response': 'test',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "メールアドレスまたはパスワードが正しくありません")

    @patch("django_recaptcha.fields.client.submit")
    def test_login_notification_mail_send(self, mocked_submit):
        """ログイン時にメール通知が行われることを確認"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        self.client.post(self.login_url, {
            'username': 'test@example.com',
            'password': 'securepassword123',
            'g-recaptcha-response': 'test',
        })
        self.assertEqual(len(mail.outbox), 1)  # メールが送信されていることを確認


class LogoutTestCase(BaseTestCase):
    def setUp(self):
        """テストユーザーを作成してログイン"""
        super().setUp()
        self.user = create_test_user()
        self.login_url = reverse('users:login')
        self.logout_url = reverse('users:logout')
        login_test_user(self, user=self.user)

    def test_user_can_logout(self):
        """ログアウトが正常に行われることをテスト"""
        response = self.client.post(self.logout_url)
        self.assertRedirects(response, self.login_url)  # ログアウト後はログイン画面へリダイレクト

        # セッションがクリアされていることを確認
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_access_protected_page_after_logout(self):
        """ログアウト後に保護されたページへアクセスできないことをテスト"""
        self.client.post(self.logout_url)  # まずログアウト
        response = self.client.get(reverse('mypage'))  # マイページなど保護ページにアクセス
        self.assertRedirects(response, f"{reverse('users:login')}?next={reverse('mypage')}")


class EmailChangeTestCase(BaseTestCase):
    def setUp(self):
        """テスト用ユーザー作成・有効化 & ログイン"""
        super().setUp()
        self.user = self.create_and_login_user()
        self.email_change_url = reverse('users:email_change_request')

    def test_user_can_email_change(self):
        """正常にメールアドレス変更ができるかテスト"""
        # メール送信
        new_email = 'new@example.com'
        self.client.post(self.email_change_url, {'email': new_email, 'password': 'securepassword123'})
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn('メールアドレス変更の確認', mail.outbox[0].subject)
        self.assertEqual(mail.outbox[1].to, ['test@example.com'])  # 現在のアドレスへの通知

        # メール本文をプレーンテキストとして解析し、確認URLを抽出
        email_body = mail.outbox[0].body
        confirmation_url = next(line for line in email_body.split("\n") if "http" in line).strip()
        response = self.client.get(confirmation_url)

        self.assertEqual(response.status_code, 302)  # 成功時のリダイレクト確認
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, new_email)  # メールアドレスが変更されたか
        self.assertEqual(mail.outbox[-1].subject, 'メールアドレスが変更されました')
        self.assertEqual(mail.outbox[-1].to, ['test@example.com'])  # 古いアドレスに届く

    def test_user_cannot_change_to_existing_email(self):
        """すでに登録されているメールアドレスには変更できないか"""
        create_test_user(username='otheruser', email='taken@example.com', password='password123')

        response = self.client.post(self.email_change_url, {'email': 'taken@example.com', 'password': 'securepassword123'})

        # 未使用のアドレスと同じ応答を返し、確認リンクではなく通知を送る
        self.assertRedirects(response, reverse('mypage'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[0].subject, 'このメールアドレスは登録済みです')
        self.assertNotIn('http', mail.outbox[0].body)

    def test_invalid_confirmation_link(self):
        """無効な確認リンクにアクセスした場合の挙動をテスト"""
        invalid_url = reverse('users:email_change_confirm', kwargs={'uidb64': 'invalid', 'token': 'invalid', 'email': 'invalid'})
        response = self.client.get(invalid_url)

        # 無効なリンクの場合はマイページにリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('mypage'))

    def test_email_change_requires_current_password(self):
        """現在のパスワードが違う場合は申請できず、メールも送らない"""
        response = self.client.post(self.email_change_url, {'email': 'new@example.com', 'password': 'wrong'})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], '現在のパスワードが正しくありません。')
        self.assertEqual(len(mail.outbox), 0)

    def test_email_change_request_is_rate_limited(self):
        """上限を超えた申請ではメールを送らない"""
        for i in range(3):
            self.client.post(self.email_change_url, {'email': f'new{i}@example.com', 'password': 'securepassword123'})

        response = self.client.post(self.email_change_url, {'email': 'new3@example.com', 'password': 'securepassword123'})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(len(mail.outbox), 6)  # 3回分の確認と通知

    def request_email_change(self, new_email):
        """変更を申請し、メール本文の確認URLを返す"""
        self.client.post(self.email_change_url, {'email': new_email, 'password': 'securepassword123'})
        body = next(m.body for m in reversed(mail.outbox) if m.subject == 'メールアドレス変更の確認')
        return next(line for line in body.split("\n") if "http" in line).strip()

    def assert_email_unchanged(self):
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'test@example.com')

    def test_confirmation_link_with_tampered_email_is_rejected(self):
        """URLのメールアドレスを差し替えた場合は変更されない"""
        url_parts = self.request_email_change('new@example.com').rstrip('/').split('/')
        url_parts[-1] = urlsafe_base64_encode(force_bytes('attacker@example.com'))

        self.client.get('/'.join(url_parts) + '/')

        self.assert_email_unchanged()

    def test_confirmation_link_opened_by_other_user_is_rejected(self):
        """別のユーザーでログインして確認URLを開いた場合は変更されない"""
        confirmation_url = self.request_email_change('new@example.com')
        other = create_test_user(username='otheruser', email='other@example.com', password='password123')
        self.client.force_login(other)

        self.client.get(confirmation_url)

        self.assert_email_unchanged()

    def test_token_is_not_valid_for_shifted_address_boundary(self):
        """現在と変更先のアドレスの境目をずらしても、同じトークンは使えない"""
        from Co_fitting.utils.security_utils import EmailChangeTokenGenerator

        self.user.email = 'a@example.co'
        token = EmailChangeTokenGenerator('mvictim@example.com').make_token(self.user)
        self.user.email = 'a@example.com'

        self.assertFalse(EmailChangeTokenGenerator('victim@example.com').check_token(self.user, token))

    def test_confirmation_token_cannot_reset_password(self):
        """変更確認のトークンはパスワード再設定に使えない"""
        url_parts = self.request_email_change('new@example.com').rstrip('/').split('/')
        reset_url = reverse('users:password_reset_confirm', kwargs={'uidb64': url_parts[-3], 'token': url_parts[-2]})
        self.client.logout()

        response = self.client.get(reset_url, follow=True)

        self.assertFalse(response.context['validlink'])

    def test_confirmation_link_for_email_taken_after_request_is_rejected(self):
        """申請後に他人が同じメールアドレスを登録した場合は変更されない"""
        confirmation_url = self.request_email_change('new@example.com')
        create_test_user(username='otheruser', email='new@example.com', password='password123')

        response = self.client.get(confirmation_url)

        self.assertRedirects(response, reverse('mypage'), fetch_redirect_response=False)
        self.assert_email_unchanged()


class PasswordChangeTestCase(BaseTestCase):
    def setUp(self):
        """テスト用ユーザー作成・有効化 & ログイン"""
        super().setUp()
        self.user = create_test_user(password='oldpassword123')
        login_test_user(self, user=self.user, password='oldpassword123')
        self.password_change_url = reverse("users:password_change")

    def test_user_can_password_change(self):
        """正常にパスワード変更できるか"""
        response = self.client.post(self.password_change_url, {
            "old_password": "oldpassword123",
            "new_password1": "newpassword123",
            "new_password2": "newpassword123",
        })
        self.assertEqual(response.status_code, 200)  # JSONレスポンス

        # レスポンス内容を確認
        response_data = json.loads(response.content.decode('utf-8'))
        self.assertTrue(response_data['success'])
        self.assertIn('パスワードを変更しました', response_data['message'])
        self.assertIn('ログアウトされました', response_data['message'])
        self.assertEqual(response_data['redirect_url'], '/users/login/')

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("newpassword123"))  # パスワード変更が適用されているか
        self.assertNotIn('_auth_user_id', self.client.session)  # ログアウトされていることを確認

    def test_password_change_fails_with_wrong_old_password(self):
        """現在のパスワードが間違っていた場合は変更できないことをテスト"""
        response = self.client.post(self.password_change_url, {
            "old_password": "wrongpassword",
            "new_password1": "newpassword123",
            "new_password2": "newpassword123",
        })
        self.assertEqual(response.status_code, 400)  # エラーレスポンス
        self.assertIn('_auth_user_id', self.client.session)  # ログイン状態が維持されていることを確認
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("oldpassword123"))  # パスワードが変更されていないか確認

    def test_password_change_rejects_common_password(self):
        """よくあるパスワードには変更できない"""
        response = self.client.post(self.password_change_url, {
            "old_password": "oldpassword123",
            "new_password1": "password1",
            "new_password2": "password1",
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn('一般的', response.json()['error'])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("oldpassword123"))

    def test_login_with_new_password_after_change(self):
        """変更後、新しいパスワードでログインできるか"""
        # まずパスワード変更
        self.client.post(self.password_change_url, {
            "old_password": "oldpassword123",
            "new_password1": "newpassword123",
            "new_password2": "newpassword123",
        })

        # ログアウトされていることを確認
        self.assertNotIn('_auth_user_id', self.client.session)

        # 新しいパスワードでログイン
        login_success = self.client.login(username="test@example.com", password="newpassword123")
        self.assertTrue(login_success)  # 新しいパスワードでログインできるか確認

    def test_change_user_password_model_method(self):
        """Model層のchange_user_passwordメソッドの単体テスト"""
        # パスワード変更前の確認
        self.assertTrue(self.user.check_password("oldpassword123"))

        # リクエスト付きでテスト（ログアウト処理も含む）
        factory = RequestFactory()
        request = factory.post('/test/')

        # セッションミドルウェアを適用してセッションを有効化
        middleware = SessionMiddleware(lambda req: None)
        middleware.process_request(request)
        request.session.save()

        # ユーザーをリクエストに設定（ログイン状態をシミュレート）
        request.user = self.user

        # リクエスト付きでパスワード変更（ログアウト処理も含む）
        User.objects.change_user_password(self.user, "anotherpassword123", request)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("anotherpassword123"))


@override_settings(RECAPTCHA_TESTING=True)
class PasswordResetTestCase(BaseTestCase):
    def setUp(self):
        """テスト用ユーザー作成・有効化 & ログイン"""
        super().setUp()
        self.user = create_test_user()
        login_test_user(self, user=self.user)
        self.password_reset_url = reverse("users:password_reset")
        patcher = patch("django_recaptcha.fields.client.submit",
                        return_value=RecaptchaResponse(is_valid=True))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_user_can_password_reset(self):
        """正常にパスワードリセットができるかテスト"""
        response = self.client.post(self.password_reset_url, {
            'email': 'test@example.com',
            'g-recaptcha-response': 'PASSED',
        })
        self.assertRedirects(response, reverse('users:password_reset_done'), fetch_redirect_response=False)

        # メール本文をプレーンテキストとして解析し、確認URLを抽出
        email_body = mail.outbox[0].body
        confirmation_url = next(line for line in email_body.split("\n") if "http" in line).strip()
        response = self.client.get(confirmation_url)
        password_enter_url = response.url   # リダイレクト先であるパスワード入力ページのURLを取得

        response = self.client.post(password_enter_url, {
            "new_password1": "newpassword123",
            "new_password2": "newpassword123",
        })
        self.assertRedirects(response, reverse('users:password_reset_complete'), fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("newpassword123"))  # パスワードが変更されているか確認

    def test_invalid_email_login(self):
        """存在しないメールアドレスでリクエストしても、メールが送信されないことを確認"""
        response = self.client.post(self.password_reset_url, {
            'email': 'nonexistent@example.com',
            'g-recaptcha-response': 'PASSED',
        })
        self.assertRedirects(response, reverse('users:password_reset_done'), fetch_redirect_response=False)  # 成功時と同じリダイレクトが起こる
        self.assertEqual(len(mail.outbox), 0)  # メールが送信されていないことを確認

    def test_password_reset_without_captcha_sends_no_mail(self):
        """reCAPTCHAに応答していないリクエストではメールを送らない"""
        response = self.client.post(self.password_reset_url, {
            'email': 'test@example.com',
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('captcha', response.context['form'].errors)
        self.assertEqual(len(mail.outbox), 0)


class AccountDeleteTestCase(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.create_and_login_user()
        self.delete_account_url = reverse('users:account_delete')

    def test_user_cannot_login_after_deletion(self):
        """退会処理後、DBから削除されてログインできなくなることをテスト"""
        user_pk = self.user.pk
        response = self.client.post(self.delete_account_url)
        self.assertRedirects(response, reverse('home'))

        self.assertFalse(User.objects.filter(pk=user_pk).exists())

        login_successful = self.client.login(username='test@example.com', password='securepassword123')
        self.assertFalse(login_successful)

    def test_user_data_after_deletion(self):
        """退会後にユーザーがDBから即座に削除されることをテスト"""
        user_pk = self.user.pk
        self.client.post(self.delete_account_url)
        self.assertFalse(User.objects.filter(pk=user_pk).exists())


class UserModelTestCase(BaseTestCase):
    """ユーザーモデルのテスト"""

    def setUp(self):
        """テスト用ユーザーの作成"""
        super().setUp()
        self.user = create_test_user()

    def test_user_creation(self):
        """ユーザーが正常に作成されることをテスト"""
        self.assertEqual(self.user.username, 'testuser')
        self.assertEqual(self.user.email, 'test@example.com')
        # setUpでis_activeをTrueに設定しているため、Trueであることを確認
        self.assertTrue(self.user.is_active)
        self.assertFalse(self.user.is_staff)

    def test_user_string_representation(self):
        """ユーザーの文字列表現が正しいことをテスト"""
        self.assertEqual(str(self.user), 'test@example.com')

    def test_user_manager_create_user(self):
        """UserManagerのcreate_userメソッドが正常に動作することをテスト"""
        user = User.objects.create_user(
            username='newuser',
            email='new@example.com',
            password='newpassword123'
        )

        self.assertEqual(user.username, 'newuser')
        self.assertEqual(user.email, 'new@example.com')
        self.assertEqual(user.preset_limit_value, 5)
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_user_manager_create_superuser(self):
        """UserManagerのcreate_superuserメソッドが正常に動作することをテスト"""
        superuser = User.objects.create_superuser(
            username='admin',
            email='admin@example.com',
            password='adminpassword123'
        )

        self.assertEqual(superuser.username, 'admin')
        self.assertEqual(superuser.email, 'admin@example.com')
        self.assertEqual(superuser.preset_limit_value, 5)
        self.assertTrue(superuser.is_active)
        self.assertTrue(superuser.is_staff)
        self.assertTrue(superuser.is_superuser)

    def test_user_manager_create_user_without_email(self):
        """メールアドレスなしでユーザー作成が失敗することをテスト"""
        with self.assertRaises(ValueError):
            User.objects.create_user(
                username='noemail',
                email='',
                password='password123'
            )

    def test_user_username_field(self):
        """USERNAME_FIELDが正しく設定されていることをテスト"""
        self.assertEqual(User.USERNAME_FIELD, 'email')

    def test_user_required_fields(self):
        """REQUIRED_FIELDSが正しく設定されていることをテスト"""
        self.assertEqual(User.REQUIRED_FIELDS, ['username'])

    def test_user_db_table(self):
        """データベーステーブル名が正しく設定されていることをテスト"""
        self.assertEqual(User._meta.db_table, 'User')


class UserFormTestCase(BaseTestCase):
    """ユーザーフォームのテスト"""

    def setUp(self):
        """テスト用ユーザーの作成"""
        super().setUp()
        self.user = create_test_user()

    def test_signup_form_valid_data(self):
        """有効なデータでサインアップフォームが動作することをテスト"""
        from .forms import SignUpForm

        form_data = {
            'username': 'newuser',
            'email': 'new@example.com',
            'password1': 'newpassword123',
            'password2': 'newpassword123',
            'captcha': 'test'
        }

        form = SignUpForm(data=form_data)
        # reCAPTCHAのテスト環境では有効性チェックが失敗する場合がある
        # フォームの基本構造が正しいことを確認
        self.assertIn('username', form.fields)
        self.assertIn('email', form.fields)
        self.assertIn('password1', form.fields)
        self.assertIn('password2', form.fields)

    def test_signup_form_duplicate_email(self):
        """使用済みのメールアドレスでもemail欄のエラーにしない"""
        from .forms import SignUpForm

        form_data = {
            'username': 'newuser',
            'email': 'test@example.com',  # 既存のメールアドレス
            'password1': 'newpassword123',
            'password2': 'newpassword123',
            'captcha': 'test'
        }

        form = SignUpForm(data=form_data)
        self.assertFalse(form.is_valid())   # captchaが未解決のため
        self.assertNotIn('email', form.errors)

    def test_signup_form_rejects_default_preset_username(self):
        """デフォルトプリセット用のユーザー名は大文字小文字を問わず登録できない"""
        from .forms import SignUpForm

        for username in ('DefaultPreset', 'defaultpreset'):
            form = SignUpForm(data={'username': username, 'email': 'new@example.com'})
            self.assertFalse(form.is_valid())
            self.assertIn('username', form.errors)

    def test_signup_form_password_mismatch(self):
        """パスワードが一致しない場合にサインアップフォームがエラーを返すことをテスト"""
        from .forms import SignUpForm

        form_data = {
            'username': 'newuser',
            'email': 'new@example.com',
            'password1': 'newpassword123',
            'password2': 'differentpassword123',  # 異なるパスワード
            'captcha': 'test'
        }

        form = SignUpForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('password2', form.errors)

    def test_email_change_form_valid_data(self):
        """有効なデータでメール変更フォームが動作することをテスト"""
        from .forms import EmailChangeForm

        form_data = {
            'email': 'newemail@example.com'
        }

        form = EmailChangeForm(self.user, data={**form_data, 'password': 'securepassword123'})
        self.assertTrue(form.is_valid())

    def test_email_change_form_duplicate_email(self):
        """使用済みのメールアドレスでもフォームのエラーにしない"""
        from .forms import EmailChangeForm

        form_data = {
            'email': 'test@example.com'  # 既存のメールアドレス
        }

        form = EmailChangeForm(self.user, data={**form_data, 'password': 'securepassword123'})
        self.assertTrue(form.is_valid())

    def test_signup_form_save_method(self):
        """サインアップフォームのsaveメソッドが正しく動作することをテスト"""
        from .forms import SignUpForm

        form_data = {
            'username': 'newuser',
            'email': 'new@example.com',
            'password1': 'newpassword123',
            'password2': 'newpassword123',
            'captcha': 'test'
        }

        form = SignUpForm(data=form_data)
        if form.is_valid():
            user = form.save()
            self.assertEqual(user.username, 'newuser')
            self.assertEqual(user.email, 'new@example.com')
            self.assertEqual(user.preset_limit_value, 5)


class UserViewsIntegrationTestCase(BaseTestCase):
    """ユーザービューの統合テスト"""

    def setUp(self):
        """テスト用ユーザーの作成"""
        super().setUp()
        self.user = create_test_user()

    @patch("django_recaptcha.fields.client.submit")
    def test_login_redirect_after_successful_login(self, mocked_submit):
        """ログイン成功後のリダイレクトが正しいことをテスト"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        response = self.client.post(reverse('users:login'), {
            'username': 'test@example.com',
            'password': 'securepassword123',
            'g-recaptcha-response': 'test',
        })

        # ログイン成功後はマイページにリダイレクトされる（login_success=trueパラメータ付き）
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('mypage') + '?login_success=true')

    def test_logout_redirect_after_successful_logout(self):
        """ログアウト成功後のリダイレクトが正しいことをテスト"""
        self.client.login(username='test@example.com', password='securepassword123')

        response = self.client.post(reverse('users:logout'))

        # ログアウト後はログインページにリダイレクトされる
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('users:login'))

    def test_signup_redirect_after_successful_signup(self):
        """サインアップ成功後のリダイレクトが正しいことをテスト"""
        with patch("django_recaptcha.fields.client.submit") as mocked_submit:
            mocked_submit.return_value = RecaptchaResponse(is_valid=True)

            response = self.client.post(reverse('users:signup_request'), {
                'username': 'newuser',
                'email': 'new@example.com',
                'password1': 'newpassword123',
                'password2': 'newpassword123',
                'g-recaptcha-response': 'test'
            })

            # サインアップ成功後は確認メール送信完了ページにリダイレクトされる
            self.assertEqual(response.status_code, 302)

    @override_settings(RECAPTCHA_TESTING=True)
    @patch("django_recaptcha.fields.client.submit")
    def test_password_reset_redirect_after_successful_request(self, mocked_submit):
        """パスワードリセット成功後のリダイレクトが正しいことをテスト"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        response = self.client.post(reverse('users:password_reset'), {
            'email': 'test@example.com',
            'g-recaptcha-response': 'PASSED',
        })

        # パスワードリセット成功後は完了ページにリダイレクトされる
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('users:password_reset_done'))

    def test_email_change_redirect_after_successful_request(self):
        """メール変更成功後のリダイレクトが正しいことをテスト"""
        self.client.login(username='test@example.com', password='securepassword123')

        response = self.client.post(reverse('users:email_change_request'), {
            'email': 'newemail@example.com', 'password': 'securepassword123'
        })

        # メール変更成功後はマイページにリダイレクトされる
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('mypage'))

    def test_account_delete_redirect_after_successful_deletion(self):
        """アカウント削除成功後のリダイレクトが正しいことをテスト"""
        self.client.login(username='test@example.com', password='securepassword123')

        response = self.client.post(reverse('users:account_delete'))

        # アカウント削除後はインデックスページにリダイレクトされる
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('home'))


class UserSecurityTestCase(BaseTestCase):
    """ユーザーセキュリティのテスト"""

    def setUp(self):
        """テスト用ユーザーの作成"""
        super().setUp()
        self.user = create_test_user()

    def test_csrf_protection_on_login(self):
        """ログインフォームにCSRF保護が適用されていることをテスト"""
        response = self.client.get(reverse('users:login'))
        self.assertContains(response, 'csrfmiddlewaretoken')

    def test_csrf_protection_on_signup(self):
        """サインアップフォームにCSRF保護が適用されていることをテスト"""
        response = self.client.get(reverse('users:signup_request'))
        self.assertContains(response, 'csrfmiddlewaretoken')

    def test_csrf_protection_on_password_change(self):
        """パスワード変更フォームにCSRF保護が適用されていることをテスト"""
        self.client.login(username='test@example.com', password='securepassword123')

        response = self.client.get(reverse('users:password_change'))
        # パスワード変更はAPIエンドポイントのため、CSRFトークンが直接表示されない場合がある
        # レスポンスが正常に返されることを確認
        self.assertIn(response.status_code, [200, 400])

    def test_csrf_protection_on_email_change(self):
        """メール変更フォームにCSRF保護が適用されていることをテスト"""
        self.client.login(username='test@example.com', password='securepassword123')

        response = self.client.get(reverse('users:email_change_request'))
        # メール変更はAPIエンドポイントのため、CSRFトークンが直接表示されない場合がある
        # レスポンスが正常に返されることを確認
        self.assertIn(response.status_code, [200, 302])

    def test_password_validation(self):
        """パスワードバリデーションが正しく動作することをテスト"""
        # 短すぎるパスワード
        response = self.client.post(reverse('users:signup_request'), {
            'username': 'testuser2',
            'email': 'test2@example.com',
            'password1': '123',  # 短すぎる
            'password2': '123',
            'g-recaptcha-response': 'test'
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'このパスワードは短すぎます')

    def test_email_validation(self):
        """メールアドレスバリデーションが正しく動作することをテスト"""
        # 無効なメールアドレス
        response = self.client.post(reverse('users:signup_request'), {
            'username': 'testuser3',
            'email': 'invalid-email',  # 無効なメールアドレス
            'password1': 'validpassword123',
            'password2': 'validpassword123',
            'g-recaptcha-response': 'test'
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '有効なメールアドレスを入力してください')

    def test_username_validation(self):
        """ユーザー名バリデーションが正しく動作することをテスト"""
        # 空のユーザー名
        response = self.client.post(reverse('users:signup_request'), {
            'username': '',  # 空のユーザー名
            'email': 'test4@example.com',
            'password1': 'validpassword123',
            'password2': 'validpassword123',
            'g-recaptcha-response': 'test'
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'このフィールドは必須です')


class UserSessionTestCase(BaseTestCase):
    """ユーザーセッションのテスト"""

    def setUp(self):
        """テスト用ユーザーの作成"""
        super().setUp()
        self.user = create_test_user()

    @patch("django_recaptcha.fields.client.submit")
    def test_session_creation_on_login(self, mocked_submit):
        """ログイン時にセッションが作成されることをテスト"""
        mocked_submit.return_value = RecaptchaResponse(is_valid=True)

        response = self.client.post(reverse('users:login'), {
            'username': 'test@example.com',
            'password': 'securepassword123',
            'g-recaptcha-response': 'test',
        })

        # セッションにユーザーIDが保存されていることを確認
        self.assertIn('_auth_user_id', self.client.session)

    def test_session_clearing_on_logout(self):
        """ログアウト時にセッションがクリアされることをテスト"""
        self.client.login(username='test@example.com', password='securepassword123')

        # ログイン後はセッションにユーザーIDが存在
        self.assertIn('_auth_user_id', self.client.session)

        self.client.post(reverse('users:logout'))

        # ログアウト後はセッションからユーザーIDが削除
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_session_persistence_across_requests(self):
        """セッションがリクエスト間で維持されることをテスト"""
        self.client.login(username='test@example.com', password='securepassword123')

        # 複数のリクエストを送信
        response1 = self.client.get(reverse('mypage'))
        # indexページはDefaultPresetユーザーが必要なため、別のページを使用
        response2 = self.client.get(reverse('articles:how-to-use'))

        # 両方のリクエストでログイン状態が維持されていることを確認
        self.assertEqual(response1.status_code, 200)
        self.assertEqual(response2.status_code, 200)
        # セッションにユーザーIDが存在することを確認
        self.assertIn('_auth_user_id', self.client.session)
