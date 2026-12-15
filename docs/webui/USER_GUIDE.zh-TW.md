# Powers Tool WebUI 使用者指南

本指南供使用已建置 WebUI 啟動器或 Electron Desktop 應用程式的操作員使用，
說明支援之直流電源供應器的正常產品操作、畫面工作流程與安全行為。Powers Tool
的架構不綁定特定廠牌；目前硬體支援範圍以 [支援型號](../core/supported-models.zh-TW.md)
所記載的 Product scopes 為準；未知或未註冊的 live hardware 會 fail closed。

## 選擇操作介面

Windows Release 提供三種操作入口。Browser WebUI 與 Desktop 顯示相同的 WebUI；不要讓不同程式同時控制同一台實體電源供應器。

| 程式 | 用途 |
| --- | --- |
| `powers-tool.exe` | CLI 指令、腳本與自動化。 |
| `powers-tool-webui-launcher.exe` | 在本機瀏覽器使用 WebUI。 |
| `Powers Tool.exe` | 以桌面視窗使用相同的 WebUI。 |

本指南介紹 Browser WebUI 與 Desktop。若要使用命令列，請啟動 `powers-tool.exe`，並使用其內建 `user-guide` 命令開啟說明。`powers-tool-webui-host.exe` 是 Desktop 內部 Host，並非另一種操作入口。

## 啟動 WebUI

使用本機 shared onedir build 時，請雙擊 bundle 中的 WebUI 啟動器：

```text
dist\powers-tool\powers-tool-webui-launcher.exe
```

若要從 PowerShell 確認本機 bundle launcher 版本：

```powershell
.\dist\powers-tool\powers-tool-webui-launcher.exe --version
```

正式 Windows release 內含的 Electron Desktop 應用程式，請參閱下方的
「Desktop 應用程式」章節。

### Port 選擇與啟動

| 啟動選項 | 行為 |
| --- | --- |
| 不帶選項 | 在 `127.0.0.1` 從 `7999` 開始，最多嘗試 100 個 port，通常到 `8098`。 |
| `--port 9000` | 使用指定 port，不自動切換。 |
| `--port 9000 --auto-port` | 從指定 port 開始自動選擇。 |

未加上 `--auto-port` 時，固定 port 不會自動切換。

每個自動候選 port 都透過實際 bind 測試。啟動器略過已被占用或 Windows 拒絕 bind 的 port，不會開啟已存在的服務。自動選擇期間視窗保持隱藏，新啟動的 WebUI 通過 `/api/health` readiness 後才開啟瀏覽器。精簡 Running 視窗顯示實際 URL、Running 狀態及 `Quit`；port 設定及 `Start` 隱藏。

從 PowerShell 啟動：

```powershell
.\dist\powers-tool\powers-tool-webui-launcher.exe --port 9000
.\dist\powers-tool\powers-tool-webui-launcher.exe --port 9000 --auto-port
```

### 啟動失敗

| 情況 | 結果及處理方式 |
| --- | --- |
| 所有自動候選 port 都無法使用 | 開啟手動 port 設定視窗；輸入其他本機 port 並點擊 `Start`。手動 port 不可用時保留視窗供重試；成功後回到精簡 Running 視窗。 |
| 固定 port 無法使用 | 回報選定 port、完成清理並以非零狀態結束，不開啟手動設定視窗。 |
| 其他 bind、startup、application、server exit 或 readiness error | 保留原始錯誤細節、完成清理並結束，不開啟手動設定視窗。 |

視窗呈現不改變 port 選擇、啟動失敗、清理或結束狀態的行為。

如果瀏覽器沒有自動開啟，請先開啟啟動器顯示的實際 URL。若實際使用預設 port，
該 URL 會是：

```text
http://127.0.0.1:7999/
```

WebUI 執行於與儀器連接的同一台 Windows 電腦上。它是一個本機工具，而非雲端服務。關閉瀏覽器分頁並不一定會停止伺服器；使用完畢後，請使用啟動器中的 `Quit`。

## 內建說明

請點擊右上角的 Help（說明）連結，在瀏覽器中開啟內建 Help。在 Desktop shell 中，Help
會從外部交由系統預設瀏覽器開啟。Help 由同一套 Powers Tool WebUI 在本機提供，
不需要外部文件網站。English WebUI 會開啟 English Help；Traditional Chinese
WebUI 會開啟 Traditional Chinese Help。兩者使用的都是 Powers Tool 本機提供的
同一套內建 Help。

## Desktop 應用程式

### 啟動 Desktop 應用程式

正式 Windows release 包含 Electron Desktop 應用程式。啟動方式如下：

1. 解壓縮帶版本號的 Windows release ZIP。
2. 開啟解壓後的 application directory。
3. 啟動 `Powers Tool.exe`。

Desktop 會自動啟動並管理 private local WebUI Host，等候 local WebUI ready
後才顯示 Desktop 視窗。您不需要選擇 port、先啟動 browser-oriented WebUI
launcher、手動啟動 private host，或使用 browser 開啟主要 Desktop 介面。

Release 中包含幾個相關的 executable：

- `Powers Tool.exe` 是 Desktop 應用程式，也是 Desktop 使用者的正常入口。
- `powers-tool-webui-launcher.exe` 啟動 browser-oriented WebUI launcher。
- `powers-tool-webui-host.exe` 是由 Desktop 管理的 private host，請勿手動啟動。

### Desktop 與 WebUI

Desktop 顯示相同的 Powers Tool WebUI。一般畫面、命令、工作流程、語言行為、
安全規則、live 支援行為與儀器限制都相同。Desktop 啟動後，請使用本指南後面的
共用 WebUI 說明，例如「首次使用」、「資源掃描」、「即時資料」與「基本命令」。

Desktop 視窗會在 primary display work area 足夠時以 1920x1080 為目標大小；
如果可用 work area 較小，視窗會限制在該範圍內，因此 1920x1080 不是保證的固定大小。

### Help、語言與外觀

需要內建 Help 時，請使用右上角的 Help（說明）控制項。瀏覽器 WebUI 會在 browser
context 中開啟 Help；Desktop 會將本機 Help 從外部交由系統預設瀏覽器開啟。兩者
使用的都是 Powers Tool 提供的同一套本機 built-in Help。

Desktop 使用與瀏覽器 WebUI 相同的 Language（語言）控制項與 localized interface。
請使用該控制項選擇 `English` 或 `繁體中文`；Desktop 沒有獨立的語言設定。

Desktop 也使用相同的 System（系統）、Light（淺色）與 Dark（深色）外觀偏好。Electron 視窗主題
會遵循所選的 WebUI 偏好；選擇 System（系統）時則遵循作業系統的外觀設定。Desktop
沒有獨立的外觀設定。

### 多個 Desktop instance

可以使用多個 Desktop instance 操作不同的實體儀器。不同 client 或 instance
不得同時操作同一個 physical instrument resource。執行命令前，請確認所選資源
屬於預期的儀器，且沒有被其他 client 使用。

### 關閉 Desktop 應用程式

完成操作後，請正常關閉 Desktop 視窗。Desktop 會要求 private WebUI Host 進行
graceful shutdown，並讓進行中的清理作業完成；關閉不保證會立即結束。

如果 Desktop 顯示 `Cleanup is not complete.`，請先保持應用程式開啟並查看顯示的
詳細資訊。待清理作業可以完成後，再重新關閉應用程式。儀器清理可能仍在進行時，
不要反覆強制終止 Desktop 或 private host。

### Desktop 啟動與關閉問題

如果 Desktop 顯示 private host 無法啟動，請確認 release 已完整解壓縮，並且是從
解壓後的 application directory 啟動 `Powers Tool.exe`。請勿將手動啟動 private
host 或 browser launcher 當作 workaround。

如果 Desktop 顯示 local connection 無效、無法載入本機 WebUI，或 backend 意外
結束，表示 Desktop 無法建立或維持本機 WebUI。請記下訊息，等候任何清理作業完成
後再關閉或重試 Desktop，然後重新啟動 `Powers Tool.exe`。如果在完整的 release
directory 中仍持續發生，請將顯示的訊息提供給支援窗口。

## 瀏覽器語言

主介面右上方提供 Appearance（外觀）與 Language（語言）兩個控制項。語言按鈕會顯示
目前 locale：English 顯示 `English`，繁體中文顯示 `繁體中文`；accessible name
則描述點擊後要切換到的語言。

切換會在 runtime 立即生效，不需要 reload page，並保留目前頁面狀態，包括：

- Execution mode（執行模式）；
- 資源與身分選擇；
- 命令表單；
- 工作流程編輯器；
- Job History 與 Job Result（作業結果）；
- Result Detail（結果詳細資料）；
- Live Data（即時資料）顯示狀態。

語言切換只改變瀏覽器 presentation，不會建立 HTTP request、Job 或 workflow
action，也不會建立、停止或以其他方式影響 EventSource。

### 外觀

外觀控制會顯示目前的 System（系統）／Light（淺色）／Dark（深色）主題偏好，點擊後依序切換至下一個
偏好。System 會遵循作業系統的外觀偏好。選定的偏好會保留供日後正常使用 WebUI，
Electron Desktop 視窗也會遵循相同偏好。選定的主題會套用至主要的 panels、cards、
fields 與 status surfaces，不只改變頁面背景。
深色主題下，主要控制項、狀態文字，以及不可用或停用的控制項，會在深色
surface 上維持足夠辨識度。

### 語言與機器識別值

以下 machine-facing values 保持原值且不翻譯：command IDs、model IDs、VISA
resources、API payload/schema、SCPI、raw diagnostics 與原始錯誤內容。

English 是 source/fallback locale。語言偏好會保留在相同瀏覽器中；如果 browser
storage 不可用，WebUI 會安全 fallback，不影響正常操作。

## 畫面總覽

此頁面是儀器控制主控台。

| UI 區域 | 用途 |
| --- | --- |
| Execution mode（執行模式） | 選擇 Real（實機）、Simulate（模擬）或 Dry-run（規劃）；重新載入頁面時一律回到 Real。 |
| VISA resource（VISA 資源） | 實機命令使用的明確儀器位址。 |
| Live resource（即時資源） | 掃描裝置所找到的資源。 |
| Scan Device（掃描裝置） | 搜尋目前可回應的 VISA 資源並填入選擇器。 |
| Live Data（即時資料） | 唯讀通道卡片與狀態指示。 |
| Basic command（基本指令） | 各通道的電壓、電流、設定及輸出控制。 |
| Show more commands（顯示更多指令） | 開啟進階命令列與自動生成表單。 |
| Job Result（作業結果） | 最近提交的工作及其狀態。 |
| Result Detail（結果詳細資料） | 所選工作的原始 JSON 詳細資料。 |

所有會影響硬體的工作仍必須明確提出，並通過相應的授權、確認與 Core 安全檢查。

## 首次使用

在檢查新電腦、VISA runtime、連線或電源供應器設定時，請使用此流程。

1. 確認電源供應器與連接的受測物 (DUT) 均可安全查詢。
2. 使用瀏覽器 WebUI 啟動器或 `Powers Tool.exe` 開啟 Powers Tool 主介面；兩者擇一，
   不需要同時啟動。
3. 點擊 Scan Device（掃描裝置）。
4. 選擇目標實機資源或將其複製到 VISA resource（VISA 資源）。
5. 點擊 Start Monitor（開始監看），透過 Live Data（即時資料）確認唯讀通訊與通道狀態。
6. 在執行任何影響輸出的命令前，請先檢閱型號身分、輸出狀態、程式設定點以及保護狀態。
7. 只有在目標通道與設定點確認安全後，才使用 Basic command（基本指令）或進階命令列。

當可能連接多台儀器時，請勿用猜測的方式選擇資源。

## 資源掃描

Scan Device（掃描裝置）只顯示目前能回應的 VISA 資源，而非過時的 VISA 快取項目。

### 掃描結果

1. 第一個有效結果會自動選取並複製到 VISA resource（VISA 資源）。
2. 系統執行一次唯讀身分工作，以評估精確的 Product LIVE 支援範圍。
3. 改選其他實機資源時，會重新執行相同的評估。

身分評估不會啟用輸出、修改儀器設定，也不需要實機寫入授權。亦可手動輸入操作員提供的已知 VISA 資源。

### 型號識別與預期型號

Device options（裝置選項）包含執行模式；Real（實機）模式還會顯示 Expected model（預期型號）。

| 選項 | 行為 |
| --- | --- |
| Auto-detect（自動偵測） | 一般實機操作的建議選項，由連線儀器的 `*IDN?` 決定實際型號。 |
| 例如 Require E36312A（要求 E36312A） | 用於前端能力規劃及預期型號防護。實際 IDN 型號必須相符才會進行 setup 或 write SCPI，不會強制選用指定型號的 driver。 |

齒輪圖示左側的 Supported devices（支援裝置）會開啟唯讀清單，顯示所選 VISA 後端目前正式開放的廠商、型號、連線方式，以及可展開的命令和功能範圍。

Device / Resource（裝置／資源）摘要將偵測到的型號與預期型號分開顯示，例如 `live E3646A / Auto-detect` 或 `live E3646A / Require E36312A`。

- 型號選單來自 Core 的 Product-active metadata；精確連線與後端範圍以 [支援型號](../core/supported-models.zh-TW.md) 為準。
- 自動偵測可使用已取得的型號資訊，但前端狀態不會覆寫 Core 依 IDN 選出的 driver。不支援的直接 model 提交仍會被拒絕。
- 成功評估正式開放的連線範圍後，摘要會顯示偵測到的傳輸方式及後端，不含命令數統計。
- 診斷可以顯示待驗證命令，但不會啟用它們。變更預期型號只更新規劃指引，不會改變偵測型號或連線範圍。WebUI 沒有 validation mode。

### VISA 後端

在 Device options（裝置選項）中的 VISA Backend（VISA 後端）選擇：

| 後端 | 說明 |
| --- | --- |
| System VISA（預設） | 需要廠商／系統 VISA runtime，明確使用 IVI。載入失敗不會自動改用 PyVISA-py，即使設定了 `PYVISA_LIBRARY`。 |
| PyVISA-py | 已內附；僅 E36312A、EDU36311A 的 TCPIP + `@py` 具有正式開放的精確範圍。USB + `@py` 及未驗證功能仍關閉。 |

所有 Real 命令、Scan Device（掃描裝置）、Read device information（讀取裝置資訊）及 Live Data（即時資料）使用相同後端。Simulate 和 Dry-run 不使用實機後端。

### 切換後端

工作未結束時不能切換；Live Data／Preview 必須先停止並完成清理。

| 切換後 | 項目 |
| --- | --- |
| 清除 | 舊掃描、偵測身分、即時資料、精確支援範圍、目前 Workspace 結果。 |
| 保留 | VISA 資源、預期型號、序列埠設定、命令草稿、Job History。 |
| 重新執行 | 唯讀身分評估。 |

實機寫入授權會撤銷；確認新連線後，請再次明確勾選允許寫入。

後端可載入、掃描或身分識別成功，不代表已取得實機支援。支援裝置清單會依目前後端顯示精確支援範圍，不沿用 System VISA 的清單；每個命令與功能仍需符合支援條件。

### 無法解析型號或找不到資源

- 未知或已移出範圍（de-scoped）的儀器即使身分評估成功，也會顯示無法解析出正式開放的實機範圍，而不是尚未評估。
- 一般型號相關實機命令維持停用；預期型號不符時，診斷仍會失敗。
- 沒有即時資源時，請檢查儀器電源、纜線、VISA 驅動程式可見度，以及是否有其他程式佔用儀器。

## RS-232 / ASRL Serial 控制

對 Product-open 的 RS-232 / ASRL 操作，Device options（裝置選項）提供選用的 serial
overrides。目前 Product LIVE 的 ASRL scopes 包含 E3646A 與 PSM-2010，且使用
system VISA；精確 command scope 請參閱
[支援型號](../core/supported-models.zh-TW.md)。

下表整理 Device options（裝置選項）的 serial 欄位。只有儀器設定需要明確覆寫時才填入；留空會保留目前 VISA 或 Connection Expert 的設定。

| 欄位 | 行為 |
| --- | --- |
| Baud rate（鮑率）、Data bits（資料位元）、Parity（同位檢查）、Stop bits（停止位元）、Flow control（流量控制） | 選用的 serial 覆寫設定。 |
| Read termination（讀取終止字元）、Write termination（寫入終止字元） | 接受 `CR`、`LF`、`CRLF` 與 `NONE`；`NONE`、空白或省略都不覆寫 termination setting。 |
| Serial remote（序列埠遠端控制）、Local on close（關閉時切回本機） | 在支援時影響 remote/local 行為；僅在操作程序需要時使用。 |

E3646A 文件中的 factory 範例為 9600 baud、8 data bits、none parity、2 stop bits 與 DTR/DSR handshake，但實際 front-panel settings 可能不同。不要假設這些值也適用於 PSM-2010；請依實際儀器與 VISA configuration 操作。

## 即時資料 (Live Data)

Live Data（即時資料）是唯讀監控器。使用 Start Monitor（開始監看）開始，使用 Stop Monitor（停止監看）停止。它會定期讀取所選資源，更新通道卡片，並顯示 WebUI、命令與即時監控狀態。

在執行輸出命令前使用 Live Data（即時資料）來確認：

- 預期的型號有回應；
- 測量到的電壓/電流看起來合理；
- 清楚了解目前的程式設定點；
- 確知目前的輸出狀態；
- 支援 OVP/OCP 時可看見其觸發 (trip) 狀態。

### 更新及型號特殊資訊

成功的實機硬體命令執行後，Live Data 可能會更新一次。它維持唯讀屬性，應被視為所顯示儀器狀態的來源真相。
PSM-2010 的 CH1 卡片會額外顯示目前實際 LOW/HIGH 輸出檔位的唯讀 badge。尚未知或尚未取得資料時顯示 `--`；其他型號不顯示此 badge。

## 基本命令 (Basic Commands)

Basic command（基本指令）面板用於各通道的常用設定及輸出動作。

### 設定電壓與電流

Voltage（電壓）與 Current（電流）欄位可以留空。空白欄位會被省略，Core 保持原值不變。若要同時設定兩者，請填寫兩個欄位，再點擊該通道的 Set（設定）。

### 輸出控制與寫入授權

輸出按鈕依最新 Live Data（即時資料）顯示下一個動作。

| 最新輸出狀態 | 按鈕 |
| --- | --- |
| OFF 或未知 | Turn on（開啟） |
| ON | Turn off（關閉） |

亮起代表最新即時資料判定輸出為 ON。**除非即時資料仍是最新狀態，未亮不代表已確認 OFF。**

#### 實機寫入授權

- Real（實機）模式存在非空白 VISA 資源時，Enable real hardware writes for this resource（允許此資源執行真實硬體寫入）預設會啟用並勾選。
- 在 Device options（裝置選項）取消勾選，可停用目前資源與身分的寫入授權。
- 選擇或輸入其他資源、變更預期型號、偵測到不同型號，或離開後回到 Real 模式，都會建立新 context，並重新以允許寫入為預設。
- 沒有資源時，選項停用且不存在寫入授權。

Device / Resource（裝置／資源）標題顯示 Real · Writes locked（Real · 寫入已鎖定）或 Real · Writes enabled（Real · 已啟用寫入）；這是狀態指示，不是控制項。

### E3646A 全域輸出

E3646A 不支援 CH1 和 CH2 各自切換輸出。兩個通道顯示 Controlled by ALL（由 ALL 控制）；請使用 ALL 控制同時開啟或關閉兩個通道。CH1／CH2 的 Voltage（電壓）、Current（電流）與 Set（設定）仍可獨立設定。

### 啟用輸出前

1. 確認所選通道。
2. 設定安全的電流限制與電壓。
3. 透過即時資料或 Readback（讀回設定值）確認數值。
4. 僅在連接的 DUT 能承受該要求時，才啟用輸出。

## 進階命令 (Advanced Commands)

使用 Show more commands（顯示更多指令）開啟命令列與生成的命令表單。

| 命令分類 | 用途 |
| --- | --- |
| Output（輸出） | 設定值及輸出控制。 |
| Output Workflows（輸出工作流程） | 逐步輸出、序列等工作流程。 |
| Protection（保護） | 保護設定及狀態。 |
| Trigger（觸發） | 觸發及 LIST 工作流程。 |
| Snapshot（快照） | 擷取、比較及還原狀態。 |
| Advanced Diagnostics（進階診斷） | 裝置身分、功能及錯誤等診斷。 |

### 可用性與必填欄位

表單由 WebUI 命令 metadata 生成。按下 Run（執行）前，必須填寫必填欄位。

- 停用命令或控制項表示目前型號、模式或 WebUI 範圍不支援。
- 實機支援取決於偵測型號、命令、傳輸方式、後端及必要功能的精確組合；某個功能系列受支援，不代表其中所有命令皆已開放。
- Sequence（序列）動作、Trigger step（STEP 觸發）／Trigger list（LIST 觸發）的來源也有精確功能狀態。缺少或待驗證的功能仍保持關閉。
- E3646A 的實機支援限 ASRL／RS-232 + System VISA；其 `ramp-list` 與受限步驟的 `sequence` 是軟體工作流程，不是 native LIST。

### 了解命令停用原因

命令列省略已可用命令的重複正向支援標籤，但會保留停用、待驗證、型號不支援、無法解析、缺少精確支援範圍，以及 Connection scope not evaluated（尚未評估連線支援範圍）等原因。

待實機驗證表示儀器 profile 認得命令，但精確連線／後端尚未正式開放。這些命令維持停用。僅離線使用的工具不是身分／狀態診斷，也不會顯示為正式開放的實機命令。

這些畫面狀態僅供指引。Core 會重新檢查每個實機請求，包括直接或過期的 API 請求。WebUI 僅提供正常 Product 模式，不提供 validation override，也不能透過 raw job 開放待驗證範圍。

### Protection（保護）與 Advanced Diagnostics（進階診斷）

| 命令 | 用途與注意事項 |
| --- | --- |
| Clear protection（清除保護） | 作用於 OVP/OCP 保護狀態。僅在了解跳脫原因後使用。 |
| Clear Status / Errors（清除狀態／錯誤） | 清除儀器狀態及錯誤，但不清除 OVP/OCP protection latches。 |
| Get capabilities（取得功能） | 查詢儀器功能。 |
| Read device information（讀取裝置資訊） | 查詢儀器身分。 |
| Read errors（讀取錯誤） | 讀取錯誤佇列；此次傳回的項目會從佇列移除。 |

Advanced Diagnostics（進階診斷）是檢查／診斷工具，不是輸出工作流程。

#### Snapshot 與 Restore（快照與還原）

Create snapshot（建立快照）用於擷取儀器狀態；Restore snapshot（還原快照）可能重新套用儲存的設定值、輸出狀態及保護狀態。使用 Preview restore plan（預覽還原計畫）可查看還原步驟，不開啟 VISA、不鎖定硬體，也不變更儀器。

**安全注意：** 實機執行前請檢查所選快照，可行時先使用 Dry-run（規劃）。

### Trigger（觸發）與脈衝工作流程

Trigger（觸發）及 LIST 控制需要精確的型號與連線支援。

| 觸發條件 | 行為 |
| --- | --- |
| Immediate | Trigger step（STEP 觸發）／Trigger list（LIST 觸發）在送出 `INIT` 時開始，因此不使用 Fire now（立即觸發）。 |
| BUS + Wait complete（等待完成） | 必須在同一命令使用 Fire now（立即觸發）。 |
| LIST 非同步持續執行 | 必須勾選目前工作區的 Leave configured（命令表單顯示「保留設定」，工作流程編輯器顯示「保留觸發設定」），避免執行中還原 Trigger/LIST 設定。 |

#### 完成脈衝

- 完成脈衝控制及 Sequence（序列）的 Trigger pulse（觸發脈衝）動作可能暫時改變觸發與後面板接腳設定。
- Rear pins（後面板接腳）不是輸出通道。
- 目前支援的脈衝工作流程限 E36312A。

**安全注意：** 在 E36312A 上，Trigger fire（送出觸發）會送出整台儀器的 `*TRG`。全域 `*TRG` 可能影響其他已準備的 BUS 觸發行為；請在了解周邊觸發狀態後才使用脈衝選項。

### Output Workflow State（輸出工作流程狀態）

#### 輸出啟用

| 工作流程 | 輸出啟用控制項 |
| --- | --- |
| Ramp（單段逐步輸出） | Enable output（啟用輸出） |
| Ramp list（多段逐步輸出） | Auto-enable output for each channel（自動啟用各通道輸出） |

- 已勾選：先套用必要的初始設定值，再啟用輸出。
- 未勾選：保留原本的輸出狀態。

**安全注意：** 正常完成後，由工作流程啟用的輸出會保持 ON。測試結束後請明確關閉。

#### 迴圈執行

Ramp（單段逐步輸出）、Ramp list（多段逐步輸出）及 Sequence（序列）提供 Enable loop（啟用迴圈）核取方塊。

| Enable loop（啟用迴圈） | Loop count（迴圈次數） | 總執行次數 |
| --- | --- | --- |
| 關閉 | 隱藏 | 1 |
| 啟用 | 顯示欄位，2～10,000 | 指定次數 |

Loop count 是工作流程的總執行次數，不是額外重複次數。Ramp 與 Ramp List 只有啟用迴圈時，才會在 Pulse timing（脈衝時機）提供 Loop complete（迴圈完成）。

#### Ramp（單段逐步輸出）通道選擇

- Channel（通道）依所選或偵測到的型號，提供單一通道、支援的通道組合及多通道型號的 All（全部）。
- 所選通道共用相同電流與電壓設定，採 lockstep（同步步進）；所有所選通道成功後，該電壓步驟才算完成。
- 選擇通道組合或 All 時，Channel（通道）與 Current（電流）下方會顯示共用參數及同步步進提示；單一通道不顯示提示，也不留下空白列。

#### Ramp list（多段逐步輸出）通道選擇

- 每個 Segment（逐步輸出區段）有自己的通道組合選擇器；All（全部）會儲存為明確的通道清單。
- 多通道區段採同步步進，進度及脈衝以邏輯電壓步驟計算，不乘上通道數。
- 脈衝觸發通道由 Core 內部選擇。

**E3646A：** 勾選自動啟用各通道輸出時，Ramp List 會先為清單中會使用到的每個通道寫入第一組安全設定值，再一次啟用全域輸出。

#### JSON 載入／儲存

使用下列控制項來處理可重複的工作流程。

| 工作區 | 載入 | 儲存 |
| --- | --- | --- |
| Ramp list（多段逐步輸出） | Load Ramp List（載入多段逐步輸出），v2～v5 | Save Ramp List（儲存多段逐步輸出），v5 |
| Sequence（序列） | Load Sequence（載入序列） | Save Sequence（儲存序列），v2 |
| Trigger list（LIST 觸發） | Load Trigger List（載入觸發清單） | Save Trigger List（儲存觸發清單） |

Ramp List 與 Sequence 儲存時皆明確寫入 `loop_count`，包含單次執行的 1。

**隱私注意：** 請勿將私人實驗室資源字串儲存在可分享的檔案中，除非檔案刻意限制為本機使用。

## 工作結果 (Job Results)

送出的命令出現在 Job Result（作業結果）。選擇工作後，可在 Result Detail（結果詳細資料）查看狀態及原始 JSON。

典型的原始工作狀態包括 accepted（已接受）、started（已開始）、progress（進行中）、finished（已完成）、failed（失敗）、cancel requested（已要求取消）及 cancelled（已取消）。失敗工作應在結果 payload 中包含錯誤訊息。

### 執行模式

在 Device options（裝置選項）選擇不使用硬體的模式。

| 模式 | 規劃選擇 |
| --- | --- |
| Simulate（模擬） | 僅實體規劃型號。 |
| Dry-run（規劃） | 實體規劃型號或規劃設定檔。 |

兩者都會停用 VISA 資源、掃描、序列埠設定與即時資料，不開啟或鎖定真實硬體。

Simulate 會執行支援的命令，並在同一 WebUI runtime 的不同工作間保留各型號的模擬設定與輸出狀態。支援的工作完成後，基本控制區顯示模擬讀回值。Dry-run 僅規劃命令，不變更模擬狀態。重新啟動 WebUI backend 會重設模擬器。模擬量測使用簡化的固定負載模型，不代表實機量測。

### 安全與結果驗證

- 對實機 raw API jobs，選用的 `runtime.expected_model_id` 是 canonical 安全防護；在解析廠商及型號 IDN 後檢查，不符時於 setup 或 write SCPI 前失敗。
- 瀏覽器從 scan/job IDN metadata 取得型號支援資訊。假的 resource 字串不代表任何型號。
- 停用或隱藏畫面不是安全邊界；對不支援的型號、命令或模式，WebUI backend 與 Core 仍會拒絕直接提交的 `/api/jobs`。

### JSON 檔案與結果

使用工作區的載入／儲存控制項來處理可重複的工作流程。JSON 值必須符合要求的型別，例如字串 `"false"` 不是布林值。還原前，快照必須具有受支援的文件版本、身分資訊及完整通道記錄。檔案或請求被拒絕時，請查看工作錯誤訊息。

## 停止與取消

若要停止 Ramp（單段逐步輸出）、Ramp list（多段逐步輸出）或 Sequence（序列），請使用 Stop（停止）。顯示 Stopping...（正在停止...）時，請等候清理完成。

如果工作尚未啟動，取消動作能很快完成。如果真實的硬體工作已經在執行中，取消將採協作模式：WebUI 請求取消並等待 Core 清理完成。

**安全注意：** 除非有外部安全考量，否則請勿關閉瀏覽器或強制終止程序來打斷正常的清理過程。清理與 release/local (解除遠端/轉為本機) 的行為由 Core 處理，可能需要一些時間。

`Quit` 會要求取消目前所有 WebUI 工作（包含 Live Data），並等待正常清理完成後才停止本機伺服器。若清理或伺服器關閉無法在逾時前完成，啟動器會保持開啟並顯示 `Shutdown incomplete`，讓您處理問題後再次嘗試。

## 常見問題

### 頁面無法載入

確認伺服器仍在執行，並開啟啟動器顯示的實際 URL。若實際使用預設 port，範例為：

```text
http://127.0.0.1:7999/
```

自動啟動可能選擇不是 `7999` 的 port，請以啟動器顯示的 URL 為準。

### 啟動器顯示 port 已被佔用

啟動器絕不會開啟已經占用候選 port 的服務。預設自動啟動會跳過 address-in-use
候選 port，以及 Windows 拒絕 bind 的候選 port。固定 `--port` 無法 bind 時會直接
結束，不會選擇其他 port。若已開啟 manual fallback 視窗，請選擇其他 port，或停止
占用所選 port 的服務後，再點擊 `Start`。

若啟動器回報 bind 該 port 的存取被拒絕，表示 Windows 拒絕這個特定 port，常見於
port 落在本機保留或排除的 TCP port 範圍內。請改用其他 port，或請系統管理員釋放
該 port 範圍。

### Scan Device（掃描裝置）找不到任何東西

檢查下列事項：

- 儀器已開機；
- USB、LAN 或適用的 ASRL／RS-232 連線已接妥；
- VISA 驅動程式可看到儀器；
- 沒有其他程式佔用資源；
- 此電腦已安裝正確且可載入的 VISA 後端。

您仍可手動輸入已知的 VISA 資源。

### Run（執行）被封鎖

閱讀畫面上可見的驗證訊息與 Result Detail（結果詳細資料）。常見原因為缺少資源、缺少必填命令欄位、不支援的型號或精確連線範圍、不安全的設定點，或實機影響輸出的命令缺少寫入授權／必要確認。
選擇 Expected model（預期型號）不會解鎖停用的命令；它只用於 no-hardware 規劃，或在 Real 模式檢查連線儀器的 `*IDN?` model。

### 輸出按鈕看起來不是最新狀態

啟動或重新整理 Live Data（即時資料）。WebUI 會避免將過時的輸出狀態當成最新的事實來顯示。

### 命令顯示忙碌中

真實硬體命令由 WebUI 的硬體鎖定進行序列化。請等待目前的命令與清理完成，或僅在這是操作員刻意要做的動作時才進行取消。

### Live Data（即時資料）回報過時或錯誤狀態

檢查資源、連線，以及是否有其他命令佔用了硬體 I/O。Live Data 不會覆蓋 (override) 真實的命令執行。

## 操作員安全注意事項

- 在執行影響輸出的命令前，請使用唯讀的 Live Data。
- 首次實機檢查應保持低電壓/電流，並明確指定通道。
- 在啟用輸出前，確認電流限制。
- 請將 `channel all` 視為刻意的多通道動作。
- 在理解觸發 (trip) 原因前，請勿清除保護。
- 將觸發與 LIST 工作流程視為進階操作。
- 在可行情況下，斷開 DUT 之前請停止或關閉輸出。

## 更多產品文件

- [支援型號](../core/supported-models.zh-TW.md)：目前 Product support matrix 與型號特定限制。
