# -*- coding: utf-8 -*-
import os
import sys
import threading
import time
import uvicorn
import webview

def start_fastapi():
    """FastAPIをUvicornサーバーで別スレッドから起動します。"""
    # Windows環境でダイアログ操作中にフリーズするのを防ぐため、ループバックアドレスを指定
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, log_level="info")

def on_closed():
    """ウィンドウが閉じられたときにバックグラウンドプロセスを含めて安全に強制終了します。"""
    print("Application window closed. Exiting process...")
    # sys.exit()では別スレッドが残り続ける可能性があるため、OSレベルでプロセスを終了させる
    os._exit(0)

if __name__ == "__main__":
    # FastAPIをバックグラウンドスレッドで起動
    server_thread = threading.Thread(target=start_fastapi, daemon=True)
    server_thread.start()
    
    # FastAPIサーバーの立ち上がりを少し待つ
    time.sleep(1.5)
    
    # フロントエンドURLの判定
    # staticフォルダが存在し、かつ空でない場合は本番用FastAPIを読み込む
    # そうでない場合はNext.js開発用サーバー(3000ポート)を読み込む
    static_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app", "static")
    
    if os.path.exists(static_path) and os.listdir(static_path):
        url = "http://127.0.0.1:8000"
        print(f"[Launcher] Production Mode: Loaded built static assets from {url}")
    else:
        url = "http://127.0.0.1:3000"
        print(f"[Launcher] Development Mode: Navigating to dev server at {url}")
        
    # pywebviewのウィンドウ初期化
    window = webview.create_window(
        title="Parallel Video Analyzer",
        url=url,
        width=1280,
        height=800,
        min_size=(1024, 768),
        resizable=True,
        text_select=True  # ログ等のコピーをしやすくするためにテキスト選択を許可
    )
    
    # ウィンドウが閉じられた際のクリーンアップ処理を登録
    window.events.closed += on_closed
    
    # pywebviewの起動
    # webview.start()はブロッキングコールで、ウィンドウが閉じるまで制御が戻りません
    webview.start()
