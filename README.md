[README.md](https://github.com/user-attachments/files/36530397/README.md)
# Bravos 全策略動態回測儀表板（GitHub Pages 自動更新版）

**Idea by Tony, Made by Gemini**

本部署包讓你透過 **GitHub Pages + 免費 GitHub Actions**，每日香港時間上午 8:00 自動抓取 Yahoo Finance 最新美股收市數據、重算 `v4.4-P1 Core (+TB50+NoVR)` 每日訊號並更新 `index.html`，讓你的 **Google Sites 同一條連結** 每日自動顯示最新資料。

---

## 5 分鐘一鍵部署步驟

### 步驟 1：建立 GitHub Repository
1. 登入 [GitHub](https://github.com/)，按右上角 **+** → **New repository**。
2. 名稱可填 `bravos-dashboard`，權限選擇 **Public**（免費帳號使用 GitHub Pages 須設為 Public），按 **Create repository**。

### 步驟 2：上傳本資料夾全部檔案
1. 解壓縮 `bravos_github_pages_deploy.zip`，將 `bravos-dashboard/` 裡面的全部檔案（包括隱藏資料夾 `.github/workflows/daily-update.yml`、`index.html`、`data/`、`scripts/`）上傳至你的 Repo 根目錄。
   - 建議直接用 GitHub Desktop 或 `git push`，確保 `.github/workflows/daily-update.yml` 完整上傳（網頁拖放有時會忽略以 `.` 開頭的 `.github` 資料夾）。

### 步驟 3：啟用 GitHub Pages
1. 進入 Repo 的 **Settings** → 左側 **Pages**。
2. 在 **Build and deployment → Source** 選 **Deploy from a branch**。
3. **Branch** 選 `main`（或 `master`）、資料夾選 `/ (root)`，按 **Save**。
4. 等 1–2 分鐘後頁面頂部會出現你的專屬網址，例如：`https://<你的GitHub用戶名>.github.io/bravos-dashboard/`。

### 步驟 4：確認 GitHub Actions 自動排程權限
1. 進入 Repo 的 **Settings** → **Actions** → **General**。
2. 拉到底部 **Workflow permissions**，勾選 **Read and write permissions**，按 **Save**。
3. 點上方 **Actions** 分頁 → 選 **Daily Update Bravos Dashboard (08:00 HKT)** → 可按 **Run workflow** 立即測試一次（約 15 秒完成）。之後每日香港時間上午 8:00（`00:00 UTC`）會自動執行。

### 步驟 5：更新 Google Sites（從此以後同一條 link 自動更新！）
1. 打開你的 Google Sites 編輯器（`bravos20202026`）。
2. 在 `full-page-embed` 頁面中，改用 **嵌入 → 依據網址 (By URL)**，貼上步驟 3 取得的 `https://<你的GitHub用戶名>.github.io/bravos-dashboard/`，選「整頁」。
3. 按右上角 **發佈 (Publish)**。以後打開 `https://sites.google.com/view/bravos20202026/full-page-embed` 就會永遠自動載入最新版本！

