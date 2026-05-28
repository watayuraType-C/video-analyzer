# -*- coding: utf-8 -*-
import os
import json
import asyncio
import datetime
import shutil
import glob
import random
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import pandas as pd
import httpx

from .config import CONTENTS_PORTS
from .dialogs import select_directory, select_file

app = FastAPI(title="Parallel Video Analyzer API")

# CORS設定 (開発環境用)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# バックグラウンドタスクの状態管理用メモリ内ストア
# task_id -> { "status": str, "progress": int, "logs": List[str], "cancel_event": asyncio.Event, "results": List[dict] }
tasks_db: Dict[str, Dict[str, Any]] = {}

# 動画ファイルの拡張子定義
VIDEO_EXTENSIONS = ('.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv', '.webm')

class ParseCSVRequest(BaseModel):
    csv_path: str

class TargetVideosRequest(BaseModel):
    video_path: str
    video_info_path: str
    keyword: Optional[str] = ""
    filters: Dict[str, Any] = {}

class AnalyzeRequest(BaseModel):
    contents: str
    video_path: str
    video_info_path: str
    output_path: str
    parallelism: int = Field(default=4, ge=1, le=20)
    random_order: bool = False
    keyword: Optional[str] = ""
    filters: Dict[str, Any] = {}


def get_video_files(path: str) -> List[str]:
    """指定されたパスがファイルならそのファイルを、フォルダなら配下の動画ファイルをすべて返します。"""
    if not os.path.exists(path):
        return []
    if os.path.isfile(path):
        if path.lower().endswith(VIDEO_EXTENSIONS):
            return [os.path.abspath(path)]
        return []
    
    # フォルダ配下の動画を再帰的に検索
    video_files = []
    for root, _, files in os.walk(path):
        for file in files:
            if file.lower().endswith(VIDEO_EXTENSIONS):
                video_files.append(os.path.abspath(os.path.join(root, file)))
    return video_files


def load_and_filter_csv(csv_path: str, filters: Dict[str, Any], keyword: str = "") -> pd.DataFrame:
    """CSVを読み込み、指定された条件でフィルタリングを行います。"""
    if not os.path.exists(csv_path):
        raise FileNotFoundError("CSVファイルが見つかりません。")
    
    df = pd.read_csv(csv_path)
    
    # 必須カラムチェック
    required_cols = ["video-name", "recipe-starttime", "customer", "unit", "camera"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"CSVに必要なカラム '{col}' が存在しません。")
            
    # キーワードフィルタ (video-nameにキーワードが含まれるか)
    if keyword:
        df = df[df["video-name"].astype(str).str.contains(keyword, case=False, na=False)]
        
    # customer フィルタ
    if "customer" in filters and filters["customer"]:
        df = df[df["customer"].astype(str) == str(filters["customer"])]
        
    # unit フィルタ
    if "unit" in filters and filters["unit"]:
        df = df[df["unit"].astype(str) == str(filters["unit"])]
        
    # camera フィルタ
    if "camera" in filters and filters["camera"]:
        df = df[df["camera"].astype(str) == str(filters["camera"])]
        
    # recipe-starttime フィルタ (範囲指定)
    # filters["recipe_start"] = "YYYY-MM-DD HH:MM:SS" のような形式を想定
    if "recipe_start" in filters and filters["recipe_start"]:
        df = df[df["recipe-starttime"] >= filters["recipe_start"]]
    if "recipe_end" in filters and filters["recipe_end"]:
        df = df[df["recipe-starttime"] <= filters["recipe_end"]]
        
    return df


@app.get("/api/select-folder")
async def api_select_folder(title: str = "フォルダを選択してください"):
    """フォルダ選択ダイアログを開きます。"""
    path = select_directory(title)
    return {"path": path}


@app.get("/api/select-file")
async def api_select_file(title: str = "ファイルを選択してください"):
    """ファイル選択ダイアログを開きます。"""
    path = select_file(title, [("CSV Files", "*.csv"), ("All Files", "*.*")])
    return {"path": path}


@app.post("/api/parse-csv")
async def api_parse_csv(req: ParseCSVRequest):
    """CSVを解析し、フィルタリングに必要なメタデータ一覧を返します。"""
    try:
        if not os.path.exists(req.csv_path):
            raise HTTPException(status_code=400, detail="CSVファイルが見つかりません。")
        
        df = pd.read_csv(req.csv_path)
        required_cols = ["video-name", "recipe-starttime", "customer", "unit", "camera"]
        for col in required_cols:
            if col not in df.columns:
                raise HTTPException(status_code=400, detail=f"CSVに必要なカラム '{col}' が存在しません。")
        
        # 重複を除いたユニークな値を抽出 (文字列にキャスト)
        customers = sorted(df["customer"].dropna().unique().astype(str).tolist())
        units = sorted(df["unit"].dropna().unique().astype(str).tolist())
        cameras = sorted(df["camera"].dropna().unique().astype(str).tolist())
        
        # recipe-starttime の最小・最大
        start_times = df["recipe-starttime"].dropna().tolist()
        min_start = min(start_times) if start_times else ""
        max_start = max(start_times) if start_times else ""
        
        return {
            "customers": customers,
            "units": units,
            "cameras": cameras,
            "min_starttime": min_start,
            "max_starttime": max_start
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"CSVの読み込みに失敗しました: {str(e)}")


@app.post("/api/analyze/target-videos")
async def api_target_videos(req: TargetVideosRequest):
    """条件にマッチする解析対象の動画リストを返します。"""
    try:
        # 動画一覧を取得
        all_videos = get_video_files(req.video_path)
        if not all_videos:
            return {"videos": [], "warning": "指定されたパスに動画ファイルが見つかりません。"}
        
        # CSVを読み込んでフィルタリング
        if req.video_info_path and os.path.exists(req.video_info_path):
            df_filtered = load_and_filter_csv(req.video_info_path, req.filters, req.keyword)
            csv_video_names = set(df_filtered["video-name"].astype(str).tolist())
        else:
            csv_video_names = None
            
        target_videos = []
        for vid_path in all_videos:
            filename = os.path.basename(vid_path)
            name_without_ext = os.path.splitext(filename)[0]
            
            # CSVでの照合 (CSV情報が存在する場合のみ絞り込み)
            if csv_video_names is not None:
                # 拡張子なし、または拡張子ありで比較
                if name_without_ext in csv_video_names:
                    target_videos.append({"name": filename, "path": vid_path, "matched": True})
                elif filename in csv_video_names:
                    target_videos.append({"name": filename, "path": vid_path, "matched": True})
            else:
                # CSV指定がないか存在しない場合は全て表示
                target_videos.append({"name": filename, "path": vid_path, "matched": False})
                
        return {"videos": target_videos}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"対象動画の絞り込みに失敗しました: {str(e)}")


async def run_analysis_task(task_id: str, req: AnalyzeRequest):
    """バックグラウンドで並列解析処理を実行するタスク"""
    task = tasks_db[task_id]
    cancel_event: asyncio.Event = task["cancel_event"]
    
    def log(message: str):
        task["logs"].append(message)
        print(f"[{task_id}] {message}")
        
    try:
        log("解析処理を開始します。")
        
        # Step 1: 動画情報取得
        log("Step 1: 動画情報の取得中...")
        all_videos = get_video_files(req.video_path)
        if not all_videos:
            log("エラー: 動画ファイルが見つかりません。")
            task["status"] = "failed"
            return
            
        df_csv = pd.DataFrame()
        if req.video_info_path and os.path.exists(req.video_info_path):
            try:
                df_csv = pd.read_csv(req.video_info_path)
            except Exception as e:
                log(f"警告: CSVの読み込みに失敗しました。動画メタデータなしで続行します。: {e}")
                
        log(f"検出された全動画数: {len(all_videos)} 本")
        
        # Step 2: フィルタリングと並べ替え
        log("Step 2: 解析予定動画の絞り込みと並べ替え中...")
        target_videos_with_meta = []
        for vid_path in all_videos:
            if cancel_event.is_set():
                break
            filename = os.path.basename(vid_path)
            name_without_ext = os.path.splitext(filename)[0]
            
            meta = {}
            matched = False
            
            if not df_csv.empty:
                # video-name カラムでの照合
                match_row = df_csv[df_csv["video-name"].astype(str) == name_without_ext]
                if match_row.empty:
                    match_row = df_csv[df_csv["video-name"].astype(str) == filename]
                    
                if not match_row.empty:
                    matched = True
                    meta = match_row.iloc[0].to_dict()
                    
            if not matched and req.video_info_path:
                # CSV情報はあるがマッチしない場合はスキップ (CSVベースの解析のため)
                continue
                
            # フィルタリング条件の判定 (Python側でも再確認)
            if matched:
                if req.keyword and req.keyword.lower() not in name_without_ext.lower():
                    continue
                if "customer" in req.filters and req.filters["customer"] and str(meta.get("customer")) != str(req.filters["customer"]):
                    continue
                if "unit" in req.filters and req.filters["unit"] and str(meta.get("unit")) != str(req.filters["unit"]):
                    continue
                if "camera" in req.filters and req.filters["camera"] and str(meta.get("camera")) != str(req.filters["camera"]):
                    continue
                if "recipe_start" in req.filters and req.filters["recipe_start"] and str(meta.get("recipe-starttime")) < str(req.filters["recipe_start"]):
                    continue
                if "recipe_end" in req.filters and req.filters["recipe_end"] and str(meta.get("recipe-starttime")) > str(req.filters["recipe_end"]):
                    continue
            
            target_videos_with_meta.append({
                "video_path": vid_path,
                "video_name": filename,
                "meta": meta
            })
            
        if not target_videos_with_meta:
            log("解析対象の動画が存在しません。")
            task["status"] = "finished"
            return
            
        # ランダム順ソート
        if req.random_order:
            random.shuffle(target_videos_with_meta)
            log("動画の解析順序をランダムに並び替えました。")
            
        total_videos = len(target_videos_with_meta)
        log(f"解析対象動画数: {total_videos} 本")
        
        # Step 3: Request情報の整理 & 送信準備
        log("Step 3: リクエスト情報の整理中...")
        port = CONTENTS_PORTS.get(req.contents)
        if not port:
            log(f"エラー: コンテンツ '{req.contents}' に対応するポートが定義されていません。")
            task["status"] = "failed"
            return
            
        analyze_url = f"http://localhost:{port}/"
        log(f"解析サーバーURL: {analyze_url}")
        
        # Step 4: 並列送信処理
        log(f"Step 4: 解析サーバーへリクエスト送信中 (並列数: {req.parallelism})...")
        
        semaphore = asyncio.Semaphore(req.parallelism)
        completed_count = 0
        
        async def analyze_single_video(item: dict):
            nonlocal completed_count
            if cancel_event.is_set():
                return
                
            vid_path = item["video_path"]
            vid_name = item["video_name"]
            meta = item["meta"]
            
            # glow-steps のパース
            analysis_range = []
            glow_steps_str = meta.get("glow-steps")
            if isinstance(glow_steps_str, str) and glow_steps_str.strip():
                try:
                    # [[5,12],[15,20]] のような文字列をパース
                    steps = json.loads(glow_steps_str)
                    if isinstance(steps, list):
                        for step in steps:
                            if isinstance(step, list) and len(step) >= 2:
                                analysis_range.append({
                                    "start-time": step[0],
                                    "end-time": step[1]
                                })
                except Exception as e:
                    log(f"[{vid_name}] glow-stepsのパースエラー: {e}")
            
            # リクエストペイロードの作成
            payload = {
                "video_path": vid_path,
                "recipe-starttime": meta.get("recipe-starttime", ""),
                "customer": meta.get("customer", ""),
                "unit": str(meta.get("unit", "")),
                "camera": str(meta.get("camera", "")),
                "analysis-range": analysis_range
            }
            
            # 非同期セマフォによる制御
            async with semaphore:
                if cancel_event.is_set():
                    return
                
                log(f"[{vid_name}] 解析リクエスト送信中...")
                start_time = datetime.datetime.now()
                
                try:
                    async with httpx.AsyncClient(timeout=300.0) as client:
                        response = await client.post(analyze_url, json=payload)
                        
                    duration = (datetime.datetime.now() - start_time).total_seconds()
                    
                    if response.status_code == 200:
                        res_data = response.json()
                        log(f"[{vid_name}] 解析完了 ({duration:.1f}s)")
                        
                        # 結果の格納
                        task["results"].append({
                            "video-name": vid_name,
                            "video_path": vid_path,
                            "status": "success",
                            "is_valid": res_data.get("is_valid", True),
                            "response": res_data,
                            "meta": meta
                        })
                    else:
                        log(f"[{vid_name}] 解析エラー HTTP {response.status_code}")
                        task["results"].append({
                            "video-name": vid_name,
                            "video_path": vid_path,
                            "status": "error",
                            "is_valid": False,
                            "response": {"detail": f"HTTP Error {response.status_code}"},
                            "meta": meta
                        })
                except Exception as e:
                    log(f"[{vid_name}] 接続エラー: {str(e)}")
                    task["results"].append({
                        "video-name": vid_name,
                        "video_path": vid_path,
                        "status": "error",
                        "is_valid": False,
                        "response": {"detail": f"Connection Error: {str(e)}"},
                        "meta": meta
                    })
                finally:
                    completed_count += 1
                    task["progress"] = int((completed_count / total_videos) * 100)
        
        # タスクを一括作成して並列に実行
        async_tasks = [analyze_single_video(item) for item in target_videos_with_meta]
        
        # キャンセルイベントの監視と並行してタスク群を実行
        # asyncio.gather を使うが、キャンセル時の考慮を行う
        gather_task = asyncio.gather(*async_tasks)
        
        # キャンセルイベントがセットされたら gather_task をキャンセルする
        while not gather_task.done():
            if cancel_event.is_set():
                log("一時停止シグナルを検知しました。処理を中断し、CSV保存に移ります。")
                gather_task.cancel()
                try:
                    await gather_task
                except asyncio.CancelledError:
                    pass
                break
            await asyncio.sleep(0.5)
            
    except Exception as e:
        log(f"実行中に予期せぬエラーが発生しました: {e}")
    finally:
        # Step 5: CSV保存 (キャンセル時や一部エラー時もそれまでに完了した分を保存)
        log("Step 5: CSVの保存処理中...")
        if task["results"]:
            try:
                # 保存先フォルダ作成 YYYYMMDD-HHMMSS-{Contents名}
                now_str = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                folder_name = f"{now_str}-{req.contents}"
                save_dir = os.path.join(req.output_path, folder_name)
                os.makedirs(save_dir, exist_ok=True)
                
                # 結果をフラットなDataFrameに変換
                rows = []
                for res in task["results"]:
                    # メタデータをベースにする
                    row_data = res["meta"].copy() if res["meta"] else {}
                    row_data["video-name"] = res["video-name"]
                    row_data["video_path"] = res["video_path"]
                    row_data["analysis_status"] = res["status"]
                    row_data["is_valid"] = res["is_valid"]
                    
                    # response 内の result を展開
                    response_obj = res.get("response", {})
                    # is_valid 等もレスポンスの第一階層に存在する場合がある
                    
                    result_obj = response_obj.get("result", {})
                    if isinstance(result_obj, dict):
                        for key, val in result_obj.items():
                            row_data[f"result.{key}"] = val
                    elif result_obj is not None:
                        row_data["result"] = result_obj
                        
                    # result以外のレスポンス第一階層のデータも追加
                    for key, val in response_obj.items():
                        if key not in ("result", "is_valid"):
                            row_data[f"response.{key}"] = val
                            
                    rows.append(row_data)
                    
                df_out = pd.DataFrame(rows)
                
                # 列の並び替え (video-name を一番左にし、その後にis_valid, result配下、元のメタデータなど)
                cols = list(df_out.columns)
                main_cols = ["video-name", "is_valid"]
                result_cols = [c for c in cols if c.startswith("result.")]
                other_cols = [c for c in cols if c not in main_cols and c not in result_cols]
                new_cols_order = main_cols + result_cols + other_cols
                df_out = df_out.reindex(columns=new_cols_order)
                
                csv_filename = f"{req.contents}_results.csv"
                csv_path = os.path.join(save_dir, csv_filename)
                df_out.to_csv(csv_path, index=False)
                log(f"CSVを保存しました: {csv_path}")
                
                # Step 6: Contentsごとの追加処理
                log("Step 6: コンテンツ固有の追加処理中...")
                # 追加処理の例: レスポンスに 'image_path' や 'result.image_path' があり、
                # 実在するファイルであれば output フォルダへコピー
                copied_images_count = 0
                for res in task["results"]:
                    if res["status"] != "success":
                        continue
                    response_obj = res.get("response", {})
                    result_obj = response_obj.get("result", {})
                    
                    # レスポンス内の画像パスを探す
                    img_paths = []
                    
                    # 1. response 直下
                    for k, v in response_obj.items():
                        if isinstance(v, str) and (v.lower().endswith(('.jpg', '.png', '.jpeg')) or 'path' in k.lower()):
                            if os.path.exists(v):
                                img_paths.append(v)
                                
                    # 2. result 配下
                    if isinstance(result_obj, dict):
                        for k, v in result_obj.items():
                            if isinstance(v, str) and (v.lower().endswith(('.jpg', '.png', '.jpeg')) or 'path' in k.lower()):
                                if os.path.exists(v) and v not in img_paths:
                                    img_paths.append(v)
                                    
                    for img_path in img_paths:
                        try:
                            dest_path = os.path.join(save_dir, os.path.basename(img_path))
                            shutil.copy2(img_path, dest_path)
                            copied_images_count += 1
                        except Exception as copy_err:
                            log(f"画像のコピー失敗: {img_path} -> {copy_err}")
                            
                if copied_images_count > 0:
                    log(f"解析部から {copied_images_count} 枚の画像をコピーしました。")
                
                log("すべての処理が完了しました。")
                
                # フォルダを開く (Windowsエクスプローラー)
                try:
                    os.startfile(os.path.abspath(save_dir))
                    log(f"出力フォルダを開きました: {save_dir}")
                except Exception as open_err:
                    log(f"フォルダの自動オープンに失敗しました: {open_err}")
                    
            except Exception as save_err:
                log(f"CSVの保存または追加処理に失敗しました: {save_err}")
        else:
            log("解析成功した動画がないため、CSVは作成されませんでした。")
            
        task["status"] = "finished" if not cancel_event.is_set() else "stopped"


@app.post("/api/analyze/start")
async def api_analyze_start(req: AnalyzeRequest, background_tasks: BackgroundTasks):
    """解析処理をバックグラウンドで開始します。"""
    # 簡易入力チェック
    if not os.path.exists(req.video_path):
        raise HTTPException(status_code=400, detail="Video Path が存在しません。")
    if req.video_info_path and not os.path.exists(req.video_info_path):
        raise HTTPException(status_code=400, detail="Video Info Path が存在しません。")
    if not os.path.exists(req.output_path):
        # 出力パスが存在しない場合は自動作成を試みる
        try:
            os.makedirs(req.output_path, exist_ok=True)
        except Exception:
            raise HTTPException(status_code=400, detail="Output Path を作成できません。")
            
    # タスクIDの生成 (タイムスタンプベース)
    task_id = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    
    # メモリ内DBへ初期状態を保存
    tasks_db[task_id] = {
        "status": "running",
        "progress": 0,
        "logs": [],
        "cancel_event": asyncio.Event(),
        "results": []
    }
    
    # 非同期バックグラウンド処理の実行
    background_tasks.add_task(run_analysis_task, task_id, req)
    
    return {"task_id": task_id}


@app.post("/api/analyze/stop/{task_id}")
async def api_analyze_stop(task_id: str):
    """実行中の解析を強制停止します。"""
    if task_id not in tasks_db:
        raise HTTPException(status_code=404, detail="指定されたタスクが見つかりません。")
        
    task = tasks_db[task_id]
    if task["status"] != "running":
        return {"message": "タスクはすでに終了しています。", "status": task["status"]}
        
    # キャンセルイベントをセット
    task["cancel_event"].set()
    task["status"] = "stopping"
    
    return {"message": "停止リクエストを受け付けました。CSVを保存して終了します。"}


@app.get("/api/analyze/stream/{task_id}")
async def api_analyze_stream(task_id: str, request: Request):
    """SSE (Server-Sent Events) で進捗ログを配信します。"""
    if task_id not in tasks_db:
        # 見つからない場合はエラーイベントを投げる
        async def error_generator():
            yield "event: error\ndata: タスクが見つかりません。\n\n"
        return StreamingResponse(error_generator(), media_type="text/event-stream")
        
    task = tasks_db[task_id]
    
    async def event_generator():
        last_log_idx = 0
        while True:
            # 接続切断の検知
            if await request.is_disconnected():
                print(f"[{task_id}] SSE クライアント接続切断")
                break
                
            # 新しいログの送信
            current_logs = task["logs"]
            if len(current_logs) > last_log_idx:
                for idx in range(last_log_idx, len(current_logs)):
                    msg = current_logs[idx]
                    data = {
                        "percent": task["progress"],
                        "log": msg,
                        "status": task["status"]
                    }
                    yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
                last_log_idx = len(current_logs)
                
            # タスク終了時の処理
            if task["status"] in ("finished", "failed", "stopped"):
                # 残りのログも送信
                if len(task["logs"]) > last_log_idx:
                    for idx in range(last_log_idx, len(task["logs"])):
                        msg = task["logs"][idx]
                        data = {
                            "percent": task["progress"],
                            "log": msg,
                            "status": task["status"]
                        }
                        yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
                # 終了イベント
                end_data = {
                    "percent": task["progress"],
                    "log": f"処理が終了しました (ステータス: {task['status']})",
                    "status": task["status"]
                }
                yield f"data: {json.dumps(end_data, ensure_ascii=False)}\n\n"
                yield "event: end\ndata: close\n\n"
                break
                
            await asyncio.sleep(0.2)
            
    return StreamingResponse(event_generator(), media_type="text/event-stream")


# Next.js の静的ファイルをホストするための設定
# フロントエンドがビルドされ、backend/app/static に配置されたら有効化される
# (静的エクスポートファイルがない場合はエラーを防ぐためチェックしてマウント)
static_path = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_path):
    app.mount("/", StaticFiles(directory=static_path, html=True), name="static")
else:
    @app.get("/")
    def read_root():
        return {"message": "Video Analyzer API is running. Static frontend not found yet. Please build the frontend."}
