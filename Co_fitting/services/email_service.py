import threading

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone


class EmailService:
    """メール送信のサービスクラス"""

    @staticmethod
    def send_signup_confirmation_email(user, confirmation_link):
        """サインアップ確認メールを送信"""
        subject = "アカウント登録の確認"
        message = (
            f"{user.username} さん\n\n"
            "Co-fittingのアカウント登録ありがとうございます。\n\n"
            "以下のリンクを開き、登録時のパスワードを入力してアカウントを有効化してください：\n\n"
            f"{confirmation_link}\n\n"
            "このリンクは一度しか使用できませんのでご注意ください。\n"
            "登録した心当たりがない場合は、このメールを無視してください。"
        )
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email])

    @staticmethod
    def send_login_notification_email(user, ip_address):
        """ログイン通知メールを送信"""
        subject = "ログイン通知"
        message = (
            f"{user.username} さん\n\n"
            "Co-fittingにて、あなたのアカウントでログインがありました。\n"
            f"日時: {timezone.localtime()}\n"
            f"IPアドレス: {ip_address}\n\n"
            "もしこのログインに心当たりがない場合は、至急パスワードを変更してください。"
        )
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [user.email])

    @staticmethod
    def send_login_notification_async(user, ip_address):
        """ログイン通知メールを非同期で送信"""
        threading.Thread(target=EmailService.send_login_notification_email, args=(user, ip_address)).start()

    @staticmethod
    def send_email_change_confirmation_email(user, new_email, confirmation_link):
        """メールアドレス変更確認メールを送信"""
        subject = "メールアドレス変更の確認"
        message = (
            f"{user.username} さん\n\n"
            "メールアドレスの変更申請を受け付けました。\n\n"
            f"新しいメールアドレス: {new_email}\n\n"
            "以下のリンクをクリックして変更を確定してください：\n\n"
            f"{confirmation_link}\n\n"
            "このリンクは一度しか使用できませんのでご注意ください。"
        )
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [new_email])

    @staticmethod
    def send_already_registered_email(email):
        """登録済みのアドレスで登録や変更が申請されたことを知らせる"""
        subject = "このメールアドレスは登録済みです"
        message = (
            "Co-fittingで、このメールアドレスを使う申請がありました。\n\n"
            "このアドレスはすでに登録されているため、何も変更していません。\n"
            "ご本人の場合は、ログインするか、パスワード再設定をご利用ください。\n\n"
            "心当たりがない場合は、このメールを無視してください。"
        )
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [email])

    @staticmethod
    def send_email_change_requested_notice(current_email, new_email):
        """メールアドレス変更の申請を、現在のアドレスに知らせる"""
        subject = "メールアドレス変更の申請がありました"
        message = (
            "Co-fittingで、メールアドレスの変更が申請されました。\n\n"
            f"変更先: {new_email}\n\n"
            "心当たりがない場合は、至急パスワードを変更してください。パスワードを変更すると、この申請は無効になります。"
        )
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [current_email])

    @staticmethod
    def send_email_changed_notice(old_email, new_email):
        """メールアドレスが変更されたことを、古いアドレスに知らせる"""
        subject = "メールアドレスが変更されました"
        message = (
            "Co-fittingのアカウントのメールアドレスが変更されました。\n\n"
            f"変更先: {new_email}\n\n"
            "心当たりがない場合は、このメールに返信してお知らせください。"
        )
        send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [old_email])
