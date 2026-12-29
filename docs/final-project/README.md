# 期末個人專題：智慧研究決策與實驗任務規劃系統

115-1 Python 程式設計期末個人專題。以既有的團隊作品 R&D Intelligence Agent 為基礎，
個人延伸的部分集中在「實驗任務規劃與管理」，並加上可重現的實驗與離線展示。

**解決的問題**：找完論文之後，不知道下一步該做什麼實驗、哪件事要先做、為什麼要做。

## 快速開始

需要 Python 3.11 以上與 Node.js 20.9 以上。不需要 API 金鑰，第一次安裝套件時需要網路。

| 系統 | 啟動方式 |
| --- | --- |
| macOS | 在 Finder 連按兩下 `run_demo.command`。若系統阻擋，按右鍵選「打開」 |
| Windows | 連按兩下 `run_demo.bat` |
| 其他 | `python3 scripts/run_demo.py` |

瀏覽器會開啟 <http://localhost:3000>。按「開始範例研究」即可走完整個流程，
要結束時在終端機按 `Ctrl+C`。展示資料存放在 `backend/data/demo.db`，刪除這個檔案就能重新開始。

重現實驗數據與圖表：

```bash
.venv/bin/python -m pip install -r experiments/requirements.txt
.venv/bin/python experiments/run_experiments.py
```

執行測試：

```bash
cd backend && ../.venv/bin/python -m pytest    # 後端
cd frontend && npm test                        # 前端
```

## 既有成果與個人新增的範圍

分界點是 commit `817b3cd`，在它之前都是團隊作品。用下面的指令可以看到全部差異：

```bash
git diff 817b3cd --stat
```

| 範圍 | 內容 | 來源 |
| --- | --- | --- |
| 論文與專案搜尋、去重 | `backend/app/tools/` | 團隊（李威廷） |
| 模型介面、證據整理 | `backend/app/core/llm.py`、`agents/evidence.py` | 團隊（李坤益） |
| 方向分析、評分、補充搜尋判斷 | `agents/analyst.py`、`agents/critic.py`、`services/scoring.py` | 團隊（吳東儒） |
| 任務畫面、結果頁 | `frontend/` | 團隊（黃書聖） |
| 研究流程狀態機、事件紀錄、實驗計畫 | `agents/orchestrator.py`、`models/agent_event.py`、`agents/action.py` | 團隊時期，陳昊呈負責 |
| **任務相依規則** | `services/task_graph.py` | 本次新增 |
| **任務進度保存與查詢** | `models/task_completion.py`、`services/task_board.py`、`api/tasks.py` | 本次新增 |
| **執行時間與異常整理** | `services/run_report.py` | 本次新增 |
| **離線展示模式** | `api/demo.py`、`agents/action.py` 的 `demo_task_plan`、`scripts/run_demo.py` | 本次新增 |
| **成果匯出** | `services/export.py` | 本次新增 |
| **中文介面、版面重新設計、任務面板** | `frontend/components/TaskBoard.tsx`、`TopBar.tsx`、`lib/labels.ts`，並改寫首頁與結果頁的版面 | 本次新增 |
| **實驗與圖表** | `experiments/` | 本次新增 |

團隊分工依照專案根目錄 README 的成員表。本次新增的程式使用 Claude Code 協助撰寫，
繳交時應在報告中如實說明。

## 任務管理的規則

1. 資料庫只記錄「哪些任務已完成」。可以開始與等待前置任務，都由相依關係即時算出。
2. 前置任務沒有全部完成時，後端會拒絕完成該任務，並回傳缺少哪些項目。
3. 已完成的後續任務存在時，不能取消它的前置任務。
4. 重複編號、依賴自己、引用不存在的任務、互相等待，都會讓整份計畫被拒絕。
5. 進度採無條件捨去，只有全部完成時才會顯示 100%。
6. 重新執行研究後，若任務內容改變，進度會歸零；內容相同則保留。

| 方法 | 路徑 | 用途 |
| --- | --- | --- |
| GET | `/missions/{id}/tasks` | 取得任務、狀態、進度與對應證據 |
| PATCH | `/missions/{id}/tasks/{task_id}` | 以 `{"completed": true}` 完成，`false` 取消 |
| GET | `/missions/{id}/export/report.md` | 匯出研究報告 |
| GET | `/missions/{id}/export/tasks.csv` | 匯出任務清單 |
| GET | `/demo` | 目前的執行模式與範例題目 |
| POST | `/demo/missions` | 建立並執行範例研究，僅限離線展示模式 |

## 哪些數字可以相信

| 類型 | 內容 |
| --- | --- |
| 實測 | `experiments/results/` 的所有數據。耗時只代表離線模式在該台電腦上的表現 |
| 模擬 | 離線模式的分析文字、六項評分、任務與工時，全部由固定規則產生 |
| 真實存檔 | 論文與專案的標題、摘要、網址，來自 arXiv 與 GitHub 的實際回應 |
| 預期效益 | 根目錄 README 的「把數天的調研壓縮到數十分鐘」，沒有實測過 |

## 已知限制

- 離線資料只涵蓋 RAG 主題，其他題目會得到「沒有可行的研究方向」。
- 離線的相關性是比對英文單字，因此範例題目附上英文。
- 後端產生的判斷理由與論文內容仍是英文。
- 沒有登入與多人協作功能，設計上只給一位使用者在自己的電腦使用。
- Windows 啟動檔尚未在 Windows 電腦上實際測試。

## 其他文件

- 書面報告：另外繳交至 Uedu，不放在這裡
- [影片拍攝流程](影片拍攝流程.md)
