import json
import os
from urllib.parse import urlparse
from pywebpush import webpush, WebPushException

def main():
    sub_raw = (os.environ.get("PUSH_SUBSCRIPTION") or "").strip()
    private_key = (os.environ.get("VAPID_PRIVATE_KEY") or "").strip()
    raw_subject = (os.environ.get("VAPID_SUBJECT") or "").strip()
    subject = raw_subject if raw_subject else "mailto:admin@example.com"

    if not sub_raw or not private_key:
        raise RuntimeError("Missing PUSH_SUBSCRIPTION or VAPID_PRIVATE_KEY environment variable.")

    if not subject.startswith("mailto:") and not subject.startswith("https://"):
        subject = f"mailto:{subject}"

    print(f"PUSH_SUBSCRIPTION length: {len(sub_raw)}")
    subscription_info = json.loads(sub_raw)
    endpoint = (subscription_info.get("endpoint") or "").strip()
    parsed = urlparse(endpoint)

    if parsed.scheme and parsed.netloc:
        audience = f"{parsed.scheme}://{parsed.netloc}"
    else:
        audience = "https://fcm.googleapis.com"

    print(f"Using VAPID subject: {subject}, aud: {audience}")

    payload = json.dumps({
        "title": os.environ.get("PUSH_TITLE", "台股盤後簡報已更新"),
        "body": os.environ.get("PUSH_BODY", "今日台股資料與簡報已同步完成，點擊開啟查看。"),
        "url": os.environ.get("PUSH_URL", "https://adam92j32-ctrl.github.io/tw-stock-brief/"),
    }, ensure_ascii=False)

    vapid_claims = {
        "sub": subject,
        "aud": audience,
    }

    try:
        webpush(
            subscription_info=subscription_info,
            data=payload,
            vapid_private_key=private_key,
            vapid_claims=vapid_claims,
        )
        print("Web push notification sent successfully.")
    except WebPushException as ex:
        print(f"WebPushException: {ex}")
        if ex.response is not None:
            print(f"Response status: {ex.response.status_code}, body: {ex.response.text}")
        raise

if __name__ == "__main__":
    main()
