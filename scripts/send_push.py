import json
import os
import re
from urllib.parse import urlparse
from pywebpush import webpush, WebPushException

def clean_endpoint(raw_ep: str) -> str:
    s = (raw_ep or "").strip()
    # 若誤夾帶 [url](url) 格式，優先取括號或中括號內的 https://...
    m = re.search(r"https://[^\s\]\)\"']+", s)
    return m.group(0) if m else s

def main():
    sub_raw = (os.environ.get("PUSH_SUBSCRIPTION") or "").strip()
    private_key = (os.environ.get("VAPID_PRIVATE_KEY") or "").strip()
    raw_subject = (os.environ.get("VAPID_SUBJECT") or "").strip()
    subject = raw_subject if raw_subject else "mailto:admin@example.com"

    if not sub_raw or not private_key:
        raise RuntimeError("Missing PUSH_SUBSCRIPTION or VAPID_PRIVATE_KEY environment variable.")

    if not subject.startswith("mailto:") and not subject.startswith("https://"):
        subject = f"mailto:{subject}"

    subscription_info = json.loads(sub_raw)
    cleaned_endpoint = clean_endpoint(subscription_info.get("endpoint", ""))
    subscription_info["endpoint"] = cleaned_endpoint

    parsed = urlparse(cleaned_endpoint)
    audience = f"{parsed.scheme}://{parsed.netloc}" if (parsed.scheme and parsed.netloc) else "https://fcm.googleapis.com"

    print(f"Using VAPID subject: {subject}, aud: {audience}")
    print(f"Cleaned endpoint prefix: {cleaned_endpoint[:45]}...")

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
