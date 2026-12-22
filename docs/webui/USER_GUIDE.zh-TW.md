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

本指南介紹 Browser WebUI 與 Desktop。若要使用指令列，請啟動 `powers-tool.exe`，並使用其內建 `user-guide` 指令開啟說明。`powers-tool-webui-host.exe` 是 Desktop 內部 Host，並非另一種操作入口。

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

每個自動候選 port 都透過實際 bind 測試。啟動器略過已被占用或 Windows 拒絕 bind 的 port，不會開啟已存在的服務。自動選擇期間視窗保持隱藏，新啟動的 WebUI 通過 `/api/health` readiness 後才開啟瀏覽器。精簡執行中（Running）視窗顯示實際 URL、執行中狀態及結束（`Quit`）；port 設定及啟動（`Start`）隱藏。

從 PowerShell 啟動：

```powershell
.\dist\powers-tool\powers-tool-webui-launcher.exe --port 9000
.\dist\powers-tool\powers-tool-webui-launcher.exe --port 9000 --auto-port
```

### 啟動失敗

| 情況 | 結果及處理方式 |
| --- | --- |
| 所有自動候選 port 都無法使用 | 開啟手動 port 設定視窗；輸入其他本機 port 並點擊啟動（`Start`）。手動 port 不可用時保留視窗供重試；成功後回到精簡執行中（Running）視窗。 |
| 固定 port 無法使用 | 回報選定 port、完成清理並以非零狀態結束，不開啟手動設定視窗。 |
| 其他 bind、startup、application、server exit 或 readiness error | 保留原始錯誤細節、完成清理並結束，不開啟手動設定視窗。 |

視窗呈現不改變 port 選擇、啟動失敗、清理或結束狀態的行為。

如果瀏覽器沒有自動開啟，請先開啟啟動器顯示的實際 URL。若實際使用預設 port，
該 URL 會是：

```text
http://127.0.0.1:7999/
```

WebUI 執行於與儀器連接的同一台 Windows 電腦上。它是一個本機工具，而非雲端服務。關閉瀏覽器分頁並不一定會停止伺服器；使用完畢後，請使用啟動器中的結束（`Quit`）。

## 內建說明（Help）

請點擊右上角的說明（Help）連結，在瀏覽器中開啟內建說明。在 Desktop 應用程式中，
說明會交由系統預設瀏覽器開啟。內建說明由同一套 Powers Tool WebUI 在本機提供，
不需要外部文件網站。英文介面會開啟英文說明；繁體中文介面會開啟繁體中文說明。
兩者使用的都是 Powers Tool 本機提供的同一套內建說明。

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

Desktop 顯示相同的 Powers Tool WebUI。一般畫面、指令、工作流程、語言行為、
安全規則、live 支援行為與儀器限制都相同。Desktop 啟動後，請使用本指南後面的
共用 WebUI 說明，例如「首次使用」、「資源掃描」、「即時資料」與「基本指令」。

Desktop 視窗會在 primary display work area 足夠時以 1920x1080 為目標大小；
如果可用 work area 較小，視窗會限制在該範圍內，因此 1920x1080 不是保證的固定大小。

### 說明（Help）、語言（Language）與外觀（Appearance）

Desktop 沒有獨立的說明、語言或外觀設定。說明遵循上方「內建說明（Help）」，
差別僅在 Desktop 會交由系統預設瀏覽器開啟。語言（Language）與外觀控制項的
行為見下方「瀏覽器語言（Language）」；Electron 視窗主題會遵循所選的 WebUI
外觀偏好，選擇系統（System）時則遵循作業系統設定。

### 多個 Desktop instance

可以使用多個 Desktop instance 操作不同的實體儀器。不同 client 或 instance
不得同時操作同一個 physical instrument resource。執行指令前，請確認所選資源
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

## 瀏覽器語言（Language）

主介面右上方提供外觀（Appearance）與語言（Language）兩個控制項。語言按鈕會顯示
目前語言：英文顯示 `English`，繁體中文顯示 `繁體中文`；無障礙名稱
則描述點擊後要切換到的語言。

切換會立即生效，不需要重新載入頁面，並保留目前頁面狀態，包括：

- 執行模式（Execution mode）；
- 資源與身分選擇；
- 指令表單；
- 工作流程編輯器；
- 作業歷程（Job History）與作業結果（Job Result）；
- 結果詳細資料（Result Detail）；
- 即時資料（Live Data）顯示狀態。

語言切換只改變瀏覽器顯示，不會建立 HTTP 請求、作業或工作流程動作，也不會建立、停止或以其他方式影響 EventSource。

### 外觀（Appearance）

外觀控制會顯示目前的系統（System）／淺色（Light）／深色（Dark）主題偏好，點擊後依序切換至下一個
偏好。系統會遵循作業系統的外觀偏好。選定的偏好會保留供日後正常使用 WebUI，
Electron Desktop 視窗也會遵循相同偏好。選定的主題會套用至主要面板、卡片、
欄位與狀態顯示區，不只改變頁面背景。
深色主題下，主要控制項、狀態文字，以及不可用或停用的控制項，會在深色
背景上維持足夠辨識度。

### 語言與機器識別值

以下機器識別值保持原值且不翻譯：指令 ID（command IDs）、型號 ID（model IDs）、VISA
資源、API payload/schema、SCPI、原始診斷資料與原始錯誤內容。

英文是來源及備用語言。語言偏好會保留在相同瀏覽器中；如果瀏覽器儲存空間不可用，
WebUI 會安全地使用備用語言，不影響正常操作。

## 畫面總覽

此頁面是儀器控制主控台。

| UI 區域 | 用途 |
| --- | --- |
| 執行模式（Execution mode） | 選擇實機（Real）、模擬（Simulate）或規劃（Dry-run）；重新載入頁面時一律回到實機模式。 |
| 裝置選項（Device options） | 齒輪圖示面板，含執行模式、VISA 後端、預期型號、實機寫入授權與序列埠覆寫設定。 |
| 支援裝置（Supported devices） | 唯讀的型號／連線方式清單，顯示檢視中後端正式開放的連線方式。 |
| VISA 資源（VISA resource） | 實機指令使用的明確儀器位址。 |
| 即時資源（Live resource） | 掃描裝置所找到的資源。 |
| 掃描裝置（Scan Device） | 搜尋目前可回應的 VISA 資源並填入選擇器。 |
| 即時資料（Live Data） | 唯讀通道卡片與狀態指示。 |
| 基本指令（Basic command） | 各通道的電壓、電流、設定及輸出控制。 |
| 顯示更多指令（Show more commands） | 開啟進階指令列與自動生成表單。 |
| 工作區（最新成功結果，Latest Successful Result） | 進階工作區內，所選指令在目前執行 context 的最新成功結果。 |
| 作業結果（Job Result） | 最近提交的工作及其狀態。 |
| 結果詳細資料（Result Detail） | 所選工作的原始 JSON 詳細資料。 |

規劃模式在繁體中文選單中實際顯示為 Dry-run（規劃）。

所有會影響硬體的工作仍必須明確提出，並通過相應的授權、確認與 Core 安全檢查。

## 首次使用

在檢查新電腦、VISA runtime、連線或電源供應器設定時，請使用此流程。

1. 確認電源供應器與連接的受測物（DUT）均可安全查詢。
2. 使用瀏覽器 WebUI 啟動器或 `Powers Tool.exe` 開啟 Powers Tool 主介面；兩者擇一，
   不需要同時啟動。
3. 點擊掃描裝置（Scan Device）。
4. 選擇目標實機資源或將其複製到 VISA 資源（VISA resource）。
5. 點擊開始監看（Start Monitor），透過即時資料（Live Data）確認唯讀通訊與通道狀態。
6. 在執行任何影響輸出的指令前，請先檢閱型號身分、輸出狀態、程式設定點以及保護狀態。
7. 只有在目標通道與設定點確認安全後，才使用基本指令（Basic command）或進階指令列。

當可能連接多台儀器時，請勿用猜測的方式選擇資源。

## 資源掃描

掃描裝置（Scan Device）只顯示目前能回應的 VISA 資源，而非過時的 VISA 快取項目。

### 掃描結果

1. 掃描只列出有回應的儀器，不會自動選取新目標。請選取要使用的即時資源，將位址帶入 VISA 資源（VISA resource）。
2. 系統執行一次唯讀身分工作，以評估精確的 Product LIVE 支援範圍。
3. 改選其他實機資源時，會重新執行相同的評估。

身分評估不會啟用輸出、修改儀器設定，也不需要實機寫入授權。亦可手動輸入操作員提供的已知 VISA 資源。

### 型號識別與預期型號

裝置選項（Device options）包含執行模式；實機（Real）模式還會顯示預期型號（Expected model）。

| 選項 | 行為 |
| --- | --- |
| 自動偵測（Auto-detect） | 一般實機操作的建議選項，由連線儀器的 `*IDN?` 決定實際型號。 |
| 例如要求 E36312A（Require E36312A） | 用於前端能力規劃及預期型號防護。實際 IDN 型號必須相符才會進行 setup 或 write SCPI，不會強制選用指定型號的 driver。 |

齒輪圖示左側的支援裝置（Supported devices）會開啟唯讀的兩欄清單（型號與連線方式），顯示正式開放的連線方式。開啟時以目前裝置選項（Device options）的後端為初始檢視；面板內的 System VISA／PyVISA-py 按鈕只切換檢視的後端，不改變裝置選項中實際用於工作的後端。清單沒有廠商欄，也沒有可展開的指令或功能細節。

裝置／資源（Device / Resource）摘要以 ` / ` 連接執行模式、VISA 資源、偵測到的型號、預期型號防護（自動偵測（Auto-detect）或要求某型號（`Require <model>`）），以及已評估的傳輸／後端範圍；尚未評估時最後一段會顯示尚未評估。

- 型號選單來自 Core 的 Product-active metadata；精確連線與後端範圍以 [支援型號](../core/supported-models.zh-TW.md) 為準。
- 自動偵測可使用已取得的型號資訊，但前端狀態不會覆寫 Core 依 IDN 選出的 driver。不支援的直接 model 提交仍會被拒絕。
- 成功評估正式開放的連線範圍後，摘要會顯示偵測到的傳輸方式及後端，不含指令數統計。
- 診斷可以顯示待驗證指令，但不會啟用它們。變更預期型號只更新規劃指引，不會改變偵測型號或連線範圍。WebUI 沒有 validation mode。

### VISA 後端

在裝置選項（Device options）中的 VISA 後端（VISA Backend）選擇：

| 後端 | 說明 |
| --- | --- |
| System VISA（預設） | 需要廠商／系統 VISA runtime，明確使用 IVI。載入失敗不會自動改用 PyVISA-py，即使設定了 `PYVISA_LIBRARY`。 |
| PyVISA-py | 已內附；僅 E36312A、EDU36311A 的 TCPIP + `@py` 具有正式開放的精確範圍。USB + `@py` 及未驗證功能仍關閉。 |

所有實機（Real）指令、掃描裝置（Scan Device）、讀取裝置資訊（Read device information）及即時資料（Live Data）使用相同後端。模擬（Simulate）和規劃（Dry-run）不使用實機後端。

### 切換後端

工作未結束時不能切換；即時資料（Live Data）監看與指令後的一次性即時資料刷新必須先停止並完成清理，沒有獨立的預覽（Preview）控制項需要停止。（預覽還原計畫（Preview restore plan）是不同的唯讀快照動作。）

| 切換後 | 項目 |
| --- | --- |
| 清除 | 舊掃描、偵測身分、即時資料、精確支援範圍、目前工作區（Workspace）結果。 |
| 保留 | VISA 資源、預期型號、序列埠設定、指令草稿、作業歷程（Job History）。 |
| 重新執行 | 唯讀身分評估。 |

實機寫入授權會撤銷；確認新連線後，請再次明確勾選允許寫入。

後端可載入、掃描或身分識別成功，不代表已取得實機支援。支援裝置清單顯示檢視中後端正式開放的型號／連線方式，不沿用 System VISA 的清單；在面板檢視另一後端不會切換裝置選項的後端。每個指令與功能仍需符合支援條件。

### 無法解析型號或找不到資源

- 未知或已移出範圍（de-scoped）的儀器即使身分評估成功，也會顯示無法解析出正式開放的實機範圍，而不是尚未評估。
- 一般型號相關實機指令維持停用；預期型號不符時，診斷仍會失敗。
- 沒有即時資源時，請檢查儀器電源、纜線、VISA 驅動程式可見度，以及是否有其他程式佔用儀器。

## RS-232 / ASRL Serial 控制

對 Product-open 的 RS-232 / ASRL 操作，裝置選項（Device options）提供選用的序列埠覆寫設定。目前 Product LIVE 的 ASRL scopes 包含 E3646A 與 PSM-2010，且使用
system VISA；精確 command scope 請參閱
[支援型號](../core/supported-models.zh-TW.md)。

下表整理裝置選項中的序列埠欄位。只有儀器設定需要明確覆寫時才填入；留空會保留目前 VISA 或 Connection Expert 的設定。

| 欄位 | 行為 |
| --- | --- |
| 鮑率（Baud rate）、資料位元（Data bits）、同位檢查（Parity）、停止位元（Stop bits）、流量控制（Flow control） | 選用的序列埠覆寫設定。 |
| 讀取終止字元（Read termination）、寫入終止字元（Write termination） | 接受 `CR`、`LF`、`CRLF` 與 `NONE`；`NONE`、空白或省略都不覆寫終止字元設定。 |
| 序列埠遠端控制（Serial remote）、關閉時切回本機（Local on close） | 在支援時影響遠端／本機（remote/local）行為；僅在操作程序需要時使用。 |

E3646A 文件中的 factory 範例為 9600 baud、8 data bits、none parity、2 stop bits 與 DTR/DSR handshake，但實際 front-panel settings 可能不同。不要假設這些值也適用於 PSM-2010；請依實際儀器與 VISA configuration 操作。

## 即時資料（Live Data）

即時資料是唯讀監控器。點擊開始監看（Start Monitor）啟動監看，點擊停止監看（Stop Monitor）停止。它會定期讀取所選資源，更新通道卡片，並顯示 WebUI、指令與即時監控狀態。

在執行輸出指令前，請使用即時資料確認：

- 預期的型號有回應；
- 測量到的電壓/電流看起來合理；
- 清楚了解目前的程式設定點；
- 確知目前的輸出狀態；
- 支援 OVP/OCP 時可看見其觸發（trip）狀態。

### 更新及型號特殊資訊

成功的實機硬體指令執行後，即時資料可能會更新一次。它維持唯讀屬性，應被視為所顯示儀器狀態的來源真相。
PSM-2010 的 CH1 卡片會額外顯示目前實際 LOW/HIGH 輸出檔位的唯讀 badge。尚未知或尚未取得資料時顯示 `--`；其他型號不顯示此 badge。

## 基本指令（Basic command）

基本指令面板用於各通道的常用設定及輸出動作。

### 設定電壓與電流

電壓（V）與電流（A）欄位可以留空。空白欄位會被省略，Core 保持原值不變。若要同時設定兩者，請填寫兩個欄位，再點擊該通道的設定（Set）。

### 輸出控制與寫入授權

輸出按鈕依最新即時資料（Live Data）顯示下一個動作。

| 最新輸出狀態 | 按鈕 |
| --- | --- |
| OFF 或未知 | 開啟（Turn on） |
| ON | 關閉（Turn off） |

亮起代表最新即時資料判定輸出為 ON。**除非即時資料仍是最新狀態，未亮不代表已確認 OFF。**

#### 實機寫入授權

- 實機（Real）模式存在非空白 VISA 資源時，允許此資源執行真實硬體寫入（Enable real hardware writes for this resource）預設會啟用並勾選。
- 在裝置選項（Device options）取消勾選，可停用目前資源與身分的寫入授權。
- 選擇或輸入其他資源、變更預期型號、偵測到不同型號，或離開後回到實機模式，都會建立新 context，並重新以允許寫入為預設。
- 沒有資源時，選項停用且不存在寫入授權。

裝置／資源（Device / Resource）標題顯示 Real · 寫入已鎖定（Real · Writes locked）或 Real · 已啟用寫入（Real · Writes enabled）；這是狀態指示，不是控制項。

### E3646A 全域輸出

E3646A 不支援 CH1 和 CH2 各自切換輸出。兩個通道顯示由 ALL 控制（Controlled by ALL）；請使用 ALL 控制的全部開啟（Turn all on）或全部關閉（Turn all off）按鈕，同時開啟或關閉兩個通道。CH1／CH2 的電壓（V）、電流（A）與設定（Set）仍可獨立設定。

### 啟用輸出前

1. 確認所選通道。
2. 設定安全的電流限制與電壓。
3. 透過即時資料或讀回設定值（Readback）確認數值。
4. 僅在連接的 DUT 能承受該要求時，才啟用輸出。

## 進階指令（Advanced Commands）

使用顯示更多指令（Show more commands）開啟指令列與生成的指令表單。

| 指令分類 | 用途 |
| --- | --- |
| 輸出（Output） | 設定值及輸出控制。 |
| 輸出工作流程（Output Workflows） | 逐步輸出、序列等工作流程。 |
| 保護（Protection） | 保護設定及狀態。 |
| 觸發（Trigger） | 觸發及 LIST 工作流程。 |
| 快照（Snapshot） | 擷取及還原狀態。 |
| 進階診斷（Advanced Diagnostics） | 裝置身分、功能及錯誤等診斷。 |

### 輸出、保護與觸發指令

下列指令會出現在指令列，但不在基本指令面板或工作流程章節說明。影響輸出的
指令在實機（Real）模式需要實機寫入授權，且仍受精確型號／連線支援管制。

| 指令 | 用途與注意事項 |
| --- | --- |
| 套用並啟用輸出（Apply） | 寫入電壓與電流設定值並啟用輸出。正常完成後輸出保持 ON；結束後請明確關閉。 |
| 安全關閉輸出（Safe off） | 停用所選輸出，或在 `all` 時停用所有輸出，再讀回各輸出狀態。不變更設定值與保護設定。 |
| 短暫開啟輸出（Cycle output） | 開啟所選輸出、等待持續時間（Duration）後關閉。支援型號可選完成脈衝。請確認 DUT 能承受開啟時間。 |
| 輸出測試（Smoke output） | 單一通道的受控輸出診斷：寫入電流限制與電壓、啟用輸出達持續時間（Duration）、量測電壓與電流，再關閉輸出並讀回狀態。它會實際使輸出通電，請依連接的 DUT 使用低且安全的電壓／電流值，並檢查表單數值，不要假設預設值安全。 |
| 設定保護（Set protection） | 設定所選通道或 `all` 的 OVP 電壓，以及支援時的 OCP 開／關、延遲與延遲觸發。它不會清除既有保護鎖存；了解原因後請用清除保護（Clear protection）。 |
| 觸發狀態（Trigger status） | 唯讀查詢後面板接腳、觸發來源與 STEP／LIST 狀態，不修改儀器設定。 |
| 觸發脈衝（Trigger pulse） | 將所選後面板接腳設定為觸發輸出並送出 BUS 觸發脈衝（僅 E36312A）。全域 `*TRG` 可能同時觸發其他已準備的 BUS 觸發；後面板接腳不是輸出通道。 |
| 送出觸發（Trigger fire） | 對已準備的 BUS 觸發送出 `*TRG`；等待完成（Wait complete）規則見「觸發（Trigger）與脈衝工作流程」。 |
| 中止觸發（Trigger abort） | 中止所選通道或 `all` 的 Trigger／LIST 執行。它不會關閉輸出。 |

### 可用性與必填欄位

表單由 WebUI 指令 metadata 生成。按下執行（Run）前，必須填寫必填欄位。

- 停用指令或控制項表示目前型號、模式或 WebUI 範圍不支援。
- 實機支援取決於偵測型號、指令、傳輸方式、後端及必要功能的精確組合；某個功能系列受支援，不代表其中所有指令皆已開放。
- 序列（Sequence）動作、STEP 觸發（Trigger step）／LIST 觸發（Trigger list）的來源也有精確功能狀態。缺少或待驗證的功能仍保持關閉。
- E3646A 的實機支援限 ASRL／RS-232 + System VISA；其 `ramp-list` 與受限步驟的 `sequence` 是軟體工作流程，不是 native LIST。

### 了解指令停用原因

指令列省略已可用指令的重複正向支援標籤，但會保留停用、待驗證、型號不支援、無法解析、缺少精確支援範圍，以及尚未評估連線支援範圍（Connection scope not evaluated）等原因。

待實機驗證表示儀器 profile 認得指令，但精確連線／後端尚未正式開放。這些指令維持停用。僅離線使用的工具不是身分／狀態診斷，也不會顯示為正式開放的實機指令。

這些畫面狀態僅供指引。Core 會重新檢查每個實機請求，包括直接或過期的 API 請求。WebUI 僅提供正常 Product 模式，不提供 validation override，也不能透過 raw job 開放待驗證範圍。

### 保護（Protection）與進階診斷（Advanced Diagnostics）

| 指令 | 用途與注意事項 |
| --- | --- |
| 清除保護（Clear protection） | 作用於 OVP/OCP 保護狀態。僅在了解跳脫原因後使用。 |
| 清除狀態／錯誤（Clear Status / Errors） | 清除儀器狀態及錯誤，但不清除 OVP/OCP protection latches。 |
| 取得功能（Get capabilities） | 查詢儀器功能。 |
| 讀取裝置資訊（Read device information） | 查詢儀器身分。 |
| 讀取錯誤（Read errors） | 讀取錯誤佇列；此次傳回的項目會從佇列移除。 |

進階診斷是檢查／診斷工具，不是輸出工作流程。

#### 快照與還原（Snapshot and Restore）

建立快照（Create snapshot）用於擷取儀器狀態；還原快照（Restore snapshot）可能重新套用儲存的設定值、輸出狀態及保護狀態。使用預覽還原計畫（Preview restore plan）可查看還原步驟，不開啟 VISA、不鎖定硬體，也不變更儀器。

**安全注意：** 實機執行前請檢查所選快照，可行時先使用規劃（Dry-run）。

### 觸發（Trigger）與脈衝工作流程

觸發及 LIST 控制需要精確的型號與連線支援。

| 觸發條件 | 行為 |
| --- | --- |
| 立即（Immediate） | STEP 觸發（Trigger step）／LIST 觸發（Trigger list）在送出 `INIT` 時開始，因此不使用指令表單的立即觸發（Fire now）或 LIST 工作流程編輯器的觸發（Fire）。 |
| BUS + 等待完成（Wait complete） | 必須在同一指令勾選相應控制項：指令表單的立即觸發（Fire now），或 LIST 工作流程編輯器的觸發（Fire）。 |
| LIST 非同步持續執行 | 必須勾選目前工作區的控制項：指令表單的保留設定（Leave configured），或工作流程編輯器的保留觸發設定（Leave configured），避免執行中還原 Trigger/LIST 設定。 |

#### 完成脈衝

- 短暫開啟輸出（Cycle output）指令表單的完成時送出觸發脈衝（Trigger pulse when finished）核取方塊等完成脈衝控制，以及序列（Sequence）的觸發脈衝（Trigger pulse）動作，可能暫時改變觸發與後面板接腳設定。
- 後面板接腳（Rear pins）不是輸出通道。
- 目前支援的脈衝工作流程限 E36312A。

**安全注意：** 在 E36312A 上，送出觸發（Trigger fire）會送出整台儀器的 `*TRG`。全域 `*TRG` 可能影響其他已準備的 BUS 觸發行為；請在了解周邊觸發狀態後才使用脈衝選項。

### 輸出工作流程狀態（Output Workflow State）

#### 輸出啟用

| 工作流程 | 輸出啟用控制項 |
| --- | --- |
| 單段逐步輸出（Ramp） | 啟用輸出（Enable output） |
| 多段逐步輸出（Ramp list） | 自動啟用各通道輸出（Auto-enable output for each channel） |

- 已勾選：先套用必要的初始設定值，再啟用輸出。
- 未勾選：保留原本的輸出狀態。

**安全注意：** 正常完成後，由工作流程啟用的輸出會保持 ON。測試結束後請明確關閉。

#### 迴圈執行

單段逐步輸出（Ramp）、多段逐步輸出（Ramp list）及序列（Sequence）提供啟用迴圈（Enable loop）核取方塊。

| 啟用迴圈（Enable loop） | 迴圈次數（Loop count） | 總執行次數 |
| --- | --- | --- |
| 關閉 | 隱藏 | 1 |
| 啟用 | 顯示欄位，2～10,000 | 指定次數 |

迴圈次數是工作流程的總執行次數，不是額外重複次數。單段逐步輸出與多段逐步輸出只有啟用迴圈時，才會在脈衝時機（Pulse timing）提供迴圈完成（Loop complete）。

#### 單段逐步輸出（Ramp）通道選擇

- 通道（Channel）依所選或偵測到的型號，提供單一通道、支援的通道組合及多通道型號的全部（All）。
- 所選通道共用相同電流與電壓設定，採同步步進（lockstep）；所有所選通道成功後，該電壓步驟才算完成。
- 選擇通道組合或全部（All）時，通道（Channel）與電流 (A)（Current(A)）下方會顯示共用參數及同步步進提示；單一通道不顯示提示，也不留下空白列。

#### 多段逐步輸出（Ramp list）通道選擇

- 每個逐步輸出區段（Ramp Segment）有自己的通道組合選擇器；全部（All）會儲存為明確的通道清單。
- 多通道區段採同步步進，進度及脈衝以邏輯電壓步驟計算，不乘上通道數。
- 脈衝觸發通道由 Core 內部選擇。

**E3646A：** 勾選自動啟用各通道輸出時，多段逐步輸出會先為清單中會使用到的每個通道寫入第一組安全設定值，再一次啟用全域輸出。

#### JSON 載入／儲存

使用下列控制項來處理可重複的工作流程。

| 工作區 | 載入 | 儲存 |
| --- | --- | --- |
| 多段逐步輸出（Ramp list） | 載入多段逐步輸出（Load Ramp List），v2～v5 | 儲存多段逐步輸出（Save Ramp List），v5 |
| 序列（Sequence） | 載入序列（Load Sequence） | 儲存序列（Save Sequence），v2 |
| LIST 觸發（Trigger list） | 載入觸發清單（Load Trigger List） | 儲存觸發清單（Save Trigger List） |
| 快照（Snapshot） | 載入快照（Load Snapshot） | 儲存快照（Save Snapshot） |

多段逐步輸出與序列儲存時皆明確寫入 `loop_count`，包含單次執行的 1。

**隱私注意：** 請勿將私人實驗室資源字串儲存在可分享的檔案中，除非檔案刻意限制為本機使用。

## 作業結果（Job Result）

送出的指令出現在作業結果區。選擇工作後，可在結果詳細資料（Result Detail）查看狀態及原始 JSON。

典型的原始工作狀態包括已接受（`accepted`）、已開始（`started`）、進行中（`progress`）、已完成（`finished`）、失敗（`failed`）、已要求取消（`cancel_requested`）及已取消（`cancelled`）。失敗工作應在結果 payload 中包含錯誤訊息。

### 執行模式

在裝置選項（Device options）選擇不使用硬體的模式。

| 模式 | 選擇欄位與可選項目 |
| --- | --- |
| 模擬（Simulate） | 模擬型號（Simulation model）：僅實體型號。 |
| 規劃（Dry-run） | 規劃目標（Planning target）：實體型號或規劃設定檔。 |

兩者都會停用 VISA 資源、掃描、序列埠設定與即時資料，不開啟或鎖定真實硬體。

模擬會執行支援的指令，並在同一 WebUI runtime 的不同工作間保留各型號的模擬設定與輸出狀態。支援的工作完成後，基本控制區顯示模擬讀回值。規劃模式僅規劃指令，不變更模擬狀態。重新啟動 WebUI backend 會重設模擬器。模擬量測使用簡化的固定負載模型，不代表實機量測。

### 安全與結果驗證

- 對實機 raw API jobs，選用的 `runtime.expected_model_id` 是 canonical 安全防護；在解析廠商及型號 IDN 後檢查，不符時於 setup 或 write SCPI 前失敗。
- 瀏覽器從 scan/job IDN metadata 取得型號支援資訊。假的 resource 字串不代表任何型號。
- 停用或隱藏畫面不是安全邊界；對不支援的型號、指令或模式，WebUI backend 與 Core 仍會拒絕直接提交的 `/api/jobs`。

### JSON 檔案與結果

使用工作區的載入／儲存控制項來處理可重複的工作流程。JSON 值必須符合要求的型別，例如字串 `"false"` 不是布林值。還原前，快照必須具有受支援的文件版本、身分資訊及完整通道記錄。檔案或請求被拒絕時，請查看工作錯誤訊息。

## 停止與取消

在同一分頁重新整理時，若瀏覽器允許工作階段儲存且伺服器未重新啟動，可繼續追蹤或停止原本的實機或模擬 Ramp、Ramp List 或 Sequence。頁面預設回到實機模式，不會恢復寫入授權、重新送出工作或啟動監看。

若要停止單段逐步輸出（Ramp）、多段逐步輸出（Ramp list）或序列（Sequence），請使用停止（Stop）。顯示正在停止...（Stopping...）時，請等候清理完成。

如果工作尚未啟動，取消動作能很快完成。如果真實的硬體工作已經在執行中，取消將採協作模式：WebUI 請求取消並等待 Core 清理完成。

**安全注意：** 除非有外部安全考量，否則請勿關閉瀏覽器或強制終止程序來打斷正常的清理過程。清理與解除遠端／轉為本機（release/local）的行為由 Core 處理，可能需要一些時間。

結束（`Quit`）會要求取消目前所有 WebUI 工作（包含即時資料），並等待正常清理完成後才停止本機伺服器。若清理或伺服器關閉無法在逾時前完成，啟動器會保持開啟並顯示 `Shutdown incomplete`，讓您處理問題後再次嘗試。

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
占用所選 port 的服務後，再點擊啟動（`Start`）。

若啟動器回報 bind 該 port 的存取被拒絕，表示 Windows 拒絕這個特定 port，常見於
port 落在本機保留或排除的 TCP port 範圍內。請改用其他 port，或請系統管理員釋放
該 port 範圍。

### 掃描裝置（Scan Device）找不到任何東西

檢查下列事項：

- 儀器已開機；
- USB、LAN 或適用的 ASRL／RS-232 連線已接妥；
- VISA 驅動程式可看到儀器；
- 沒有其他程式佔用資源；
- 此電腦已安裝正確且可載入的 VISA 後端。

您仍可手動輸入已知的 VISA 資源。

### 執行（Run）被封鎖

閱讀畫面上可見的驗證訊息與結果詳細資料（Result Detail）。常見原因為缺少資源、缺少必填指令欄位、不支援的型號或精確連線範圍、不安全的設定點，或實機影響輸出的指令缺少寫入授權／必要確認。
選擇預期型號（Expected model）不會解鎖停用的指令；它只用於 no-hardware 規劃，或在實機模式檢查連線儀器的 `*IDN?` model。

### 輸出按鈕看起來不是最新狀態

啟動或重新整理即時資料（Live Data）。WebUI 會避免將過時的輸出狀態當成最新的事實來顯示。

### 指令顯示忙碌中

真實硬體指令由 WebUI 的硬體鎖定進行序列化。請等待目前的指令與清理完成，或僅在這是操作員刻意要做的動作時才進行取消。

### 即時資料（Live Data）回報過時或錯誤狀態

檢查資源、連線，以及是否有其他指令佔用了硬體 I/O。即時資料不會覆蓋真實的指令執行。

## 操作員安全注意事項

- 在執行影響輸出的指令前，請使用唯讀的即時資料（Live Data）。
- 首次實機檢查應保持低電壓/電流，並明確指定通道。
- 在啟用輸出前，確認電流限制。
- 請將 `channel all` 視為刻意的多通道動作。
- 在理解觸發（trip）原因前，請勿清除保護。
- 將觸發與 LIST 工作流程視為進階操作。
- 在可行情況下，斷開 DUT 之前請停止或關閉輸出。

## 更多產品文件

- [支援型號](../core/supported-models.zh-TW.md)：目前 Product support matrix 與型號特定限制。
