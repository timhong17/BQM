# BQM-20 Tech ｜ GitHub Actions 版

台北時間每天 18:30 由 GitHub 啟動 Python 3.12，分析 24 檔台灣科技及廠務供應鏈股票，傳送最多五檔至 Discord。Mac 可以關機。休市日沿用最後一個交易日並標示回顧。資料來源和 GitHub 都需要網路。開始前請確認 GitHub Actions 額度、公司網路政策及資料授權。

## 第一次設定（瀏覽器版）

1. 在 Discord 的伺服器設定 → 整合 → Webhooks 建立專用 Webhook，選擇要收報告的私人頻道並複製網址。已有 Webhook 可以沿用。只有這個網址需要保密，不用 Discord Bot Token。
2. 到 https://github.com/new 建立 BQM20-Tech，選 Private，開啟 Add README，按 Create repository。不要邀請不信任的協作者，能改工作流程的人可能取得通知權限。
3. 進入 Settings → Secrets and variables → Actions → New repository secret。Name 輸入 DISCORD_WEBHOOK_URL，Secret 貼上剛才的完整網址，按 Add secret。請勿將網址放在程式、CSV、Issues 或日誌。若誤公開，立即在 Discord 撤銷並更換。可選擇再加一個 FINMIND_TOKEN 提高資料額度，沒有可先略過。
4. 按 Code → Add file → Upload files，打開解壓縮後的 BQM20-Cloud 資料夾，將這 8 個檔案一起拖入網頁，按 Commit changes，儲存至預設分支。檔案要與 GitHub 自建的 README 並列。不要上傳 ZIP 或外層資料夾。

   - main.py、data.py、strategy.py、test_bqm.py
   - requirements.txt、watch.csv、review.csv、holdings.csv

5. 按 Code → Add file → Create new file。在檔名欄輸入以下完整路徑，包含開頭的點。GitHub 會在輸入斜線時自動建立路徑。

       .github/workflows/bqm.yml

   用純文字編輯器開啟解壓後的 workflow.txt，全選並複製，貼進 GitHub 的內容編輯區。直接按 Commit changes 存至預設分支。此後只修改 GitHub 上的 bqm.yml。修改 workflow.txt 不會改變執行方式。若用 Git 推送整份解壓後的專案，已內含隱藏的 .github/workflows/bqm.yml，可省略第 4 與第 5 步的網頁上傳。
6. 進入 Actions → BQM-20 Tech → Run workflow。分支選預設分支，通常為 main。先選 test，再按 Run workflow。Discord 收到測試訊息後，再選 preview 執行。點入該次執行，在頁面下方 Artifacts 下載 BQM20 開頭的壓縮檔，TXT 是可讀日報，JSON 有分項、價位、缺漏和原因。
7. 若現在就要推播一篇正式日報，選 send。想等晚上自動送，就只做 test 和 preview。台灣收盤前手動 send 會送回顧，且當天晚間可能略過。test 和 preview 不佔當日額度。
8. 確認雲端版運作後，若之前已安裝 Mac 版，在舊版含 install.py 的解壓資料夾開啟終端機，執行 python3 install.py --remove。此命令僅停用舊排程，保留原本的本機檔案。若未安裝可略過。

## 每日使用

- GitHub 預設以 UTC 執行 cron，30 10 * * * 是台北 18:30。若改成台北 19:15，請把 bqm.yml 的 cron 改成 15 11 * * *。高負載可能延遲。排程只讀取預設分支。無需瀏覽器常開。
- 工作流程只有 contents: read 權限。正式發送成功後，用 GitHub Actions 快取記錄台北日期，搭配同時執行限制降低重複推播。快取被清除、網路中斷或跨午夜時無法保證只送一次。請先查看 Discord 再重跑。測試不會抓行情。報告成品預設保留 7 天，讀取儲存庫的人可能看到持股與成品。
- 變更清單或持股時，直接在 GitHub 點開對應 CSV，按鉛筆、修改、Commit changes。執行器不會繼承 Mac 上的設定或紀錄。若已有自訂持股或查證資料，只移植對應 CSV，切勿複製整個舊安裝目錄。
- 要停用，點 Actions → BQM-20 Tech → 右側選單 → Disable workflow。更換 Discord 網址請更新同名 Secret。
- 未看到 Run workflow 時，確認 bqm.yml 位於預設分支的 .github/workflows，且 Actions 已啟用。若顯示 Invalid workflow file，請完整貼上原始純文字，保留空格縮排，不要加入 Markdown 符號。
- 若 Discord 失敗，檢查 Secret 名稱及網址，確認頻道未被刪除。若 test 成功但 preview 失敗，查看執行頁日誌及 Artifacts 中的 JSON。FinMind 或 Stock Analysis 可能限制雲端 IP 或變更資料格式，不能保證每日皆有完整資料。全部失敗時 send 會發出無法產報通知並標示失敗，部分失敗時只排名成功的股票。不要把缺資料視為看空訊號。
- 這是研究工具，未回測，不會替你下單。個人 GitHub 計畫、組織權限及用量可能影響執行與費用。

## 官方操作文件

- [GitHub Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- [手動執行](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [Discord Webhooks](https://support.discord.com/hc/zh-tw/articles/228383668)

## 清單與人工查證

CSV 使用 UTF-8，保留第一列英文欄名，每個代碼一列。建議用純文字編輯器。沒有持股或查證時保留標題即可。

- watch.csv 格式為代號、市場、名稱、產業。上市填 tpe、上櫃填 tpex。限四位數台股普通股，請勿加入金融、ETF 或不同幣別的標的。
- review.csv 依序填代號、查證日、治理無重大疑慮填 1、事件日、事件名稱、HTTPS 佐證網址、核心產品市占前三、三年平均毛利率高於同業中位數、技術壁壘、轉換成本或長約。末四欄查證屬實填 1，其他填 0。日期用 YYYY-MM-DD。網址可指向自己整理的佐證頁面，程式僅檢查格式。查證日限最近 30 天，事件限今日起 28 個日曆日內，作為約 20 個交易日的近似，須自行排除過期、取消或已反映的事件。下列只示範格式，請勿用假資料解鎖訊號。

       0000,2026-12-23,0,2027-01-08,法說會,https://example.org,0,0,0,0

- holdings.csv 依序填代號、首次成交日、實際平均成本、是否已減半（1 或 0）、原始停損價（選填）。例 0000,2026-12-22,100,0,95。出售後刪除該列。若有加碼請保留原始停損，以免向下放寬。持倉第一個交易日算第 1 日。每天以收盤價檢查 -5%、+8% 減半、+15% 清倉、到過 +8% 後從最高收盤回落 4%、滿 20 日出場。無法處理盤中觸價或追蹤券商成交，除權息、拆股及成本變化須另行確認。歷史資料僅約 200 日。股價跳空、滑價、稅費可能放大虧損。

## 評分與限制

每組五項等權。未經查證的定性欄位計零。缺關鍵行情或財報的股票跳過並記錄原因。門檻適用於報告日收盤，月線試算價不等於實際委託，不能因回測到月線就直接進場。

| 分類 | 滿分 | 五項條件 |
| --- | ---: | --- |
| 品質 | 25 | 五年平均 ROE ≥15%、三年平均 ROIC ≥15%、ROIC 減 WACC ≥5 個百分點、營益率 ≥15%、五年 EPS 全正 |
| 護城河 | 15 | 人工查核四項及五年毛利率高低差 ≤5 個百分點 |
| 財務 | 15 | 負債比 ≤50%、流動比 ≥1.5、三年度自由現金流皆正、利息保障 ≥10、三年營業現金流合計 ≥ 同期正淨利 |
| 估值 | 20 | 本益比低於五個年度末中位數、正 PEG ≤1.5、FCF 殖利率 ≥5%、DCF 折價 ≥20% |
| 成長 | 15 | 月營收年增 ≥15%、三個月合計年增 ≥10%、季 EPS 年增 ≥15%、季營業利益年增 ≥10%、季毛利率年增 ≥1 個百分點 |
| 動能 | 10 | 5日線高於20日線且20日線高於60日線、收盤站月線、Wilder RSI14 在 50～70、量比 ≥1.5、20 日報酬勝加權 |

同時要求至少 85 分、當日盤後、ROIC 高於 WACC、近四季 FCF 正、DCF 安全邊際至少 20%、月營收年增正、動能至少 6 分、事件與治理通過、20 日均成交額至少 1 億、收盤高於月線不超過 10%、五日漲幅不超過 15%。通過者優先，其餘依總分列為觀察。未填 review.csv 時每天照常排名，但不會顯示條件通過。

先前策略的 50/30/20 分批、個股上限 20%、同產業上限 40%、現金至少 20% 與月虧損 4% 暫停新倉由使用者管理。無帳戶餘額與交易流水，未自動判斷資金限制或重大消息。

行情及營收來自 FinMind v4，年報、季報、財務比率和 WACC 來自 Stock Analysis 公開表格。請遵守資料服務使用條款及額度。若遇 403、429 或欄位更改，請查看 JSON 並等待恢復。可在 GitHub 的 Actions Secrets 設定 FINMIND_TOKEN。價格採未還原日線。年度指標取完整會計年度，近期數值採最近四季。PEG 採近四季 EPS 年增率，五年 PE 為年度末樣本。缺利息保障數值時保守給零，未列少數權益按零處理。資料來源口徑、人工查證與估值假設會令分數和先前手算不同。

DCF 用近四季未槓桿自由現金流，前五年成長 5%，永續成長 2%，依各公司 WACC 折現，加淨現金、扣少數權益再除股數。JSON 的 stress 是 WACC 加 1 個百分點的試算。FCFF 非正或 WACC 不大於永續成長率時不通過。月線價與風控價向上取至有效跳動單位。DCF 並非一個月預測價。

資料來源 https://finmindtrade.com/ 、https://stockanalysis.com/ 、https://docs.discord.com/developers/resources/webhook 。
