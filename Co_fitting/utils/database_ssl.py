"""データベース接続のTLS設定"""
import os

# この名前のホストは同じマシン内の接続とみなし、DATABASE_SSL_MODEの指定に従う
LOCAL_DATABASE_HOSTS = {'', 'localhost', '127.0.0.1', '::1', 'host.docker.internal'}

# OSのCA証明書の場所（Debian系のコンテナ、macOS）
CA_BUNDLE_CANDIDATES = ('/etc/ssl/certs/ca-certificates.crt', '/etc/ssl/cert.pem')


def database_ssl_options(host, ssl_mode, ca_bundle=''):
    """
    DATABASESのOPTIONSに足すTLSの設定を返す

    外部のホストには、指定にかかわらずサーバー証明書の検証を必須にする。
    検証しないと、経路上で偽のサーバーに差し替えられても気づけないため。
    """
    if host in LOCAL_DATABASE_HOSTS:
        return {'ssl_mode': ssl_mode} if ssl_mode else {}

    ca_bundle = ca_bundle or next(filter(os.path.exists, CA_BUNDLE_CANDIDATES), '')
    options = {'ssl_mode': 'VERIFY_IDENTITY'}
    if ca_bundle:
        options['ssl'] = {'ca': ca_bundle}
    return options
