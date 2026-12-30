class AppConstants:
    """アプリケーション全体の定数"""

    PRESET_LIMIT = 5
    SHARE_LIMIT = 5

    # デフォルトプリセットを持つユーザーの名前。この名前では新規登録できない
    DEFAULT_PRESET_USERNAME = 'DefaultPreset'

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
