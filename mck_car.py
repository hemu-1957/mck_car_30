import yfinance as yf
import pandas as pd
import warnings
import logging
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials
import os, json

from my_stocks import my_stocks   # keep your stock list in my_stocks.py

logging.getLogger('yfinance').setLevel(logging.CRITICAL)
warnings.filterwarnings('ignore')

def get_gsheet_client():
    creds_json = os.environ.get("NEW_GOOGLE_CREDENTIALS", "")
    creds_dict = json.loads(creds_json)
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    return client

def advanced_stock_scanner(ticker_list):
    results = []
    today_date = datetime.now().strftime("%d-%m-%Y")

    for ticker in ticker_list:
        try:
            data = yf.download(ticker, period="2y", interval="1d", progress=False)
            if data.empty or len(data) < 200:
                continue

            close_prices = data['Close'].squeeze()
            dma_30 = close_prices.rolling(window=30).mean().iloc[-1]
            dma_50 = close_prices.rolling(window=50).mean().iloc[-1]
            dma_200 = close_prices.rolling(window=200).mean().iloc[-1]
            cmp = close_prices.iloc[-1]
            dist_200_dma = ((cmp - dma_200) / dma_200) * 100

            last_1y_data = data.tail(252)
            high_date = last_1y_data['High'].squeeze().idxmax()
            car_data = close_prices.loc[high_date:]
            if len(car_data) < 10:
                continue

            car_values = car_data.expanding().mean()
            last_10_car = car_values.tail(10)
            car_status = 'Positive' if last_10_car.is_monotonic_increasing else 'Negative'

            if (cmp > dma_30) and (cmp > dma_50) and (cmp > dma_200) and (car_status == 'Positive'):
                results.append({
                    'Date': today_date,
                    'Stock': ticker.replace('.NS', ''),
                    'CMP': round(cmp, 2),
                    '30 DMA': round(dma_30, 2),
                    '50 DMA': round(dma_50, 2),
                    '200 DMA': round(dma_200, 2),
                    '200 DMA Dist %': round(dist_200_dma, 2),
                    'CAR Status': car_status,
                    'Action': '🟢 Positive Breakout'
                })
        except Exception:
            pass

    df_positive = pd.DataFrame(results)
    if not df_positive.empty:
        df_positive = df_positive.sort_values(by='200 DMA Dist %', ascending=True)
    return df_positive

if __name__ == "__main__":
    positive_breakout_data = advanced_stock_scanner(my_stocks)

    if positive_breakout_data.empty:
        print("No breakout stocks today.")
    else:
        # Save to CSV
        positive_breakout_data.to_csv("Final_Breakout_List.csv", index=False)
        print("CSV file saved as Final_Breakout_List.csv")

        # Upload to Google Sheet
        client = get_gsheet_client()
        sheet_id = os.environ.get("NEW_SHEET_ID", "")
        sheet = client.open_by_key(sheet_id)

        # Dynamic tab name: sw + date
        today_date = datetime.now().strftime("%d-%m-%Y")
        tab_name = f"sw_{today_date}"

        try:
            worksheet = sheet.worksheet(tab_name)
        except gspread.exceptions.WorksheetNotFound:
            worksheet = sheet.add_worksheet(title=tab_name, rows=300, cols=30)

        worksheet.clear()
        worksheet.update([positive_breakout_data.columns.values.tolist()] + positive_breakout_data.values.tolist())
        # Apply formatting after updating data
        # Format header row
        worksheet.format("A1:H1", {
            "textFormat": {"bold": True, "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
            "backgroundColor": {"red": 0.0, "green": 0.3, "blue": 0.6}
        })
        
        # Highlight Stock column (B)
        worksheet.format("B2:B100", {
            "textFormat": {"bold": True},
            "backgroundColor": {"red": 1.0, "green": 1.0, "blue": 0.6}
        })
        
        # CMP column (C) green text
        worksheet.format("C2:C100", {
            "textFormat": {"foregroundColor": {"red": 0.0, "green": 0.6, "blue": 0.0}}
        })
        
        # 200 DMA Dist % column (F) orange text
        worksheet.format("F2:F100", {
            "textFormat": {"foregroundColor": {"red": 0.9, "green": 0.5, "blue": 0.0}}
        })
        
        # Action column (H) bright green background
        worksheet.format("H2:H100", {
            "textFormat": {"bold": True},
            "backgroundColor": {"red": 0.6, "green": 1.0, "blue": 0.6}
        })
