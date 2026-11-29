import json
import os
from pywebpush import webpush, WebPushException

def main():
    sub_raw = os.environ.get("PUSH_SUBSCRIPTION", "").strip()
    private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    subject = os.environ.get("VAPID_SUBJECT", "mailto:admin@example.com").strip()

    if not sub_raw or not private_key:
        raise RuntimeError("Missing PUSH_SUBSCRIPTION or VAPID_PRIVATE_KEY environment variable.")

    if not subject.startswith("mailto:") and not subject.startswith("https://"):
        subject = f"mailto:{subject}"

    subscription_info = json.loads(sub_raw)

    title = os.environ.get("PUSH_TITLE", "台股盤後簡報已更新")
    body = os.environ.get("PUSH_BODY", "今日台股資料與簡報已同步完成，點擊開啟查看。")
    url = os.environ.get("PUSH_URL", "https://adam92j32-ctrl.github.io/tw-stock-brief/")

    payload = json.dumps({
        "title": title,
        "body": body,
        "url": url,
    }, ensure_ascii=False)

    try:
        webpush(
            subscription_info=subscription_info,
            data=payload,
            vapid_private_key=private_key,
            vapid_claims={"sub": subject},
        )
        print("Web push notification sent successfully.")
    except WebPushException as ex:
        print(f"WebPushException: {ex}")
        if ex.response is not None:
            print(f"Response status: {ex.response.status_code}, body: {ex.response.text}")
        raise

if __name__ == "__main__":
    main()
