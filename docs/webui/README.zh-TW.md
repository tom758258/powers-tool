# Powers Tool WebUI

用於 Powers Tool 的 FastAPI 與靜態資源 WebUI adapter。

WebUI 是支援之直流電源供應器的廠牌中立產品介面。目前 Product 支援限於
[支援型號](../core/supported-models.zh-TW.md) 所記載的 Product-active scopes；
未知 live hardware 在 Core 中維持 fail closed。

此 README 涵蓋 WebUI 的行為、API、驗證與維護者指南。關於一般操作員的工作流程，請參閱 [WebUI 使用者指南](USER_GUIDE.zh-TW.md)。關於開發人員與 agent UI 變更的邊界，請參閱 [Web UI 變更規則](web-ui-change-rules.md)。

WebUI 與 CLI 是建立在共用 Core runtime 之上的平行產品介面。

WebUI 內建於單一 `powers-tool` 發行套件中，同時保留了 `powers_tool_webui` 的 import 邊界。它依賴共用的 `powers_tool_core` runtime 與發行套件的 `webui` extra。其前端由靜態的 `index.html`、`styles.css`，以及以 `app.js` 為 bootstrap／composition root 的原生 JavaScript modules 組成；執行或建置 WebUI frontend 不需要 bundler／npm build pipeline 或 Node toolchain。

## 前端模組職責

| 模組 | 職責 |
| --- | --- |
| `app.js` | Bootstrap 與整合層。 |
| `api.js` | 共用 JSON HTTP request/response 邊界。 |
| `execution-context.js` | 純 execution/workspace context。 |
| `state.js` | 初始 page-local state。 |
| `device-resource.js` | Device/Resource 與執行模式控制項。 |
| `command-catalog.js` | 指令分類與分類標籤，以及指令名稱／描述的 catalog key 組裝。 |
| `command-form.js` | 指令表單渲染、payload 建構、guidance、accessibility help 與參數限制。 |
| `command-params.js` | 用於建構表單的 command parameter descriptor definitions。 |
| `results.js` | Job-result summary 與 Workspace Result 呈現。 |
| `jobs.js` | Job HTTP 提交、SSE transport、Job History 狀態及呈現。 |
| `live-data.js` | Live Data 取樣、lifecycle 與通道呈現。 |
| `json-files.js` | 共用瀏覽器 JSON file picker 與下載 helper。 |
| `ramp-list.js` | 純 Ramp List 文件 materialization 與驗證。 |
| `trigger-list.js` | 純 Trigger List workspace 文件 materialization 與驗證。 |
| `sequence.js` | 透過明確 action-schema 相依性進行純 Sequence 文件正規化與編輯器序列化。 |
| `snapshot-restore.js` | Snapshot 與 Restore schema 驗證及 payload materialization。 |
| `basic-controls.js` | Basic 控制動作與 Live-readback 呈現。 |
| `electrical.js` | 依參數限制與型號額定進行的純電氣輸入限制計算。 |
| `command-support.js` | Command-support 與 channel-capability 呈現。 |
| `workflows.js` | 瀏覽器端 Ramp List、Trigger List、Sequence、Snapshot、Restore 編輯器及 JSON Load/Save orchestration。 |
| `dom_i18n.js` | 將 catalog translation 套用至 static DOM bindings。 |
| `theme_ui.js` | Theme preference 儲存、effective theme 選擇及 theme control 呈現。 |
| `i18n.js` | Locale 驗證、catalog lookup、English fallback 與 interpolation。 |
| `locale_ui.js` | 瀏覽器語言偵測、locale 偏好儲存、`<html lang>` 與 runtime 語言控制項。 |
| `locale_en.js` | English source catalog。 |
| `locale_zh_tw.js` | 維護中的 Traditional Chinese catalog。 |

表格未表達的模組邊界：`workflows.js` 在模組邊界間只接收自己使用的 state、
document helpers 與 application callbacks，文件 schema 仍由各自的 focused
document modules 擁有。`app.js` 維持 bootstrap 與 composition root；controller
factory 參數僅代表跨模組邊界提供的相依性，某個 controller 擁有的 helpers
彼此直接呼叫，不會繞回 `app.js` 路由。`device-resource.js` 私下擁有其
Device/Resource 與 execution-mode 呈現所使用的固定 state-indicator class
names 與 E3646A presentation model identifier。

Frontend tests 包含 native module-graph smoke，會在不改寫 import/export 的前提下匯入
真實的 `app.js` graph root。既有的 global compatibility harness 仍可用於更廣泛的
frontend 行為測試；它不取代 native graph 檢查。

## 套件與進入點 (Package And Entry Point)

WebUI 提供了用於本機 FastAPI 伺服器的 `powers-tool-webui` console wrapper，執行
`powers_tool_webui.server:main`；也提供用於 Windows GUI 啟動器的
`powers-tool-webui-launcher` console wrapper，執行 `powers_tool_webui.launcher:main`。

本機 shared PyInstaller onedir bundle 包含
`dist\powers-tool\powers-tool.exe`、
`dist\powers-tool\powers-tool-webui-launcher.exe`，以及 private
`dist\powers-tool\powers-tool-webui-host.exe`；三者共用
`dist\powers-tool\_internal\` 目錄。

Packaged Electron Desktop 使用 private
`powers-tool-webui-host.exe`。Source-mode Electron 透過 Python module
`powers_tool_webui._desktop_host` 啟動相同的 private host implementation。

`powers-tool-webui-host.exe` 維持 private，不是公開的 console entry point。
Shared bundle artifacts 與已安裝的 console wrappers 分開，不會重新命名或
取代任何 installed entry point。

Source-mode Desktop shell 是以 Electron 顯示現有 WebUI，不建立第二套 WebUI。
它以 repository root 的 `.venv` Python 啟動 private host（Windows 上為
`.venv\Scripts\python.exe -m powers_tool_webui._desktop_host`），因此請先依下方
「環境（Environment）」節準備含 `webui` extra 的環境；缺少該環境時 host 無法啟動。
接著從 repository root 執行：

```powershell
Set-Location .\desktop
npm ci
npm start
```

它會啟動 private Host，開啟初始 1920x1080 並依 primary display work area
進行 clamp，並遵循 WebUI 的 System、Light、Dark 主題偏好。允許多個
Desktop instance 供不同實體儀器使用，但不同 client 不可同時操作同一個
physical instrument resource。

## 內建說明

WebUI 會從本機 `/help/` route 提供內建 Help。Header 的 `Help` link 會在瀏覽器
中開啟目前 locale：English 使用 `/help/`，Traditional Chinese 使用
`/help/webui.zh-TW.html`。

在 Desktop shell 中，Help 會從外部交由系統預設瀏覽器
開啟。兩者使用的都是 Powers Tool 本機提供的同一套內建 Help。

Help HTML 是由維護中的 WebUI `USER_GUIDE` Markdown 與
[Supported Models](../core/supported-models.zh-TW.md) 文件生成。Generated HTML
只是 presentation output，不得視為另一份獨立維護的文件來源。

## 環境（Environment）

根目錄的 [README 安裝指南](../../README.zh-TW.md#安裝) 是 canonical setup
reference。WebUI runtime 可使用：

```powershell
uv sync --extra webui --locked --link-mode=copy
```

若要執行測試或 PyInstaller build，請使用：

```powershell
uv sync --all-extras --locked --link-mode=copy
```

## 在地化（Localization）

維護中的 locale 是 `en` 與 `zh-TW`；English 是 source 與 fallback locale。
Locale 只改變瀏覽器 presentation，runtime 切換不 reload，也不會建立 HTTP
request、Job、workflow action 或 EventSource side effect。

Machine values、API
schema、command IDs、model IDs、VISA resources、SCPI 與 raw diagnostics 保持
不變。Locale preference 使用獨立的 browser storage key
`powers-tool.webui.locale`；若 storage 不可用，WebUI 會安全 fallback，不影響
正常操作。

### 語言與外觀控制

Header 右上角提供「外觀」與「語言」兩個標示清楚的控制項。語言控制會顯示
目前 locale（`English` 或 `繁體中文`），accessible name 則描述切換目的地。
外觀控制會顯示目前的主題偏好，並依序切換 System、Light、Dark。主題偏好會
以一年的 `Max-Age` 儲存在 `powers-tool.webui.theme` cookie，並由 browser WebUI
與 Electron shell 共用。

System 模式遵循 `prefers-color-scheme`；Electron shell
會使用同一個 loopback cookie 同步 native window theme。選定的主題會套用至
WebUI 主要的 panels、cards、fields 與 status surfaces，不只改變頁面背景。

深色主題下，主要控制項、狀態文字，以及不可用或停用的控制項，會在深色
surface 上維持足夠辨識度。

## 用途

WebUI 轉接器圍繞 `powers_tool_core` 中共用的 Core runtime，提供本機 FastAPI 與瀏覽器介面。

WebUI 負責：

- 瀏覽器介面與 `src/powers_tool_webui/static/` 下的靜態資源，包含語言／主題呈現、
  支援裝置面板與 simulation panel 呈現。
- `src/powers_tool_webui/app.py` 中的 FastAPI 路由架構 (route shape) 與 Help／static 服務。
- `src/powers_tool_webui/commands.py` 中的 WebUI 指令分類、runtime-option 對應與
  Core 指令分派。
- `src/powers_tool_webui/jobs.py` 中的工作佇列、工作狀態、硬體鎖與 SSE 事件儲存。
- `src/powers_tool_webui/server.py` 中的本機伺服器進入點、
  `src/powers_tool_webui/launcher.py` 中的本機 Tkinter 啟動器行為，以及
  `src/powers_tool_webui/_desktop_host.py` 中的 private Desktop host。
- 面向瀏覽器的請求與回應序列化 (serialization)。
- 工作 (Job) 提交、工作狀態顯示與 SSE 事件呈現。
- 從唯讀 Core 操作衍生出來的 Live Data 顯示狀態。
- 資源掃描顯示與指令 metadata 的渲染。

Core 負責：

- SCPI 指令生成與儀器 I/O。
- Runtime 請求驗證與 dry-run 計畫。
- 輸出、保護、觸發、序列 (sequence)、斜坡 (ramp)、快照與還原行為。
- 安全限制與型號能力 (capability) 判定。
- Physical-model 與 nonphysical planning-profile metadata projections。
- 停止、取消、release/local (解除遠端/轉為本機)、關閉與清理行為。

WebUI 必須使用 Core 的公開 API，不可 import CLI 轉接器程式碼，也不可重新實作儀器行為。

## 工作參數接收（Job Parameter Admission）

`POST /api/jobs` 的 top level 只接受 `command`、`runtime`、`parameters` 與選用的
`artifacts`（空物件或 `null`）。未知的 top-level 欄位回傳 HTTP 400。`parameters` 會在 job 進入 queue 或
取得 hardware lock 前，由 Core-owned command contract 進行 admission。

WebUI 不會
自行維護 per-command allowlist、alias 或型別轉換；無效的 exact type、明確 null、
未知／不適用欄位與 alias conflict 回傳 HTTP 400，而不是 server error。通過 admission
的 canonical request 就是被 job 執行的請求。

## 執行

從 repository 根目錄：

```powershell
uv run python -m powers_tool_webui.server --host 127.0.0.1 --port 7999
```

開啟 `http://127.0.0.1:7999/`。

除非有刻意的原因需要將伺服器暴露給本機以外的網路，否則請保持 host 為 `127.0.0.1`。

已安裝的 Windows console wrappers：

```powershell
# FastAPI server console wrapper
.\.venv\Scripts\powers-tool-webui.exe --version
# GUI launcher console wrapper
.\.venv\Scripts\powers-tool-webui-launcher.exe
```

不帶指令列選項時，啟動器會在 `127.0.0.1` 上從 port `7999` 開始，最多嘗試
100 個 port，通常到 `8098`。自動啟動期間啟動器保持隱藏。啟動器會對每個候選
port 實際 bind server socket；
無論該 port 是被另一個 Powers Tool WebUI 或其他服務占用，都只會跳過，不會開啟
已存在的服務。

若作業系統拒絕 bind 該候選 port，例如 port 落在本機保留或排除的
TCP port 範圍內，也同樣會被跳過。新啟動的 WebUI 通過 `/api/health` readiness 後，
才會開啟瀏覽器，並顯示包含實際 URL、Running 狀態與 `Quit` 的精簡 Running 視窗；
port 設定與 `Start` 會隱藏。

啟動器的 `--port` 會要求固定 port；除非同時提供 `--auto-port`，否則不會
自動切換到其他 port：

```powershell
.\.venv\Scripts\powers-tool-webui-launcher.exe --port 9000
.\.venv\Scripts\powers-tool-webui-launcher.exe --port 9000 --auto-port
```

固定 port 衝突或 bind 被拒絕時，會回報選定 port、完成清理並以非零狀態結束，不會
改用其他 port 或開啟手動 port 視窗。加上 `--auto-port` 則明確從選定 port 開始嘗試
最多 100 個 port。只有所有自動候選都因 address-in-use 或 bind 存取被拒絕而無法使用
時，才會開啟完整 port fallback 視窗、回報嘗試過的範圍，並允許手動輸入其他 port；
`Start` 接著只嘗試該 port。

手動輸入的 port 若仍無法使用，fallback 視窗會保持開啟
並重新啟用 port 欄位與 `Start`；訊息會區分該 port 已被占用，或 bind 存取被拒絕。
成功的 fallback 重試會回到精簡 Running 視窗。自動候選不會超過 port `65535`。

其他非上述情況的 bind 失敗會立即停止自動選擇。Uvicorn 或 application 初始化失敗、
server thread 提前結束與 readiness timeout 也都是 fatal startup failures。啟動器會保留
原始錯誤細節、要求部分建立的 server 停止、關閉自己持有的 socket、短暫等待其 server
thread，並以非零狀態結束。

這些失敗永不重新開啟 manual port window，包括發生在手動
fallback retry 時。

啟動器保持視窗可用，讓 `Quit` 能停止其本機 Uvicorn server。`Quit` 會先請求取消作用中
的 WebUI jobs——包括 Live Data 以及 simulation／dry-run workflows——並等待它們完成
正常清理後才停止 launcher 擁有的 server。

若 job 清理或 server shutdown 逾時，啟動器
會保持開啟並回報 shutdown 未完成。精簡／fallback 的呈現方式不改變 port 選擇、startup
失敗分類、cleanup 或 process exit-code 行為。

本機 shared PyInstaller GUI artifact 是位於
`dist\powers-tool\powers-tool-webui-launcher.exe` 的獨立執行檔；它由同一份 launcher
implementation 建置，但不是上面安裝的 server wrapper。

## API

| 端點 | 用途 | 備註 |
| --- | --- | --- |
| `GET /` | WebUI 主頁 | 提供 `static/index.html`，資產 URL 帶版本參數。 |
| `GET /help/` | 內建 Help 首頁 | 英文 Help；其他 Help 頁面位於 `/help/*`（例如 `/help/webui.zh-TW.html`）。 |
| `GET /help/*` | 內建 Help 資產 | 產生的 Help 頁面與資產；不得手改產生的 HTML。 |
| `GET /static/*` | 內建靜態資產 | `src/powers_tool_webui/static/` 下的 JavaScript modules、`styles.css` 等檔案。 |
| `GET /api/health` | 伺服器與硬體鎖定狀態 | 見下方 `runtime_id` 說明。 |
| `GET /api/commands` | 可見指令 metadata 與 Core 衍生的型號 metadata | 頂層欄位見下表。 |
| `POST /api/jobs` | 提交指令工作 | Body：`command`、`runtime`、`parameters` 與選用的 `artifacts`（空物件或 `null`）。 |
| `GET /api/jobs/{job_id}` | 讀取目前工作狀態 | |
| `POST /api/jobs/{job_id}/cancel` | 請求取消 | |
| `GET /api/events?job_id=...` | 工作 SSE 串流 | 事件帶有 `id`、`event` 與 `data`。 |
| `POST /api/live` | 啟動實機唯讀輪詢 | 請求形狀見下。 |
| `GET /api/live/{job_id}/events` | 即時資料 SSE 串流 | |
| `POST /api/live/{job_id}/stop` | 停止即時資料輪詢 | |

不提供 FastAPI 互動文件路由：`/docs`、`/redoc` 與 `/openapi.json` 回傳
HTTP 404。API 參考請以本節與 contracts 為準。

`GET /api/health` 包含不透明的 `runtime_id`，在目前 WebUI JobManager
生命週期內保持不變，backend 重新啟動時會改變。用戶端不得沿用先前
runtime 的模擬讀回資料。其 `package` 欄位為轉接器識別碼
`powers-tool-webui`，`version` 則來自單一安裝的 `powers-tool` 發行套件。

### `GET /api/commands` 回應

回應包含下列頂層欄位：

| 欄位 | 內容 |
| --- | --- |
| `commands` | 24 個 WebUI 可見指令，以指令 ID 為鍵。每項含 `description`、`category`、`requires_confirm` 與 `disabled`（目前一律為 `false`）；`sequence` 另有 `max_steps: 250`。 |
| `physical_models` | Product-active 實體型號（canonical `model_id`、廠商／型號顯示名稱、通道、輸出控制範圍）。 |
| `planning_profiles` | 非實體規劃設定檔（例如 `generic-scpi`）及其指令支援；不會混入實體型號 map。 |
| `command_support_by_model_id` | 各型號指令支援，只以 canonical `model_id` 為鍵。 |
| `live_support_by_model_id` | 各型號精確 live-support projection，只以 canonical `model_id` 為鍵。支援裝置面板由此 map 與 `physical_models` 渲染。 |
| `channel_capabilities_by_model_id` | 各型號通道能力，只以 canonical `model_id` 為鍵。 |
| `electrical_ratings_by_model_id` | 各型號官方電氣額定，只以 canonical `model_id` 為鍵。 |
| `setpoint_ranges_by_model_id` | 各型號設定值程式範圍，只以 canonical `model_id` 為鍵。 |
| `parameter_constraints` | 共用數值參數限制（最小／最大值、step、單位、描述）。 |
| `output_affecting_commands` | 在 Real 模式需要實機寫入確認的指令 ID。 |
| `supported_devices` | 僅 system VISA 後端下正式開放的連線清單，每項含 `vendor`、`model` 與 `connections`。它不反映 PyVISA-py 選擇；面板的各後端檢視改由 `live_support_by_model_id` 衍生。 |

Physical metadata 直接由 Core projection 而來；WebUI 只負責隨 command
response 序列化。Evidence 與 private support metadata 不會被暴露。

可見範圍以外的指令根本不出現於 `commands`，不是被標記為停用。WebUI
不支援的指令（`doctor`、`log`、`validate-readonly`、`snapshot-diff`、
`hardware-report`）與未知指令名稱直接提交 `POST /api/jobs` 時，會同步以
HTTP 400 拒絕（`command is not supported by /api/jobs: <name>`）。隱藏的內部
指令（`list-resources`、`verify`、`measure`、`measure-all`、`read-status`、
`protection-status`、`output-state`、`readback`、`safety inspect`）同樣不列入
`commands`，因為 UI 透過掃描、即時資料、基本指令與診斷驅動它們；但它們仍可
經 `POST /api/jobs` 提交，並受相同驗證與支援閘門管制。

### 工作與即時資料請求 payload

`POST /api/jobs` 接受 `command`（字串）、`runtime`（物件）、`parameters`
（指令專屬物件）與選用的 `artifacts`（空物件或 `null`）。未知的 top-level 或
runtime 欄位回傳 HTTP 400。可接受的 `runtime` 欄位如下：

| Runtime 欄位 | 型別 | 預設／備註 |
| --- | --- | --- |
| `resource` | 字串或 `null` | Real 工作的 VISA resource；no-hardware 模式省略或為 `null`。 |
| `resource_alias` | 字串或 `null` | 傳給 Core 的選用 resource alias。 |
| `safety_config` | 字串或 `null` | 選用 safety-config 參照；瀏覽器 Real payload 送 `null`。 |
| `simulate` | boolean | `false`。 |
| `dry_run` | boolean | `false`。 |
| `backend` | 字串或 `null` | System VISA 為 `null`，PyVISA-py 為 `"@py"`；no-hardware payload 省略。 |
| `timeout_ms` | 整數 1–600000 | 省略時為 `5000`；瀏覽器 Real payload 明確送 `5000`。 |
| `log_scpi` | boolean | `false`。 |
| `confirm` | boolean | `false`；瀏覽器送其 page-local 實機寫入授權狀態。 |
| `serial_options` | 物件或 `null` | 選用 ASRL 覆寫：`baud_rate`、`data_bits`（整數或 `null`），`parity`、`flow_control`、`read_termination`、`write_termination`（字串或 `null`），以及 `stop_bits`（number、字串或 `null`；1、1.5 或 2）。瀏覽器空白欄位會省略。 |
| `serial_remote` | boolean | `false`；瀏覽器僅在勾選時送出。 |
| `serial_local_on_close` | boolean | `false`；瀏覽器僅在勾選時送出。 |
| `planning_model_id` | 非空字串或 `null` | Simulate／Dry-run 實體規劃身分。 |
| `planning_profile_id` | 非空字串或 `null` | Dry-run 規劃設定檔身分。 |
| `expected_model_id` | 非空字串或 `null` | Real 模式預期型號防護；自動偵測時省略。 |

瀏覽器在 `command-form.js` 的 `runtimePayload` 組裝這些 payload。Simulate 與
Dry-run payload 只含模式旗標、`confirm: false` 與規劃身分；省略 resource、
backend、timeout、序列埠設定與預期型號防護。

`POST /api/live` 接受 `{ "runtime": { ... }, "parameters": { "interval_ms":
... } }`，runtime 欄位同上。僅限 Real 模式且需要非空白
`runtime.resource`；Simulate 與 Dry-run 請求回傳 HTTP 400。
`parameters.interval_ms` 後端預設為 `1000`。瀏覽器開始監看輪詢送 `5000`，
指令後的一次性刷新送 `1000`。

實際執行的 Simulate 工作（非 Dry-run）中，受支援的寫入及 trigger 指令、
`readback`、`output-state` 與 `read-status` 可能在 Job Detail 與成功的
terminal SSE 結果中包含 `result.simulation_panel`。內容包含模擬 resource、
IDN、各 channel 的輸出狀態、設定值、量測值及可用的保護資訊。
欄位不存在表示該指令未提供 panel；`null` 表示補充讀回失敗，Job Detail
會附有 `simulation_readback_failed` 警告。這些結果均不代表已確認的實體
儀器狀態。Panel 是目前 backend runtime 內的模擬狀態快照，並非 Real Live Data 串流。

## Runtime 邊界 (Runtime Boundary)

WebUI 不會 import `powers_tool_cli`，也不會執行直接的 VISA 或 SCPI 操作。它會將 HTTP payload 對應到 core 的 `RuntimeOptions` 與請求物件，接著呼叫 `powers_tool_core.command_runner`。

真實硬體工作會由單一硬體鎖進行序列化。Simulate (模擬)、dry-run (預演)、離線 metadata 指令與 live-data 工作不會占用該鎖定。同步的 Core 操作會在 worker 執行緒中執行，因此 FastAPI 的事件迴圈能繼續提供 health、工作狀態、取消與 SSE 端點的服務。

Raw `/api/jobs` payload 使用 V2 runtime identity 欄位。Dry-run 只接受
`runtime.planning_model_id` 或 `runtime.planning_profile_id` 其中之一；simulator mode
只接受 physical planning ID。

Live execution 只接受選用的 `runtime.expected_model_id`。
Core 會查詢 `*IDN?`、解析 manufacturer 加 model，並在預期的 canonical model 不符時於
command-specific SCPI 前失敗；guard 永遠不會覆寫由 IDN 選出的 driver。

Dry-run 範例：

```json
{
  "command": "trigger-step",
  "runtime": {
    "resource": "USB0::FAKE::E36312A::INSTR",
    "dry_run": true,
    "simulate": false,
    "planning_model_id": "keysight-e36312a"
  },
  "parameters": {
    "channel": 1,
    "source": "bus",
    "fire": true
  }
}
```

### 型號識別

Legacy 的 `runtime.model_profile` 與 `runtime.model` 欄位會被拒絕。WebUI 不會從 fake
或 live-looking resource 字串推測 dry-run/simulate model；請使用 V2 planning 欄位或
deterministic SIM resource（例如 `USB0::SIM::E36312A::INSTR`）。

WebUI 的 live resource
支援由 scan/job IDN metadata 學習而來。瀏覽器提供 page-local 的 Real、Simulate 與
Dry-run execution modes；一律以 Real mode 重新載入，且絕不將 mode、identity 或 write
authorization 儲存於 browser storage。

Simulate 需要 canonical physical planning model；
Dry-run 接受 physical planning model 或 planning profile。No-hardware 請求會省略 live
resource、serial settings、expected-model guard 與 confirmation。

### 嚴格 JSON 驗證

Raw runtime 值採嚴格型別。Boolean 欄位只接受 JSON `true` 或 `false`；諸如 `"false"` 的
字串永遠無法滿足 confirmation 或啟用模式。Integer、string、identity 與 serial-option
欄位同樣會在 job 提交前驗證。

Raw `parameters.channel` 對支援的指令只接受 exact 正整數
JSON integer 或 exact `"all"`；boolean、float 與數字字串不會被轉型。Core-owned command
admission 會在建立 WebUI job 前拒絕缺少或衝突的 planning identity，以及格式錯誤的
restore/snapshot boolean。

未知指令與 `/api/jobs` 刻意不支援的指令也會在 job/task 建立
前同步拒絕。Physical model 選項與所有 model-keyed support/rating map 都由同一份 Core
Product-active metadata inventory 產生；`generic-scpi` 仍是獨立的 nonphysical planning
profile。

#### 快照文件要求

Snapshot Restore 僅接受 `schema_version: 2`、`kind: "powers-tool-snapshot"`，且分開記錄 reported 與 canonical resolved identity 的文件。Restore flags 及儲存的輸出／保護狀態均要求 exact JSON boolean。

快照的 `outputs`、`readback` 與 `protection_settings` 必須非空且包含完全相同的 channels；每個通道都要有一筆 protection record，即使選用值為 null。

Dry-run 的 `list-resources`、`verify`、`error`、`identify` 與 `measure` 診斷請求，
會在建立 job 前以 HTTP 400 拒絕。帶有 resource 的 `capabilities` 請求在 Dry-run
也會被拒絕；省略 resource 時仍可查閱靜態 model metadata，不會執行 VISA I/O。

Browser 與 raw WebUI jobs 一律使用 product support-policy mode。Validation-policy
runtime 欄位會被拒絕而非忽略。Frontend 的 enabled 狀態僅供 UX：Core 仍是最終由 IDN
選擇的 exact-scope authority，pending transport/backend scope 不是 product-open。

### 工作流程執行與停止

對 Ramp、Ramp List 與 Sequence，主要 Run 按鈕是有狀態的：
`Run`、`Starting...`、紅色 `Stop`、`Stopping...`，直到 terminal SSE event 確認作用中
job 已清除後才回到 `Run`。Stop 代表「停止作用中的 workflow 並安全關閉所有輸出」。

清理執行期間，UI 顯示 `Waiting for safe-off and cleanup`，並保持指令切換與 Live Data
硬體存取封鎖。SSE 中斷透過 job-status reconciliation 處理；正常完成不需要額外的
health/lock poll。

取消執行中的工作會先將其移至非終止狀態 `cancel_requested`。WebUI 會保留 `active_job_id` 與硬體鎖定，直到當前執行緒的 I/O 與 Core 的停止清理完成為止。只有在那之後，工作才會變成 `cancelled`；若清理失敗，則會變成 `failed`。已接受但尚未啟動的工作可立即變為 `cancelled`。

## 使用者介面 (UI)

靜態 UI 是單一直向堆疊的主控台，順序如下：

- 標頭：產品標題與外觀、語言、說明控制項；
- 裝置／資源區：執行模式／寫入授權 badge、裝置／資源摘要、支援裝置、
  裝置選項，以及 VISA 資源選擇器與掃描裝置；
- 即時資料區：開始／停止監看、WebUI／指令／即時狀態指示與各通道卡片；
- 基本指令面板：各通道直接設定值及輸出捷徑，含顯示更多指令切換；
- 進階指令 workbench（指令列加自動生成表單與工作流程編輯器），由該切換顯示；
- 作業結果歷程；
- 結果詳細資料：所選工作的原始 JSON。

沒有即時趨勢圖或即時表格；即時資料只以通道卡片呈現。

面向機器的指令 ID 保持 kebab-case（例如：`output-on`）。面向人類的 WebUI 指令名稱則使用空格與句首大寫 (sentence case)。

### 裝置與資源選擇

連線區域包含 **Supported devices（支援裝置）** 唯讀清單與 Device options（裝置選項）。在 Real 模式，Expected model（預期型號）預設為 Auto-detect（自動偵測），此時省略 `runtime.expected_model_id`；Auto-detect 使用連線儀器的 IDN 進行 live 操作。

選擇 `Require <model>` 會送出 canonical 的 `runtime.expected_model_id` 作為 live safety guard，並可在 metadata 存在時驅動前端指令、通道與額定規劃。Device / Resource summary 以 ` / ` 連接執行模式、VISA resource、偵測到（或回報）的型號、預期型號防護（`Auto-detect` 或 `Require <model>`），以及已評估的傳輸／後端範圍；範圍未知時顯示尚未評估訊息。Simulate 與 Dry-run 則顯示模式、規劃身分，以及 Real resource 是否保留但未使用。

被選擇的 model 永遠不會覆寫由 IDN 選出的 live driver；Core 仍是 setup/write SCPI 前 live mismatch 拒絕的 authority。Device / Resource 標頭會以 `Real · Writes locked` 或 `Real · Writes enabled` 顯示 page-local 的 write authorization 狀態；badge 不可互動，授權仍由 Device options 控制。

Real 模式下，非空白的 VISA resource 預設會為「當前 resource、expected-model guard 與偵測到 model」的組合建立 write authorization。Device options checkbox 可以在相同 context 下停用寫入。

選擇或輸入其他 resource、變更 Expected model、偵測到不同 model，或回到 Real mode 都會以預設啟用寫入建立新 context。沒有 resource 時 checkbox 停用且不存在授權。
工作或 Real 提交未結束時不能切換後端；即時資料監看與指令後的一次性即時資料刷新必須先停止並完成清理，沒有獨立的 Preview 控制項需要停止。切換成功會撤銷寫入授權，清除偵測身分、精確支援範圍、掃描結果、即時資料樣本與目前 Workspace 結果，並開始唯讀的身分評估。Resource、Expected model、序列埠設定、指令草稿與 Job History 會保留。新身分讀取後寫入授權仍維持鎖定，直到操作員再次啟用。較早 backend generation 的非同步 callback 不得更新目前連線。
支援裝置是唯讀的兩欄清單（型號與連線方式），由 `physical_models` 與 `live_support_by_model_id` 衍生，只顯示檢視中後端正式開放的連線方式，沒有廠商欄，也沒有可展開的指令或功能細節；待驗證項目不列入。面板開啟時以目前 Device options 後端為初始檢視，並有自己的 System VISA／PyVISA-py 檢視切換；切換檢視不改變 Device options 中實際用於工作的後端。PyVISA-py 的 Product 支援限於 E36312A 與 EDU36311A 的 TCPIP，個別待驗證功能仍停用。
Serial 欄位皆為選用；空白欄位會自 runtime payload 省略，不覆寫 VISA backend 或
Connection Expert 設定。

Read/write termination 欄位接受 `CR`、`LF`、`CRLF` 與 `NONE`
alias。`NONE`、空白或省略代表不套用 termination override。

Frontend command rail 可能為了操作員清晰度隱藏或停用不支援的 commands，但這僅是 UX。
直接提交 `/api/jobs` 仍會經過 WebUI backend validation 與 Core support gates，因此即使
呼叫端略過瀏覽器控制項，不支援的 model/command/mode 組合仍會被拒絕。

### 指令支援與可用性

瀏覽器會區分 profile support 與 exact Product-mode live availability。在真實資源回傳
capabilities 之前，commands 保持其 model-planning 行為，並顯示連線 scope 尚未評估。
在已經 Product-open 的 scope 上成功執行 resource-backed `capabilities`，或成功的真實
`identify` diagnostic，會加入 IDN 偵測的 model、正規化的 transport/backend scope，以及
per-command 的 exact status。

Diagnostic 路徑會在 expected-model guard 下讀取身分，但
不會開放 pending feature commands。Validated commands 維持可用；pending 或缺少的 exact
scopes 以不同原因顯示為停用，而 identity/status diagnostics 則明確屬於 policy-exempt。

更換 resource 會清除這個 exact context，直到對新資源讀取 capabilities 或 identity。

若成功的 `identify` 或 `verify` diagnostic 偵測到未知或已移除的 model，diagnostic 結果
仍然可用，但其 support projection 為 unevaluated 且不含任何 command availability。這個
中性結果會清除過期的 exact context，也不啟用 Generic fallback；一般 model-aware live
commands 仍 fail closed。

Expected-model mismatch 仍會在附加選用支援 metadata 前使
diagnostic 失敗。

exact context 已知時，Device / Resource summary 的最後一段顯示已評估的
transport/backend scope（例如 `USB / System VISA`）；不顯示
validated/pending/unavailable 指令計數。

Pending
metadata 只在實際 runtime transport/backend 符合某個已註冊 pending scope 時出現。WebUI 維持 Product-only。

Device options 為所有 Real 工作、Scan、Identify 與 Live Data 選擇 System
VISA（預設，`runtime.backend: null`）或 PyVISA-py（`runtime.backend: "@py"`）。
No-hardware payload 省略 backend 設定。System VISA 明確載入 IVI，永不 fallback
到 PyVISA-py。沒有 validation mode。

這些顯示與停用控制項都是 UX；
Core 在 IDN 後的 exact-scope gate
仍是 authority。

安全的 Core projection 也可以為 exact scope 包含附加的 `sequence_action` 與
`trigger_source` inventories。這些 entries 只暴露狀態與 Product availability，不暴露
evidence 或內部 notes。

Projection contract 是 schema version 2：已評估的 physical
結果使用 canonical `model_id`；unevaluated diagnostics 則將回報的 manufacturer/model
與可為 null 的 resolved `model_id` 分開。

Projection 永不暴露 evidence IDs、歷史路徑、
checksums 或 private evidence notes。由於文件與 trigger request 在執行時才選擇 feature，
command rail 維持 command-level，不會因為另一個未來 feature 是 pending 就全域停用某個
command。

Core 會在 IDN 之後、feature-specific SCPI 之前驗證實際 normalized request
features。

Product model selector 只包含 Product-active models。Candidate、catalog-only 與
de-scoped models 不是瀏覽器 runtime 選項；目前沒有任何 candidates。WebUI 維持
Product-only，不提供 candidate bootstrap 控制項，也不提供 validation selector。

純 offline utilities 與 identity/status diagnostics 分類不同。它們不代表 Product-open
live commands，也不會被描述為 policy-exempt 的硬體 diagnostics。

### 基本設定值與輸出控制

`set` 指令在 Basic command 與 Commands 中接受設定電壓 (Voltage)、電流 (Current) 或兩者。空白的設定點欄位將自工作 payload 中被省略，且在 Core 中不被改變；Live Data/readback (讀回) 仍是獲取儀器完整設定點狀態的來源。

Voltage 是輸出電壓設定點，Current 是輸出電流限制／電流設定值（適用於 E36312A、
EDU36311A 與 E3646A）。`/api/commands` 為這些 active models 提供官方 setpoint
programming-range metadata。

E3646A 的 metadata 對 LOW/P8V 與 HIGH/P20V 是 range-
dependent；目前的 WebUI 不會依該 metadata 新增 range selector。Browser constraints 與
hints 只是 UX，backend Core validation 仍是 authority。

此 metadata 不引入硬性小數位數
拒絕或靜默的四捨五入／截斷。
Basic output 控制項依最新 Live Data 顯示下一個動作：最新狀態為 OFF 或未知時顯示開啟（Turn on），為 ON 時顯示關閉（Turn off）；ALL 控制項使用全部開啟／全部關閉（Turn all on／Turn all off）。亮起狀態與 `aria-pressed="true"` 反映最新 ON 讀值。通道狀態未知時，按鈕仍顯示開啟（Turn on），`aria-label` 標示輸出狀態未知（`title` 亦同，除非被不支援、鎖定或動作狀態取代）；不顯示 `UNKNOWN` badge，未知不代表已確認 OFF。ALL 控制項除非每個支援的輸出都已知為 ON，否則顯示全部開啟（Turn all on）；其 `aria-label` 與 `title` 會標示並非所有輸出皆為 ON，或一個或多個輸出為 OFF 或狀態未知，但 E3646A 全域控制項在全域狀態未知時，`aria-label` 標示輸出狀態未知。
E3646A 使用一個全域輸出開關：其 CH1 與 CH2 輸出控制項會停用並標示由 ALL 控制，而它們
的 Voltage、Current 與 Set 控制項保持獨立。

readback 未知時 E3646A ALL 控制項仍可用並
送出 output-on；指令後的硬體狀態顯示仍由新的 Live Data 決定。

Live Data 狀態列對 WebUI 狀態 (WebUI State)、指令狀態 (Command State) 與實機狀態 (Live State) 使用 LED 指示燈。指令狀態回報 WebUI 的指令路徑是否空閒以接受真實硬體工作；它反映的是 WebUI 的硬體 I/O 鎖定，而非儀器內部的狀態暫存器。實機狀態則維持與真實 Live Data 讀回及指令執行後的一次性更新綁定。

### 工作流程編輯器

前端保留一個工作 SSE 控制器與一個即時資料 SSE 控制器。
Ramp List 使用專屬的區段卡片 (segment-card) 編輯器，具備版本化 JSON 載入/儲存功能。
它可載入 v2/v3/v4/v5，儲存時一律使用 strict v5，明確包含 `enable_output`、
`loop_count` 與每個 Segment 的 `channels`（即使 Loop 關閉也會儲存有效值 `1`）。

每個 Segment 可依目前型號 metadata 選擇不同通道組合；All 會儲存為明確的 canonical
channel list。編輯器最多支援 10 個有序區段，並在送出前檢查所有所選通道的支援、
額定值與 protection-trip 狀態。
Sequence (序列) 使用可折疊的步進卡片搭配 JSON 載入/儲存，在 WebUI 中最高支援
250 個步驟。

它可載入 v1 並視為單次執行，儲存與執行時使用 strict v2：
`{"version": 2, "loop_count": N, "steps": [...]}`，且永不序列化內部的 camel-case
狀態名稱。CLI 與 Core 不受 WebUI
250-step UI 限制。

對 Ramp 與每個 Ramp List segment，`Wait between steps (ms)` 只在非最終 voltage step
之後套用；Ramp List 的 `Wait after final step (ms)` 在最後一個 voltage step 之後、該
segment 完成之前套用。

工作結果 (Job Result) 歷程記錄預設為展開，且可以折疊或清除而不影響結果詳情 (Result Detail)。

### 脈波工作流程

Cycle Output 提供可選的完成脈波 (finished pulse)。Ramp 的 Pulse timing 選項為
None、Every step、Ramp complete 或 Loop complete；Ramp List 的選項為 None、
Every step、Segment complete 或 Loop complete。

Sequence 只有既有的 per-Step
`trigger-pulse` action，沒有 top-level completion pulse。
多通道 Ramp List 的 Every-step 與 Segment-complete 每次只發一個脈波，內部使用該
Segment 第一個 canonical channel；Loop-complete 使用最後一個 Segment 的第一個
canonical channel。使用者不需要也不能設定此 trigger channel。

#### Ramp 通道選擇

Ramp 的 Channel selector 會依目前型號 metadata 動態顯示單一通道、通道組合與
All。單一選項送出 `channel`；組合與 All 送出明確、canonical 的 `channels` 清單。
所有所選通道共用相同 Ramp 參數，並以 lockstep logical steps 前進。

全寬的多通道提示只會在選取通道組合或 All 時顯示於 Channel 與 Current 下方；選取
單一通道時不會保留空白提示列，其餘 Ramp 參數會維持雙欄對齊。
Ramp 表單的欄位順序為 Enable output、Enable loop、Channel/Current、Ramp setpoints
與 Pulse timing。

Ramp List 將 Enable loop 放在 Auto-enable output for each channel 與
Pulse timing 之間。Sequence 將 Enable loop 放在 toolbar 與 Step 1 之間；
Create snapshot 沒有 Loop 狀態。

Loop count 僅在啟用時 inline 建立，預設為 2，接受
2 到 10,000 的整數。

#### 迴圈限制與進度

Ramp、Ramp List 與 Sequence 支援有限 Loop。Loop 啟用時，count 必須是 exact integer
`2..10000`；關閉 Loop 時 effective value 為 `1`。Core 最多接受 1,000,000 個
logical execution units，超過 100,000 時 adapter 會顯示 long-running warning；
工作會透過現有 Job/SSE stream 發布整數百分比進度。

結果 detail 最多保留前 100
與後 100 筆執行細節，並附加 truncation metadata，但 aggregate counters 仍涵蓋
完整執行。關閉 Loop 會移除該欄位、使 effective value 變為 1，並將已選的
Loop-complete pulse 重設為 None；Loop 關閉時該選項停用。

無效的已啟用 Loop count 會在
編輯器重新渲染時保持可見，並讓 `Run` 與 `Save` 維持停用，直到修正或明確關閉 Loop。
若 Ramp List 已選擇 Loop-complete timing，無效草稿會暫時停用該選項但不清除選擇；
修正 count 後立即恢復選項與選擇。

#### 脈波支援與安全

脈波的後面板腳位與輸出通道相互獨立，並且僅限 E36312A。當已知所選資源確定是其他型號時，這些控制項會停用。身分未知時，脈波詳情仍可設定，但 `Run` 會被封鎖並顯示
E36312A planning/support 指引，直到選擇或偵測到合適的 model。Cycle Output 與 Ramp 中的脈波詳情欄位僅在脈波選項啟用後顯示。

後面板腳位欄位提供所有有效腳位組合的選擇器，包含 All。Ramp 與 Ramp List 每一步驟的脈波接受額外的零毫秒延遲。

Ramp List 在 E3646A context 會於自動啟用輸出附近顯示提示。由於 E3646A 的輸出啟用
是全域控制，Core 會先為清單中會使用到的每個通道寫入第一組安全設定值，再一次啟用
全域輸出。

工作流程的完成脈波是軟體排程的後續動作 `*TRG` 脈波，而非原生的 LIST 執行。它們會短暫修改並還原觸發/後面板腳位設定，且全域的 `*TRG` 可能會影響其他已經 arm 的 BUS 行為。Sequence Trigger pulse 的 `Leave configured` 僅控制這些設定是否在脈波後被還原；它不會讓脈波觸發保持 armed 狀態，且可能影響後續的 Sequence 步驟或其他 BUS 觸發。

### 觸發執行

Trigger Fire 會對每個已經 arm 的 BUS 觸發發送全域 `*TRG`。其 Abort 目標通道僅在啟用 Wait complete 時才需要，並只在全儀器範圍的完成等待發生逾時或被中斷時使用。

對於 Trigger Step 與 Trigger List，Immediate 會在發送 `INIT` 時啟動，因此 Fire now 會被清除並停用。BUS 的 Wait complete 需要在同一個指令中使用 Fire now。沒有 Wait complete 就啟動的 LIST 需要 Leave configured；請選擇 Wait complete 以便在完成後還原，或是選擇 Leave configured 進行非同步執行。

### Trigger List 工作區

Trigger List 使用專屬的三通道工作區編輯器。每個通道保有自己的計數以及 1 到 100 個步驟列，包含 Voltage、Current、Dwell、BOST 與 EOST。Run 僅提交所選的通道。Load/Save 使用嚴格的 `powers-tool-trigger-list-workspace` 版本 1 JSON，並儲存所有三個通道草稿及共用控制項。啟用的 BOST/EOST 步驟列需要有 LIST 輸出腳位。

當選擇了 Wait complete 且關閉 Leave configured 時，完成後會寫回執行前的 Trigger 設定與 LIST 表格。執行中的表格在還原前可能會短暫可見。選擇 Leave configured 可保留新表格與 Trigger 設定。
Live Data 樣本包含已解析的型號身分及各通道的 OVP/OCP 觸發狀態 (trip state)。

有效的 Live Data 型號能修復所選資源的指令支援快取；缺乏型號的結果不會取代已知的型號。
PSM-2010 的 CH1 卡片會額外顯示目前實際 LOW/HIGH 輸出檔位的唯讀 badge。尚未知或尚未取得資料時顯示 `--`；其他型號不顯示此 badge。

最新、明確的通道觸發狀態會針對該通道的直接輸出指令加入 WebUI 軟體保護 (soft guard)。過時或未知的觸發狀態則不會加入保護。Safe/off 及復原指令仍然可用。

指令被分類到 Output (輸出)、Output Workflows (輸出工作流程)、Protection (保護)、Trigger (觸發)、Snapshot (快照) 以及 Advanced Diagnostics (進階診斷)。Clear Protection (清除保護) 位於 Protection 下方，且依然需要明確確認。

已觸發的通道卡片可開啟並自動填寫表單，而不會直接執行。Clear Status / Errors (清除狀態/錯誤) 是分開的，並且不會清除 OVP/OCP 保護鎖存器 (latches)。

進階診斷提供了 Clear Status / Errors、Get capabilities、Read device information 以及 Read errors。Workspace 會為每個完整執行 context 保留最新的成功結果：Real 包含
resource、Expected Model guard 與解析後的 canonical identity；Simulate 與 Dry-run 則
包含其 physical planning model 或 planning profile。

Result Detail (結果詳情) 保留完整的原始工作 payload。Read errors (讀取錯誤) 會將儀器錯誤佇列中每個回傳的條目移除。

## 限制

不屬於 WebUI 可見範圍的指令不出現於 `/api/commands`，不是在該處被標記為停用。
直接以 `POST /api/jobs` 提交 WebUI 不支援的指令（`doctor`、`log`、
`validate-readonly`、`snapshot-diff`、`hardware-report`）或未知指令名稱會回傳
HTTP 400。隱藏的內部指令不列入指令列，但仍可在相同閘門下經 `/api/jobs` 提交
（見 [API](#api)）。預設情況下，此套件不會執行任何硬體測試。
Model feature-lock policy 也適用於直接的 `/api/jobs` 提交：EDU36311A 的
trigger/native LIST 與 snapshot/restore jobs、E3646A 的 protection/trigger/native
LIST/snapshot/restore 與 completion-pulse jobs，以及不支援的 E3646A sequence step
types，都會在 backend/Core 邊界被拒絕。

Live validation evidence 由 CLI suite artifacts 記錄，不是由瀏覽器 selector 建立。
WebUI 只顯示目前 policy 的安全 Core projection，不暴露 evidence paths，也不提升狀態。
Suite 名稱是 CLI live-validation 的 evidence 分組，由
`scripts/_validation_helpers.ps1` 的 validation target profiles 定義、由
`scripts/live-cli-check.ps1` 執行；不會開放 feature family 中的所有指令。Core 要求 exact 的 canonical
`model_id`、command、transport、backend 與 required-feature scope；缺少與
pending scope 都 fail closed。權威的目前指令清單是
[Product LIVE exact-scope matrix](../core/supported-models.zh-TW.md#product-live-exact-scope-matrix)。

WebUI 的隱藏或停用仍僅是 UX；backend/Core 拒絕才是不受支援直接提交的安全邊界。

WebUI expected-model 欄位只是 safety guard 與 planning hint，不會改變由 IDN 選出的
live driver，也不會讓瀏覽器開啟不同的連線類型。目前已記錄的開放狀態以 connection 為範圍；
只有 Core exact matrix 中的 commands 開放：

- E36312A USB + system VISA
- E36312A LAN + system VISA 或 pyvisa-py (`@py`)
- EDU36311A USB + system VISA
- EDU36311A LAN + system VISA 或 pyvisa-py (`@py`)
- E3646A ASRL / RS-232 + system VISA
- PSM-2010 ASRL / RS-232 + system VISA

這些連線上只開放 Core product matrix 中明確的 commands。E3646A 與 PSM-2010 仍限於
ASRL / RS-232 + system VISA；兩者的 USB 與 LAN 路徑不在目前 scope 內。PSM-2010 開放
Core Product matrix 中確切的 23 個 model-aware commands，涵蓋 setpoint／output、
protection、snapshot／restore、ramp 與 software-sequence workflows。該計數是 Core
matrix 範圍，不是 WebUI 可見指令數：其中包含 WebUI 不支援的指令（`log`、
`doctor`、`validate-readonly`）與隱藏的內部指令（`measure`、`readback` 等），因此
WebUI 可見且正式開放的集合較小；WebUI 能執行什麼以 `/api/commands` 與
exact-scope matrix 為準。PSM-2010 的 Powers Trigger commands 仍不支援。

| Model | USB | LAN | ASRL / RS-232 |
| --- | --- | --- | --- |
| E36312A | accepted exact commands | accepted exact commands | N/A |
| EDU36311A | accepted exact commands | accepted exact commands | N/A |
| E3646A | not current scope | not current scope | accepted exact commands |
| PSM-2010 | not current scope | not current scope | accepted exact commands |

`full` 不是獨立的 suite：`scripts/live-cli-check.ps1` 會把它展開為該 target 在
`scripts/_validation_helpers.ps1` profile 中的全部 suites。目前各型號的 `full`
組成為：

- E36312A（`keysight-e36312a`）：`readonly`、`output`、`protection`、
  `snapshot`、`trigger-list`、`software-sequence`。
- EDU36311A（`keysight-edu36311a`）：`readonly`、`output`、`protection`、
  `software-sequence`。
- E3646A（`keysight-e3646a`）：`readonly`、`output`、`software-sequence`。
- PSM-2010（`gw-instek-psm-2010`）：`readonly`、`safe-state`、`output`、
  `protection`、`snapshot`、`software-sequence`。

未列在某型號下的 suite 不屬於該型號的 `full` 集合。哪些 feature families
維持停用由[支援型號](../core/supported-models.zh-TW.md)文件與其 exact-scope
matrix 定義，不是由 suite 組成定義。

## 測試

```powershell
uv run python -m pytest tests/webui -q -p no:cacheprovider
```

焦點指令分類與工作接收驗證：

```powershell
.\.venv\Scripts\python.exe -m pytest tests\webui\test_webui_api_jobs.py -q -p no:cacheprovider
```

WebUI 工作測試（`tests/webui/test_webui_api_jobs.py`）包含 Core → WebUI 指令分類
drift guard，確保 `COMMAND_CONTRACTS` 中的所有正式 Core 指令皆明確劃分於
`SHARED_CORE_COMMANDS` 或 `WEBUI_UNSUPPORTED_COMMANDS`，防止無聲遺漏或重疊。

焦點啟動器與套件驗證：

```powershell
.\.venv\Scripts\python.exe -m pytest tests\webui\test_launcher.py tests\webui\test_webui_import.py tests\core\test_distribution_metadata.py -q -p no:cacheprovider
```

編輯 WebUI JavaScript 後，請另外執行：

```powershell
git ls-files 'src/powers_tool_webui/static/*.js' |
    ForEach-Object {
        node --check $_
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    }
```

此迴圈涵蓋所有 static JavaScript modules，與
[Web UI 變更規則](web-ui-change-rules.md) 的要求一致。

在可行的情況下，進行更廣泛的無硬體驗證：

```powershell
uv run python -m pytest tests -q -p no:cacheprovider
```

從上述 locked development environment 建置本機 shared Windows onedir bundle。
PyInstaller 由 `dev` extra 提供，不需要另外安裝：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_bundle.ps1
```

建置完成後，請確認 shared bundle launcher 能回報套件版本：

```powershell
.\dist\powers-tool\powers-tool-webui-launcher.exe --version
```

數字欄位限制來自共用的[指令參數契約](../contracts/commands-parameter-contract.md)。在辨識出資源型號後，UI 會套用已驗證的官方獨立通道直流輸出額定值，並對已知超出額定的請求停用「Run」。未知的型號不會套用憑空發明的限制；Core 仍具有最終決定權。

## 文件導覽

- [WebUI 使用者指南](USER_GUIDE.zh-TW.md)：面向操作員的 WebUI 使用指南。
- [WebUI README](README.zh-TW.md)：此份有關 WebUI 行為、API、驗證及維護者的指南。
- [Web UI 變更規則](web-ui-change-rules.md)：面向維護者與 agent 的 UI 變更規則。
- [在地化契約（Localization Contract）](localization-contract.md)：維護中的瀏覽器
  在地化與 presentation-only runtime contract。
- [支援型號](../core/supported-models.zh-TW.md)：支援裝置面板與指令列背後的
  Product 支援矩陣與精確 live scopes。
- [Help 維護說明](../help/README.md)：內建離線 Help 如何由維護中的 Markdown
  來源產生與同步。
- [Contracts](../contracts/)：約束上述 API 與 payload 形狀的共用
  CLI／WebUI／worker contracts。
