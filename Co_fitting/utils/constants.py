class AppConstants:
    """アプリケーション全体の定数"""

    PRESET_LIMIT = 5
    SHARE_LIMIT = 5

    # デフォルトプリセットを持つユーザーの名前。この名前では新規登録できない
    DEFAULT_PRESET_USERNAME = 'DefaultPreset'

    # メールアドレス変更の確認メールを、期間内に送れる回数（利用者ごと・宛先ごと）
    EMAIL_CHANGE_LIMIT = 3
    EMAIL_CHANGE_LIMIT_SECONDS = 3600

    # トークン設定
    TOKEN_LENGTH = 16


class ImageConstants:
    """画像生成関連の定数"""

    # 画像生成設定
    IMAGE_WIDTH = 1000
    BASE_HEIGHT = 500
    ROW_HEIGHT = 42
    CARD_MARGIN = 50
    CARD_RADIUS = 40
    FONT_SIZE_LARGE = 48
    FONT_SIZE_MEDIUM = 38
    FONT_SIZE_SMALL = 28
