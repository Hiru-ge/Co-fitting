from django.test import SimpleTestCase

from Co_fitting.utils.database_ssl import database_ssl_options


class DatabaseSslOptionsTests(SimpleTestCase):
    def test_remote_host_requires_certificate_verification(self):
        """外部ホストには、指定が弱くても証明書の検証を必須にする"""
        for mode in ('', 'PREFERRED', 'REQUIRED'):
            options = database_ssl_options('db.example.com', mode, '/path/ca.pem')
            self.assertEqual(options, {'ssl_mode': 'VERIFY_IDENTITY', 'ssl': {'ca': '/path/ca.pem'}})

    def test_local_host_follows_setting(self):
        """ローカルのホストは指定に従う"""
        self.assertEqual(database_ssl_options('127.0.0.1', ''), {})
        self.assertEqual(database_ssl_options('host.docker.internal', 'REQUIRED'), {'ssl_mode': 'REQUIRED'})
