import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf


BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_LATEST = BASE_DIR / "docs" / "data" / "latest.json"
HISTORY_DIR = BASE_DIR / "docs" / "data" / "history"


TEMPLATE = """【給 AI 的分析指令】
你是一位專注於台股短線（未來 5 個交易日）波段與籌碼分析的交易員。請根據以下我提供的盤後數據，幫我完成這份個股的短線推演報告。

請嚴格遵守以下規則：
1. 僅根據我提供的數據與消息推論，若某項資訊標註為「無」或「未更新」，請直接認定沒有事件，絕對不要自行腦補或猜測未提供的消息。
2. 避免模糊的兩面討好語氣（如「可能漲也可能跌」），請明確給出「關鍵價位」與「觸發條件」。
3. 報告請控制在 1 分鐘內可讀完的篇幅，依序輸出以下 4 個部分：
  - **今日波動主因歸因**（依序判斷：受大盤/族群帶動 -> 籌碼異常推動 -> 重大訊息/新聞催化；若無明顯催化劑請直說屬技術面整理）。
  - **籌碼與量價健康度**（檢查三大法人買賣方向是否與股價/新聞一致，並點出背離或隔日沖/避險等潛在風險）。
  - **未來 5 日關鍵價位與多空劇本**：
    - 關鍵支撐價 / 關鍵壓力價
    - 【偏多劇本】滿足什麼價量或籌碼條件時偏多看待、第一目標區間在哪
    - 【轉弱劇本】跌破哪個價位或出現什麼訊號時短線轉弱、建議防守位置
  - **明日開盤觀察重點**（1～2 句話，告訴我明天開盤前 30 分鐘最該盯著看什麼）。

==================================================
【個股盤後數據素材】
==================================================

## 1. 基本識別與更新時間
- 交易日期：{trade_date}
- 股票代號與名稱：{stock_id} {stock_name}
- 所屬產業／概念族群：{sector}
- 公司核心業務（靜態背景）：{company_background}

## 2. 價格、量能與技術位階
- 今日開／高／低／收：{open_p} / {high_p} / {low_p} / {close_p}（漲跌幅：{change_pct}%）
- 今日成交量：{volume_lots} 張（前一日成交量：{prev_volume_lots} 張｜近 5 日均量倍數：{vol_ratio_5d}x）
- 均線數值與排列狀態：
  - 5MA：{ma5}（乖離率：{bias_5ma}%）
  - 10MA：{ma10}
  - 20MA：{ma20}
  - 均線排列描述：{ma_alignment}
- 關鍵區間參考：
  - 近 5 日最高／最低：{high_5d} / {low_5d}
  - 近 20 日最高／最低：{high_20d} / {low_20d}
  - 近 5 日大量低點：{high_vol_low_5d}
- 技術指標（選填）：KD({k_val}, {d_val})｜RSI(14)：{rsi_14}

## 3. 三大法人與融資券籌碼（單位：張）
- 外資：今日 {foreign_net}（連續買/賣超 {foreign_streak} 天｜近 5 日合計 {foreign_5d}）
- 投信：今日 {trust_net}（連續買/賣超 {trust_streak} 天｜近 5 日合計 {trust_5d}）
- 自營商：今日 {dealer_net}（近 5 日合計 {dealer_5d}）
- 三大法人合計：今日 {inst_total_net}（佔今日成交量比例：{inst_vol_pct}%）
- 融資餘額增減：今日 {margin_diff} 張（近 5 日增減 {margin_5d} 張）
- 融券餘額增減：今日 {short_diff} 張（券資比：{short_margin_ratio}%）

## 4. 基本面快篩（有變動才展開）
- 目前本益比（PE）：{pe_ratio} 倍（近一年 PE 區間：{pe_range}）
- 最新單月營收：{latest_revenue_month} 月營收 YoY {rev_yoy}% / MoM {rev_mom}%
- 近期財報／法說會變動提醒：{fundamental_alert}

## 5. 今日大盤環境與消息面
- 大盤與同族群表現：
  - 加權指數漲跌幅：{twse_change_pct}%
  - 同族群平均漲跌幅：{sector_change_pct}%（個股相對大盤強弱：{relative_strength}）
- 公開資訊觀測站重大訊息（今日）：
  {mops_announcements}
- 今日相關財經新聞標題（最多列 3～5 則重點）：
  {news_headlines}
"""


def calc_streak(series: list[float]) -> str:
    """計算最近幾天連續買超或連續賣超天數（正數代表買超，負數代表賣超）。"""
    if not series:
        return "無"
    last = series[-1]
    if last == 0:
        return "0"
    direction = 1 if last > 0 else -1
    count = 0
    for val in reversed(series):
        if (val > 0 and direction > 0) or (val < 0 and direction < 0):
            count += 1
        else:
            break
    label = "連買" if direction > 0 else "連賣"
    return f"{label} {count}"


def fetch_price_df(stock_id: str, market: str = "TW") -> pd.DataFrame:
    primary_suffix = ".TW" if market.upper() == "TW" else ".TWO"
    fallback_suffix = ".TWO" if primary_suffix == ".TW" else ".TW"

    for suffix in (primary_suffix, fallback_suffix):
        ticker = yf.Ticker(f"{stock_id}{suffix}")
        df = ticker.history(period="2mo", auto_adjust=False)
        if not df.empty:
            df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).copy()
            if not df.empty:
                return df

    raise RuntimeError(f"無法取得 {stock_id} (.TW / .TWO) 日線資料")


def fetch_institutional_lots(stock_id: str, days: int = 15) -> dict:
    """從 FinMind 公開入口抓取近 N 日三大法人買賣超（單位：張），失敗時回傳未更新。"""
    start_date = (datetime.now() - timedelta(days=days + 10)).strftime("%Y-%m-%d")
    url = "https://api.finmindtrade.com/api/v4/data"
    params = {
        "dataset": "TaiwanStockInstitutionalInvestorsBuySell",
        "data_id": stock_id,
        "start_date": start_date,
    }
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        payload = resp.json()
        rows = payload.get("data", [])
        if not rows:
            raise ValueError("查無法人資料")

        df = pd.DataFrame(rows)
        df["lots"] = (df["buy"] - df["sell"]) / 1000.0

        name_map = {
            "Foreign_Investor": "foreign",
            "Investment_Trust": "trust",
            "Dealer_Self": "dealer",
            "Dealer_Hedging": "dealer",
        }
        df["group"] = df["name"].map(name_map)
        df = df.dropna(subset=["group"])

        pivoted = df.pivot_table(index="date", columns="group", values="lots", aggfunc="sum", fill_value=0.0)
        pivoted = pivoted.sort_index().tail(5)

        for col in ["foreign", "trust", "dealer"]:
            if col not in pivoted.columns:
                pivoted[col] = 0.0

        f_list = pivoted["foreign"].round(1).tolist()
        t_list = pivoted["trust"].round(1).tolist()
        d_list = pivoted["dealer"].round(1).tolist()
        tot_list = [round(f + t + d, 1) for f, t, d in zip(f_list, t_list, d_list)]

        return {
            "foreign_net": f_list[-1],
            "foreign_streak": calc_streak(f_list),
            "foreign_5d": round(sum(f_list), 1),
            "trust_net": t_list[-1],
            "trust_streak": calc_streak(t_list),
            "trust_5d": round(sum(t_list), 1),
            "dealer_net": d_list[-1],
            "dealer_5d": round(sum(d_list), 1),
            "inst_total_net": tot_list[-1],
        }
    except Exception:
        return {
            "foreign_net": "未更新",
            "foreign_streak": "未更新",
            "foreign_5d": "未更新",
            "trust_net": "未更新",
            "trust_streak": "未更新",
            "trust_5d": "未更新",
            "dealer_net": "未更新",
            "dealer_5d": "未更新",
            "inst_total_net": "未更新",
        }


def build_stock_brief(stock_id: str, stock_name: str, sector: str, company_background: str, market: str = "TW") -> dict:
    df = fetch_price_df(stock_id, market=market)
    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else latest

    trade_date = latest.name.strftime("%Y-%m-%d")
    open_p = round(float(latest["Open"]), 2)
    high_p = round(float(latest["High"]), 2)
    low_p = round(float(latest["Low"]), 2)
    close_p = round(float(latest["Close"]), 2)
    prev_close = float(prev["Close"])
    change_pct = round(((close_p - prev_close) / prev_close) * 100, 2) if prev_close else 0.0

    volume_lots = int(round(float(latest["Volume"]) / 1000.0))
    prev_volume_lots = int(round(float(prev["Volume"]) / 1000.0))

    df["ma5"] = df["Close"].rolling(5).mean()
    df["ma10"] = df["Close"].rolling(10).mean()
    df["ma20"] = df["Close"].rolling(20).mean()

    ma5 = round(float(df["ma5"].iloc[-1]), 2) if pd.notna(df["ma5"].iloc[-1]) else "未更新"
    ma10 = round(float(df["ma10"].iloc[-1]), 2) if pd.notna(df["ma10"].iloc[-1]) else "未更新"
    ma20 = round(float(df["ma20"].iloc[-1]), 2) if pd.notna(df["ma20"].iloc[-1]) else "未更新"

    bias_5ma = round(((close_p - ma5) / ma5) * 100, 2) if isinstance(ma5, float) and ma5 else "未更新"

    vol_5d_avg = df["Volume"].tail(5).mean()
    vol_ratio_5d = round(float(latest["Volume"] / vol_5d_avg), 2) if vol_5d_avg else 0.0

    last_5 = df.tail(5)
    last_20 = df.tail(20)
    high_5d = round(float(last_5["High"].max()), 2)
    low_5d = round(float(last_5["Low"].min()), 2)
    high_20d = round(float(last_20["High"].max()), 2)
    low_20d = round(float(last_20["Low"].min()), 2)

    max_vol_row = last_5.loc[last_5["Volume"].idxmax()]
    high_vol_low_5d = round(float(max_vol_row["Low"]), 2)

    if isinstance(ma5, float) and isinstance(ma10, float) and isinstance(ma20, float):
        if close_p > ma5 > ma10 > ma20:
            ma_alignment = "股價站上 5/10/20MA，均線呈多頭排列"
        elif close_p < ma5 < ma10 < ma20:
            ma_alignment = "股價位於 5/10/20MA 下方，均線呈空頭排列"
        else:
            ma_alignment = "均線糾結或交錯整理"
    else:
        ma_alignment = "資料不足"

    inst = fetch_institutional_lots(stock_id)
    if isinstance(inst["inst_total_net"], float) and volume_lots > 0:
        inst_vol_pct = round((inst["inst_total_net"] / volume_lots) * 100, 2)
    else:
        inst_vol_pct = "未更新"

    prompt_text = TEMPLATE.format(
        trade_date=trade_date,
        stock_id=stock_id,
        stock_name=stock_name,
        sector=sector,
        company_background=company_background,
        open_p=open_p,
        high_p=high_p,
        low_p=low_p,
        close_p=close_p,
        change_pct=change_pct,
        volume_lots=volume_lots,
        prev_volume_lots=prev_volume_lots,
        vol_ratio_5d=vol_ratio_5d,
        ma5=ma5,
        bias_5ma=bias_5ma,
        ma10=ma10,
        ma20=ma20,
        ma_alignment=ma_alignment,
        high_5d=high_5d,
        low_5d=low_5d,
        high_20d=high_20d,
        low_20d=low_20d,
        high_vol_low_5d=high_vol_low_5d,
        k_val="未更新",
        d_val="未更新",
        rsi_14="未更新",
        foreign_net=inst["foreign_net"],
        foreign_streak=inst["foreign_streak"],
        foreign_5d=inst["foreign_5d"],
        trust_net=inst["trust_net"],
        trust_streak=inst["trust_streak"],
        trust_5d=inst["trust_5d"],
        dealer_net=inst["dealer_net"],
        dealer_5d=inst["dealer_5d"],
        inst_total_net=inst["inst_total_net"],
        inst_vol_pct=inst_vol_pct,
        margin_diff="未更新",
        margin_5d="未更新",
        short_diff="未更新",
        short_margin_ratio="未更新",
        pe_ratio="未更新",
        pe_range="未更新",
        latest_revenue_month="未更新",
        rev_yoy="未更新",
        rev_mom="未更新",
        fundamental_alert="無最新財報或營收公布",
        twse_change_pct="未更新",
        sector_change_pct="未更新",
        relative_strength="未更新",
        mops_announcements="無",
        news_headlines="無",
    )

    return {
        "stock_id": stock_id,
        "stock_name": stock_name,
        "trade_date": trade_date,
        "close": close_p,
        "change_pct": change_pct,
        "prompt_text": prompt_text,
    }


def main():
    watchlist = [
        {
            "stock_id": "00692",
            "stock_name": "富邦公司治理",
            "sector": "台股 ETF／市值型",
            "company_background": "追蹤臺灣公司治理100指數，成分股涵蓋台股大型權值與公司治理績優企業",
            "market": "TW",
        },
        {
            "stock_id": "009816",
            "stock_name": "台股 ETF (009816)",
            "sector": "台股 ETF",
            "company_background": "追蹤台股特定主題或權值成分股之指數股票型基金",
            "market": "TW",
        },
        {
            "stock_id": "5425",
            "stock_name": "台半",
            "sector": "半導體／功率元件",
            "company_background": "整流二極體與功率半導體大廠，產品應用涵蓋車用電子、工控與消費性電子",
            "market": "TWO",
        },
    ]

    items = []
    for idx, item in enumerate(watchlist):
        try:
            print(f"正在抓取 {item['stock_id']} {item['stock_name']}...")
            items.append(build_stock_brief(**item))
        except Exception as e:
            print(f"[警告] {item['stock_id']} 抓取失敗，已略過：{e}")
        if idx < len(watchlist) - 1:
            time.sleep(0.8)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    market_date = items[0]["trade_date"] if items else ""

    result = {
        "market_date": market_date,
        "updated_at": now_str,
        "stocks": items,
    }

    OUTPUT_LATEST.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    json_str = json.dumps(result, ensure_ascii=False, indent=2)
    OUTPUT_LATEST.write_text(json_str, encoding="utf-8")

    if market_date:
        clean_date = market_date.replace("-", "")
        (HISTORY_DIR / f"{clean_date}.json").write_text(json_str, encoding="utf-8")

    print(f"完成產出：{OUTPUT_LATEST}（交易日：{market_date}，共 {len(items)} 檔）")


if __name__ == "__main__":
    main()
