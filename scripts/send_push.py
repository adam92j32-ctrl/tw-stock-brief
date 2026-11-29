import json
import os
from pathlib import Path
from pywebpush import webpush, WebPushException

BASE_DIR = Path(__file__).resolve().parent.parent
LATEST_PATH = BASE_DIR / "docs" / "data" / "latest.json"


def main():
    private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    sub_raw = os.environ.get("PUSH_SUBSCRIPTION", "").strip()
    subject = os.environ.get("VAPID_SUBJECT", "mailto:admin@example.com").strip()

    if not private_key or not sub_raw:
        print("未設定 VAPID_PRIVATE_KEY 或 PUSH_SUBSCRIPTION，略過推播。")
        return

    subscription_info = json.loads(sub_raw)
    market_date = "最新盤後"
    updated_at = ""
    if LATEST_PATH.exists():
        data = json.loads(LATEST_PATH.read_text(encoding="utf-8"))
        market_date = data.get("market_date") or market_date
        updated_at = data.get("updated_at") or ""

    payload = json.dumps(
        {
            "title": f"台股盤後簡報已更新（{market_date}）",
            "body": f"更新時間：{updated_at or '剛剛'}，點此複製分析指令給 AI",
            "url": "https://adam92j32-ctrl.github.io/tw-stock-brief/",
        },
        ensure_ascii=False,
    )

    try:
        webpush(
            subscription_info=subscription_info,
            data=payload,
            vapid_private_key=private_key,
            vapid_claims={"sub": subject},
        )
        print("Web Push 推播發送成功。")
    except WebPushException as exc:
        print(f"Web Push 發送失敗：{exc}")
        raise


if __name__ == "__main__":
    main()
