"""使用者看得到的錯誤。CLI 一律轉成結束碼 2。"""


class ScanError(Exception):
    """設定、攻擊包或受測系統有問題，掃描結果不可信。"""
