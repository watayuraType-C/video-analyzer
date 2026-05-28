# -*- coding: utf-8 -*-
import asyncio
from fastapi import FastAPI, Request
import uvicorn
import random
import os

app = FastAPI()

@app.post("/")
async def analyze(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
        
    video_path = data.get("video_path", "unknown")
    print(f"[Mock Server] Received request for {video_path}")
    
    # 解析時間をシミュレート (1.5〜3.0秒)
    wait_time = random.uniform(1.5, 3.0)
    await asyncio.sleep(wait_time)
    
    judge = random.choice([True, False])
    score = round(random.uniform(0.70, 0.99), 3)
    
    # ダミー画像を生成
    current_dir = os.path.dirname(os.path.abspath(__file__))
    dummy_img_path = os.path.join(current_dir, "detected_arcing.png")
    if not os.path.exists(dummy_img_path):
        with open(dummy_img_path, "w") as f:
            f.write("dummy image data")
            
    print(f"[Mock Server] Finished {video_path} in {wait_time:.2f}s. Result: judge={judge}, score={score}")
    
    return {
        "is_valid": True,
        "result": {
            "judge": judge,
            "score": score,
            "detected_image_path": dummy_img_path
        }
    }

if __name__ == "__main__":
    # glass-bending 用のポート 40041 で起動
    uvicorn.run(app, host="127.0.0.1", port=40041)
