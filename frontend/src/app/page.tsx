"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  Play,
  Square,
  FolderOpen,
  FileSpreadsheet,
  Filter,
  Video,
  Terminal,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  FileVideo
} from "lucide-react";

// コンテンツの定義
const CONTENTS_LIST = [
  { value: "glass-bending", label: "glass-bending (Port: 40041)" },
  { value: "glass-chip-detection", label: "glass-chip-detection (Port: 40031)" },
  { value: "glass-surface-arcing", label: "glass-surface-arcing (Port: 40051)" },
  { value: "chamber-large-arcing", label: "chamber-large-arcing (Port: 40061)" },
  { value: "chamber-small-arcing", label: "chamber-small-arcing (Port: 40081)" },
  { value: "discharge-fluctuation", label: "discharge-fluctuation (Port: 40071)" }
];

interface VideoPreview {
  name: string;
  path: string;
  matched: boolean;
}

export default function Home() {
  // 入力フォームの状態
  const [contents, setContents] = useState("glass-bending");
  const [videoPath, setVideoPath] = useState("");
  const [videoInfoPath, setVideoInfoPath] = useState("");
  const [outputPath, setOutputPath] = useState("");
  const [parallelism, setParallelism] = useState(4);
  const [randomOrder, setRandomOrder] = useState(false);
  const [keyword, setKeyword] = useState("");
  
  // フィルタ設定
  const [customer, setCustomer] = useState("");
  const [unit, setUnit] = useState("");
  const [camera, setCamera] = useState("");
  const [recipeStart, setRecipeStart] = useState("");
  const [recipeEnd, setRecipeEnd] = useState("");
  
  // フィルタ展開・メタデータ候補
  const [filterExpanded, setFilterExpanded] = useState(false);
  const [csvMetadata, setCsvMetadata] = useState<{
    customers: string[];
    units: string[];
    cameras: string[];
    min_starttime: string;
    max_starttime: string;
  }>({
    customers: [],
    units: [],
    cameras: [],
    min_starttime: "",
    max_starttime: ""
  });
  
  // アプリの状態
  const [isParsingCsv, setIsParsingCsv] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [targetVideos, setTargetVideos] = useState<VideoPreview[]>([]);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [currentTaskId, setCurrentTaskId] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [logs, setLogs] = useState<Array<{ text: string; type: "info" | "success" | "error" }>>([]);
  const [currentStep, setCurrentStep] = useState(0); // 1〜6
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  
  const logEndRef = useRef<HTMLDivElement>(null);
  const sseRef = useRef<EventSource | null>(null);

  // ログの自動スクロール
  useEffect(() => {
    if (logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs]);

  // CSVファイルパスが変更されたときに自動でパース
  useEffect(() => {
    if (videoInfoPath) {
      handleParseCsv();
    }
  }, [videoInfoPath]);

  // API 呼び出し: フォルダ選択
  const handleSelectFolder = async (target: "video" | "output") => {
    try {
      const title = target === "video" ? "動画フォルダまたはファイルを選択してください" : "結果出力先フォルダを選択してください";
      const response = await fetch(`http://127.0.0.1:8000/api/select-folder?title=${encodeURIComponent(title)}`);
      const data = await response.json();
      if (data.path) {
        if (target === "video") setVideoPath(data.path);
        if (target === "output") setOutputPath(data.path);
      }
    } catch (err) {
      setErrorMsg("フォルダダイアログの起動に失敗しました。");
    }
  };

  // API 呼び出し: CSVファイル選択
  const handleSelectCSV = async () => {
    try {
      const response = await fetch(`http://127.0.0.1:8000/api/select-file?title=${encodeURIComponent("video_info.csvを選択してください")}`);
      const data = await response.json();
      if (data.path) {
        setVideoInfoPath(data.path);
      }
    } catch (err) {
      setErrorMsg("ファイルダイアログの起動に失敗しました。");
    }
  };

  // CSVのパース
  const handleParseCsv = async () => {
    if (!videoInfoPath) return;
    setIsParsingCsv(true);
    setErrorMsg(null);
    try {
      const res = await fetch("http://127.0.0.1:8000/api/parse-csv", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ csv_path: videoInfoPath }),
      });
      
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "CSVの解析に失敗しました。");
      }
      
      setCsvMetadata(data);
      // 日時範囲のデフォルトを設定
      if (data.min_starttime && !recipeStart) setRecipeStart(data.min_starttime);
      if (data.max_starttime && !recipeEnd) setRecipeEnd(data.max_starttime);
    } catch (err: any) {
      setErrorMsg(err.message || "CSVの読み込み中にエラーが発生しました。");
      // メタデータ候補をクリア
      setCsvMetadata({
        customers: [],
        units: [],
        cameras: [],
        min_starttime: "",
        max_starttime: ""
      });
    } finally {
      setIsParsingCsv(false);
    }
  };

  // 対象動画のプレビュー更新
  const handleFetchTargetVideos = async () => {
    if (!videoPath) {
      setErrorMsg("Video Path を指定してください。");
      return;
    }
    setIsPreviewLoading(true);
    setErrorMsg(null);
    try {
      const filters = {
        customer: customer || null,
        unit: unit || null,
        camera: camera || null,
        recipe_start: recipeStart || null,
        recipe_end: recipeEnd || null,
      };

      const res = await fetch("http://127.0.0.1:8000/api/analyze/target-videos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          video_path: videoPath,
          video_info_path: videoInfoPath,
          keyword,
          filters,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "対象動画の取得に失敗しました。");
      }
      setTargetVideos(data.videos || []);
    } catch (err: any) {
      setErrorMsg(err.message || "動画プレビューの取得中にエラーが発生しました。");
    } finally {
      setIsPreviewLoading(false);
    }
  };

  // 解析開始
  const handleStartAnalyze = async () => {
    if (!videoPath) {
      setErrorMsg("Video Path を指定してください。");
      return;
    }
    if (!outputPath) {
      setErrorMsg("Output Path を指定してください。");
      return;
    }
    if (videoInfoPath && csvMetadata.customers.length === 0) {
      setErrorMsg("CSVファイルが正しく読み込まれていないか、エラーがあります。");
      return;
    }

    setIsAnalyzing(true);
    setProgress(0);
    setLogs([]);
    setCurrentStep(0);
    setErrorMsg(null);

    try {
      const filters = {
        customer: customer || null,
        unit: unit || null,
        camera: camera || null,
        recipe_start: recipeStart || null,
        recipe_end: recipeEnd || null,
      };

      // 解析開始リクエスト
      const res = await fetch("http://127.0.0.1:8000/api/analyze/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contents,
          video_path: videoPath,
          video_info_path: videoInfoPath,
          output_path: outputPath,
          parallelism,
          random_order: randomOrder,
          keyword,
          filters,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "解析タスクの開始に失敗しました。");
      }

      const taskId = data.task_id;
      setCurrentTaskId(taskId);

      // SSEストリームの購読
      startSseStream(taskId);
    } catch (err: any) {
      setErrorMsg(err.message || "解析の開始中にエラーが発生しました。");
      setIsAnalyzing(false);
    }
  };

  // SSE ストリーミング開始
  const startSseStream = (taskId: string) => {
    if (sseRef.current) {
      sseRef.current.close();
    }

    const sse = new EventSource(`http://127.0.0.1:8000/api/analyze/stream/${taskId}`);
    sseRef.current = sse;

    sse.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        const percent = data.percent;
        const rawLog = data.log;
        const status = data.status;

        // パーセントの更新
        setProgress(percent);

        // ログの追加
        let logType: "info" | "success" | "error" = "info";
        if (rawLog.includes("エラー") || rawLog.includes("失敗")) {
          logType = "error";
        } else if (rawLog.includes("完了") || rawLog.includes("保存しました") || rawLog.includes("終了")) {
          logType = "success";
        }

        setLogs((prev) => [...prev, { text: rawLog, type: logType }]);

        // 現在のステップをログの内容から推測
        if (rawLog.includes("Step 1:")) setCurrentStep(1);
        else if (rawLog.includes("Step 2:")) setCurrentStep(2);
        else if (rawLog.includes("Step 3:")) setCurrentStep(3);
        else if (rawLog.includes("Step 4:")) setCurrentStep(4);
        else if (rawLog.includes("Step 5:")) setCurrentStep(5);
        else if (rawLog.includes("Step 6:")) setCurrentStep(6);

        if (status === "finished" || status === "failed" || status === "stopped") {
          setIsAnalyzing(false);
          sse.close();
        }
      } catch (err) {
        console.error("SSE メッセージのパースエラー:", err);
      }
    };

    sse.addEventListener("end", () => {
      setIsAnalyzing(false);
      sse.close();
    });

    sse.onerror = (err) => {
      console.error("SSE エラー:", err);
      setLogs((prev) => [...prev, { text: "接続エラーが発生しました。ストリーミングを停止します。", type: "error" }]);
      setIsAnalyzing(false);
      sse.close();
    };
  };

  // 解析一時停止 (Stop)
  const handleStopAnalyze = async () => {
    if (!currentTaskId) return;
    try {
      const res = await fetch(`http://127.0.0.1:8000/api/analyze/stop/${currentTaskId}`, {
        method: "POST",
      });
      const data = await res.json();
      setLogs((prev) => [...prev, { text: `停止シグナル送信: ${data.message}`, type: "info" }]);
    } catch (err) {
      setErrorMsg("解析の停止処理に失敗しました。");
    }
  };

  return (
    <div className="app-container">
      {/* ヘッダー */}
      <header className="app-header">
        <div className="app-title-group">
          <div className="app-logo">
            <Video size={24} color="#fff" />
          </div>
          <div>
            <h1 className="app-title">Parallel Video Analyzer</h1>
            <p className="app-subtitle">動画並列解析管理プラットフォーム</p>
          </div>
        </div>
        <div>
          <span className="step-item completed" style={{ fontSize: "11px", padding: "4px 8px" }}>
            v1.0.0
          </span>
        </div>
      </header>

      {/* エラーバナー */}
      {errorMsg && (
        <div className="error-banner">
          <AlertCircle size={18} />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* メイングリッド */}
      <main className="app-main">
        {/* 左側設定パネル */}
        <section className="card">
          <h2 className="card-title">
            <Filter size={16} />
            解析設定
          </h2>

          <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
            {/* Contents */}
            <div className="form-group">
              <label htmlFor="contents-select">Contents</label>
              <select
                id="contents-select"
                value={contents}
                onChange={(e) => setContents(e.target.value)}
                disabled={isAnalyzing}
              >
                {CONTENTS_LIST.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Video Path */}
            <div className="form-group">
              <label htmlFor="video-path-input">Video Path (動画 / フォルダ)</label>
              <div className="input-container">
                <input
                  id="video-path-input"
                  type="text"
                  placeholder="フォルダまたはファイルのパス"
                  value={videoPath}
                  onChange={(e) => setVideoPath(e.target.value)}
                  disabled={isAnalyzing}
                />
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => handleSelectFolder("video")}
                  disabled={isAnalyzing}
                  title="参照"
                >
                  <FolderOpen size={16} />
                </button>
              </div>
            </div>

            {/* Video Info Path */}
            <div className="form-group">
              <label htmlFor="video-info-path-input">Video Info CSV Path</label>
              <div className="input-container">
                <input
                  id="video-info-path-input"
                  type="text"
                  placeholder="video_info.csv のパス"
                  value={videoInfoPath}
                  onChange={(e) => setVideoInfoPath(e.target.value)}
                  disabled={isAnalyzing}
                />
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={handleSelectCSV}
                  disabled={isAnalyzing}
                  title="参照"
                >
                  <FileSpreadsheet size={16} />
                </button>
              </div>
              {isParsingCsv && <span style={{ fontSize: "11px", color: "var(--color-accent)" }}>CSV解析中...</span>}
            </div>

            {/* Output Path */}
            <div className="form-group">
              <label htmlFor="output-path-input">Output Path</label>
              <div className="input-container">
                <input
                  id="output-path-input"
                  type="text"
                  placeholder="結果CSVの保存先"
                  value={outputPath}
                  onChange={(e) => setOutputPath(e.target.value)}
                  disabled={isAnalyzing}
                />
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => handleSelectFolder("output")}
                  disabled={isAnalyzing}
                  title="参照"
                >
                  <FolderOpen size={16} />
                </button>
              </div>
            </div>

            {/* Parallelism & Random */}
            <div className="form-group-row">
              <div className="form-group">
                <label htmlFor="parallelism-slider">並列数 (Parallelism)</label>
                <div className="slider-group">
                  <input
                    id="parallelism-slider"
                    type="range"
                    min="1"
                    max="20"
                    value={parallelism}
                    onChange={(e) => setParallelism(Number(e.target.value))}
                    disabled={isAnalyzing}
                  />
                  <span className="slider-val">{parallelism}</span>
                </div>
              </div>
              <div className="form-group" style={{ justifyContent: "center" }}>
                <label className="checkbox-label">
                  <input
                    type="checkbox"
                    checked={randomOrder}
                    onChange={(e) => setRandomOrder(e.target.checked)}
                    disabled={isAnalyzing}
                  />
                  Random 順解析
                </label>
              </div>
            </div>

            {/* Keyword */}
            <div className="form-group">
              <label htmlFor="keyword-input">キーワード絞り込み (Keyword)</label>
              <input
                id="keyword-input"
                type="text"
                placeholder="動画名に含まれるキーワード"
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                disabled={isAnalyzing}
              />
            </div>

            {/* フィルタセクション (アコーディオン) */}
            <div className="filter-section">
              <div className="filter-header" onClick={() => setFilterExpanded(!filterExpanded)}>
                <span>詳細フィルタ (CSVデータ連携)</span>
                {filterExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </div>

              {filterExpanded && (
                <div className="filter-content">
                  {/* Customer */}
                  <div className="form-group">
                    <label htmlFor="customer-select">Customer</label>
                    <select
                      id="customer-select"
                      value={customer}
                      onChange={(e) => setCustomer(e.target.value)}
                      disabled={isAnalyzing || csvMetadata.customers.length === 0}
                    >
                      <option value="">すべて</option>
                      {csvMetadata.customers.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Unit & Camera */}
                  <div className="form-group-row">
                    <div className="form-group">
                      <label htmlFor="unit-select">Unit</label>
                      <select
                        id="unit-select"
                        value={unit}
                        onChange={(e) => setUnit(e.target.value)}
                        disabled={isAnalyzing || csvMetadata.units.length === 0}
                      >
                        <option value="">すべて</option>
                        {csvMetadata.units.map((u) => (
                          <option key={u} value={u}>
                            {u}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-group">
                      <label htmlFor="camera-select">Camera</label>
                      <select
                        id="camera-select"
                        value={camera}
                        onChange={(e) => setCamera(e.target.value)}
                        disabled={isAnalyzing || csvMetadata.cameras.length === 0}
                      >
                        <option value="">すべて</option>
                        {csvMetadata.cameras.map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {/* Recipe Start Time (範囲) */}
                  <div className="form-group">
                    <label>Recipe Start Time 範囲</label>
                    <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                      <input
                        type="text"
                        placeholder="開始日時 (YYYY-MM-DD HH:MM:SS)"
                        value={recipeStart}
                        onChange={(e) => setRecipeStart(e.target.value)}
                        disabled={isAnalyzing || !videoInfoPath}
                        style={{ fontSize: "12px", padding: "8px" }}
                      />
                      <input
                        type="text"
                        placeholder="終了日時 (YYYY-MM-DD HH:MM:SS)"
                        value={recipeEnd}
                        onChange={(e) => setRecipeEnd(e.target.value)}
                        disabled={isAnalyzing || !videoInfoPath}
                        style={{ fontSize: "12px", padding: "8px" }}
                      />
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Target Video ＆ Analyze ボタン */}
            <div style={{ marginTop: "8px", display: "flex", flexDirection: "column", gap: "10px" }}>
              <button
                type="button"
                className="btn btn-secondary btn-action"
                onClick={handleFetchTargetVideos}
                disabled={isAnalyzing || !videoPath}
              >
                {isPreviewLoading ? (
                  <RefreshCw className="animate-spin" size={16} />
                ) : (
                  <Video size={16} />
                )}
                Target Video 表示
              </button>

              {!isAnalyzing ? (
                <button
                  type="button"
                  className="btn btn-primary btn-action"
                  onClick={handleStartAnalyze}
                  disabled={!videoPath}
                >
                  <Play size={16} />
                  Analyze (解析開始)
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-danger btn-action"
                  onClick={handleStopAnalyze}
                >
                  <Square size={16} />
                  Stop (一時停止・CSV保存)
                </button>
              )}
            </div>
          </div>
        </section>

        {/* 右側メイン workspace パネル */}
        <section className="workspace-panels">
          {/* 進捗・ステップ状況 (解析中のみ、またはログがある場合表示) */}
          {(isAnalyzing || logs.length > 0) && (
            <div className="card progress-panel">
              <h2 className="card-title">
                <CheckCircle2 size={16} />
                解析ステータス
              </h2>

              {/* 進捗ステップ */}
              <div className="steps-indicator">
                <div className={`step-item ${currentStep === 1 ? "active" : currentStep > 1 ? "completed" : ""}`}>
                  1. 動画情報取得
                </div>
                <div className={`step-item ${currentStep === 2 ? "active" : currentStep > 2 ? "completed" : ""}`}>
                  2. 絞込・並べ替え
                </div>
                <div className={`step-item ${currentStep === 3 ? "active" : currentStep > 3 ? "completed" : ""}`}>
                  3. Request整理
                </div>
                <div className={`step-item ${currentStep === 4 ? "active" : currentStep > 4 ? "completed" : ""}`}>
                  4. 解析送信
                </div>
                <div className={`step-item ${currentStep === 5 ? "active" : currentStep > 5 ? "completed" : ""}`}>
                  5. CSV保存
                </div>
                <div className={`step-item ${currentStep === 6 ? "active" : currentStep > 6 ? "completed" : ""}`}>
                  6. 追加処理
                </div>
              </div>

              {/* プログレスバー */}
              <div className="progress-container">
                <div className="progress-header">
                  <span>送信・受信進捗率</span>
                  <span style={{ fontWeight: "bold" }}>{progress}%</span>
                </div>
                <div className="progress-bar-bg">
                  <div className="progress-bar-fill" style={{ width: `${progress}%` }}></div>
                </div>
              </div>
            </div>
          )}

          {/* ログ出力エリア */}
          <div className="card log-panel">
            <h2 className="card-title">
              <Terminal size={16} />
              コンソールログ
            </h2>
            <div className="log-area">
              {logs.length === 0 ? (
                <div style={{ color: "var(--text-muted)", textAlign: "center", paddingTop: "120px" }}>
                  解析を開始すると、ここにリアルタイムの動作ログが表示されます。
                </div>
              ) : (
                logs.map((log, idx) => (
                  <div key={idx} className={`log-line ${log.type}`}>
                    {log.text}
                  </div>
                ))
              )}
              <div ref={logEndRef} />
            </div>
          </div>

          {/* 対象動画プレビュー (取得された場合表示) */}
          {targetVideos.length > 0 && (
            <div className="card">
              <h2 className="card-title">
                <FileVideo size={16} />
                解析対象動画リスト ({targetVideos.length} 本)
              </h2>
              <div className="video-grid">
                {targetVideos.map((vid, idx) => (
                  <div key={idx} className={`video-card ${vid.matched ? "matched" : ""}`}>
                    <FileVideo size={14} className={`video-icon ${vid.matched ? "matched" : ""}`} />
                    <div className="video-info">
                      <span className="video-name" title={vid.name}>
                        {vid.name}
                      </span>
                      {vid.matched && <span className="video-meta">CSV情報とマッチ</span>}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
