# Powers Tool CLI 使用者指南

本指南針對取得已建置之 CLI 執行檔或已安裝 `powers-tool` 命令的操作員，說明正常產品操作、重要限制與安全行為。型號支援的權威文件是 [支援型號](../core/supported-models.zh-TW.md)；本指南說明通用流程與操作員需要的型號差異，不複製整份支援矩陣。各命令的專屬選項與使用方式可使用 `powers-tool <command> --help` 查詢。

## 選擇操作介面

Windows Release 提供三種操作入口。請依使用情境選擇介面；不要讓不同程式同時控制同一台實體電源供應器。

| 程式 | 用途 |
| --- | --- |
| `powers-tool.exe` | CLI 指令、腳本與自動化。 |
| `powers-tool-webui-launcher.exe` | 在本機瀏覽器使用 WebUI。 |
| `Powers Tool.exe` | 以桌面視窗使用相同的 WebUI。 |

本指南介紹 CLI。若要操作圖形介面，請啟動 Browser WebUI 或 Desktop 並開啟其內建 Help。`powers-tool-webui-host.exe` 是 Desktop 內部程式，並非另一種操作入口。

## 啟動 CLI

在包含 CLI 執行檔的資料夾中開啟 PowerShell 並檢查：

```powershell
.\powers-tool.exe --version
```

正式 Windows release 請解壓縮帶版本號的 Desktop ZIP，並從 application root
使用 CLI 執行檔：

```text
powers-tool-<version>-windows-x64.zip
\powers-tool-<version>\powers-tool.exe
```

請在以下命令中使用解壓後的路徑。

若為已安裝的命令，請將 `.\powers-tool.exe` 替換為 `powers-tool`：

```powershell
powers-tool --version
```

### VISA 後端

- 正常 Product 使用不設定 `--backend`，並明確透過 IVI（`@ivi`）使用 System
  VISA。IVI runtime 無法載入時會失敗，不會 fallback，也不受
  `PYVISA_LIBRARY` 覆寫。
- 使用 `--backend @py` 明確選擇內附的 PyVISA-py backend；可載入不等於無條件
  取得 Product 支援。
- 只有 E36312A 與 EDU36311A 的 TCPIP + `@py` 開放 Product scope，且只限個別
  接受的子功能：該 backend 上 `sequence` 只允許 `set`、`output-off`、
  `output-on`、`output-state`、`readback` 儀器動作（host-only 的 `wait` 與
  `log` 動作不受該 feature gate 約束），E36312A
  `trigger-step`／`trigger-list` 只開放 BUS source，`immediate` 仍關閉。
- USB + `@py` 仍不支援。指定其他 backend 不會解鎖 Product support；不支援的
  model、command、transport、backend 或 feature 組合仍會 fail closed。

各命令的專屬選項請使用 `powers-tool <command> --help` 查詢。

## 內建說明

CLI 包含完整的 bundled operator Help。若使用已安裝的命令：

```powershell
powers-tool user-guide
powers-tool user-guide --language zh-TW
```

若使用已建置的 Windows 執行檔：

```powershell
.\powers-tool.exe user-guide
.\powers-tool.exe user-guide --language zh-TW
```

這些命令會在預設瀏覽器開啟 bundled CLI User Guide。Help 是隨已安裝或已發行
產品提供的本機／離線內容，因此會與該產品版本相匹配。若只需要單一命令的
參數與選項，請改用 `powers-tool <command> --help`。

## 選擇首次檢查方式

尚未連接電源供應器時，可先執行模擬器診斷；此命令不會開啟 VISA，也不會啟用實體儀器輸出：

```powershell
.\powers-tool.exe doctor --simulate --json
```

已連接儀器時，請依照 [首次實機檢查](#首次實機檢查-first-live-check) 從唯讀命令開始。更多模擬與 Dry-run 範例請參閱 [無硬體檢查](#無硬體檢查)。

## 首次實機檢查 (First Live Check)

在檢查新電腦、VISA runtime、連線或電源供應器設定時，請使用此流程。

1. 確認該儀器可安全地進行查詢，且任何連接的受測物 (DUT) 均能承受現有的輸出狀態。
2. 僅列出目前能回應 `*IDN?` 的 VISA 資源：

```powershell
.\powers-tool.exe list-resources --live-only
```

3. 複製目標儀器確切的資源字串，並設定工作階段變數：

```powershell
$env:POWERS_TOOL_RESOURCE = "USB0::...::INSTR"
```

4. 執行唯讀的身分檢查：

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_RESOURCE" --log-scpi
```

5. 在執行任何輸出動作前，進行唯讀的測量或狀態檢查：

```powershell
.\powers-tool.exe measure --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --log-scpi
.\powers-tool.exe read-status --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
```

對 resource-specific live commands，請使用明確的資源字串。請勿依賴腳本或
無人值守的工作流程來猜測應使用哪台儀器。`list-resources` 與
`list-resources --live-only` 是 discovery commands，可以在沒有預先提供 resource
時列舉 backend 發現的 resources。

## 資源列表

對於正常的實機使用，建議使用：

```powershell
.\powers-tool.exe list-resources --live-only
```

單純的 `list-resources` 是被動的 VISA 探索。當裝置斷線或無法使用時，它可能會顯示過時的快取資源。`--live-only` 會開啟每個找到的資源，查詢 `*IDN?`，並只印出有回應的資源。

診斷過時項目時，比較單純清單與 `--live-only`：出現在單純清單、但不在
`--live-only` 中的資源就是沒有回應者。加上 `--log-scpi` 可看每次 live check
的驗證查詢：

```powershell
.\powers-tool.exe list-resources --live-only --log-scpi
```

將結果複製到自動化流程時，請加上 `--json`：

```powershell
.\powers-tool.exe list-resources --live-only --json
```

## 資源環境變數

使用環境變數可以簡化在同一個工作階段中複製與執行多個命令的操作：

```powershell
$env:POWERS_TOOL_RESOURCE = "USB0::...::INSTR"
$env:POWERS_TOOL_ASRL_RESOURCE = "ASRL1::INSTR"
```

請注意：
* `$env:POWERS_TOOL_RESOURCE` 用於通用的實機 USB/LAN 範例。
* `$env:POWERS_TOOL_ASRL_RESOURCE` 用於 RS-232 / ASRL 範例；下方的型號專屬
  說明會區分 E3646A 與 PSM-2010。
* 這些是為了文件方便而提供的變數，並非隱藏的 CLI 預設值。
* 實機命令仍需要明確提供 `--resource` 參數。

## E3646A RS-232 / ASRL

E3646A 的 Product LIVE 支援僅限 ASRL／RS-232 transport 與 system VISA backend。
Serial overrides 都是選用設定；省略某個欄位時，Powers Tool 會保留對應的 VISA
設定。目前
可用的 command inventory 請以 [Product LIVE exact-scope matrix](../core/supported-models.zh-TW.md#product-live-exact-scope-matrix)
為準。

`identify` 與 `verify` 僅是 diagnostic，不會開啟其他 command。Protection、
Trigger、Snapshot、Restore、completion pulses 與 native LIST 不屬於 E3646A 的
Product-open scope；完整指令清單（含其他不可用指令）請以上述 matrix 為準。

執行任何 E3646A 實機輸出命令前，請確認實體接線已檢查完成，且要求的
電壓/電流限制對連接負載是安全的。E3646A 使用 `INST:NSEL` 做通道預選；`OUTP ON/OFF`
是全域輸出啟用/停用行為，即使命令接受通道參數，啟用或停用輸出仍可能影響
儀器整體輸出狀態。

### 輸出與工作流程限制

E3646A 的 `ramp-list` 與 `sequence` 是 software workflows，不是 native LIST。
Sequence 只允許目前支援的 read-only/output 儀器 steps 加上 host-only
`wait`／`log` steps；Protection、Trigger、Snapshot、Restore、native LIST 與
completion-pulse steps 不支援。

### 資源及序列埠設定

每個 PowerShell 工作階段設定一次 ASRL 資源：

```powershell
$env:POWERS_TOOL_ASRL_RESOURCE = "ASRL1::INSTR"
```

單純的 `list-resources` 通常不需要序列設定：

```powershell
.\powers-tool.exe list-resources
```

如果 Keysight IO Libraries Suite / Connection Expert 已經設定好 ASRL 資源，請嘗試進行唯讀檢查而不覆寫這些設定：

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE"
```

若要為單一命令明確套用序列設定，請僅傳遞您要覆寫的欄位。E3646A 的出廠預設範例為 9600 baud、8 data bits、none parity、2 stop bits 與 DTR/DSR 握手，但儀器前控制板的設定可能已被修改：

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --serial-baud-rate 9600 --serial-data-bits 8 --serial-parity none --serial-stop-bits 2 --serial-flow-control dtr_dsr --serial-remote --serial-local-on-close
```

`--serial-remote` 會發送 `SYST:REM`。`--serial-local-on-close` 會在清理時盡最大努力發送 `SYST:LOC`。這些設定會影響遠端/本機狀態，且僅在明確要求時才會發送。

### 唯讀範例

實用的唯讀/狀態範例：

```powershell
.\powers-tool.exe identify --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --serial-remote --serial-local-on-close
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --serial-remote --serial-local-on-close
.\powers-tool.exe measure --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 2 --serial-remote --serial-local-on-close
.\powers-tool.exe output-state --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --serial-remote --serial-local-on-close
```

對於 PowerShell 中的序列讀取/寫入終止字元，請儘量使用別名：`CR`、`LF`、`CRLF` 或 `NONE`。`NONE`、省略或空白終止字元表示不覆寫 VISA 設定。

## PSM-2010 RS-232 / ASRL

PSM-2010 的 Product LIVE 操作同樣只開放文件所列的 ASRL／RS-232 + system VISA
scope。它使用 CH1 與全域 output control，Live Data 可回報目前實際的 LOW/HIGH
operating range。與 E3646A 不同，其接受的指令除唯讀、設定點／輸出、ramp 與
software-sequence workflows 外，還包括 protection 狀態／設定、
snapshot／restore 與 `validate-readonly`；Powers Trigger commands、
OCP-delay 設定與 `measure-all` 不支援。其 snapshot 會記錄 LOW/HIGH range。

不要假設 E3646A 的 factory serial 範例也適用於 PSM-2010。本指南沒有為 PSM-2010
定義 factory serial profile；請依實際儀器與 VISA 設定操作，只有在環境確實需要時
才明確覆寫 serial settings：

```powershell
.\powers-tool.exe verify --resource "$env:POWERS_TOOL_ASRL_RESOURCE"
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --json --log-scpi
.\powers-tool.exe validate-readonly --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --json --log-scpi
.\powers-tool.exe output-off --resource "$env:POWERS_TOOL_ASRL_RESOURCE" --channel 1 --json --log-scpi
```

目前 PSM-2010 command scope 請參閱
[支援型號](../core/supported-models.zh-TW.md)。

## EDU36311A 注意事項

EDU36311A 依循上方 E36312A 的 USB/TCPIP 流程（三通道），包括唯讀、輸出與
protection 指令。操作員需要的差異是：EDU36311A 沒有 native Trigger/LIST、
`measure-all`、`snapshot` 與 `restore-from-snapshot`，且其
`protection_features` 值與
E36312A 相同。Exact scope 請參閱
[支援型號](../core/supported-models.zh-TW.md)。

## 唯讀工作流程

驗證儀器時，請先使用唯讀命令：

```powershell
.\powers-tool.exe identify --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
.\powers-tool.exe protection-status --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
.\powers-tool.exe validate-readonly --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
```

這些命令會查詢身分、程式設定點（`readback`；測量值請用 `measure`）、狀態或
保護狀態。它們不會刻意啟用輸出。`validate-readonly` 適用於 E36312A、
EDU36311A、PSM-2010，不適用於 E3646A。

## 遙測記錄

同時執行多個程序或工作時，請各自指定不同的 CSV 路徑。多個寫入者共用同一檔案時，工具無法保證資料完整。

CLI `log` 執行有界的唯讀 telemetry，並寫入呼叫者選擇的路徑：

```powershell
.\powers-tool.exe log --simulate --model keysight-e36312a --channel all --interval-sec 1 --samples 5 --csv telemetry.csv --jsonl telemetry.jsonl
```

以下 CSV 示意模擬器的第一筆 telemetry 資料（serial 與程式設定值符合模擬器
預設值；timestamp 會不同），並非真實量測結果，也不是上述 `--channel all`
命令的完整輸出：

```csv
timestamp,resource,resource_alias,model,serial,channel,programmed_voltage,programmed_current,measured_voltage,measured_current,output_enabled,errors
2026-01-01T00:00:00+00:00,USB0::SIM::E36312A::INSTR,,E36312A,SIM000003,1,1.0,0.05,0.0,0.0,False,
```

可檢查時間、通道、設定值、實測值、輸出狀態與 errors。使用 `--channel all` 時，每次採樣可能寫入多個通道的資料列。

Sequence `log` 只是 message/note action；`--log-scpi` 是 SCPI traffic
tracing，不是 telemetry。

## 影響輸出的工作流程

影響輸出的命令需要明確指定。使用前，請確認儀器型號、通道、DUT 接線、電壓、電流限制與保護設定。

在不啟用輸出的情況下設定較低的設定點：

```powershell
.\powers-tool.exe set --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage 1 --current 0.05 --json --log-scpi
```

讀回已設定的狀態：

```powershell
.\powers-tool.exe readback --resource "$env:POWERS_TOOL_RESOURCE" --json --log-scpi
```

在不開啟真實硬體的情況下，預覽已實作的輸出啟用計畫：

```powershell
.\powers-tool.exe output-on --dry-run --model keysight-e36312a --channel 1 --json
```

檢查完成後關閉輸出：

```powershell
.\powers-tool.exe output-off --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --json --log-scpi
```

若要進行簡短的快速檢查，請將電壓與電流限制保持在低位，先設定設定點，透過 readback 確認，並在確認 DUT 可承受後才啟用輸出。完成後請關閉輸出。請勿針對未知的資源在無人值守的情況下執行輸出工作流程。

## 進階與安全關鍵工作流程

只有在已確認 instrument identity、channel、current limit、output state 與 DUT
條件後，才使用進階 command families。

`protection-set` 會修改 protection configuration。`clear-protection` 會清除
protection state，應只在已了解 trip 原因後使用。可行時，先使用 dry-run 預覽支援的
protection 變更。實機 `protection-set`、`clear-protection`、
`restore-from-snapshot` 一律需要 `--confirm`。實機執行（非 simulate 或
dry-run）時，啟用輸出的指令（未使用 `--no-output` 的 `apply`、`output-on`、
`cycle-output`、`smoke-output`，以及啟用輸出的 ramp/ramp-list）只有在受檢
設定點同時滿足 voltage > 0 且 current > 0，且任一值超過其已設定的 safety
門檻時才需要 `--confirm`。自動化時，結束代碼 0 表示指令完成，但有些結果
記錄於資料而非 exit code（例如 `snapshot-diff` 有差異、`result: "failed"`
的 `hardware-report`、未給 `--resource` 時 `doctor` 的 backend 不可用、
`data.status: "failed"` 的 `sequence`）；1 表示儀器指令連線、backend 或執行
失敗（含 `--save-json` 存檔與 `log` 輸出寫入失敗）；2 表示指令或參數被
拒絕，含多數輸入／輸出檔案讀寫錯誤、`snapshot_compare_failed`／
`snapshot_write_failed`、Worker 設定驗證與 lifecycle HTTP 400 回應；3 表示
取消／cleanup、比較／驗證、invalid result／response 或 Worker
lifecycle／runtime 失敗（含 lifecycle `connection_failed` 與非 400 的
`invalid_response`）；130 表示 trigger wait 被中斷，或 Ctrl+C 終止了沒有
cooperative 中斷處理的指令。`*_failed` 後綴本身不決定 exit code。

`snapshot` 會擷取 instrument state，不會刻意啟用 output；`snapshot-diff` 用於比較
已儲存的狀態。`restore-from-snapshot` 可能重新套用已儲存的 setpoints、output state 與
protection state，因此在實機使用前，請先檢查 snapshot 並預覽 restore plan。

Native Trigger STEP/LIST 與 rear-panel pulse 都是具有 exact model/connection scope
的進階操作。在 E36312A 上，BUS `*TRG` 是 instrument-wide，可能同時影響其他已經
arm 為 BUS trigger 的行為。

`Wait complete` 與 `Leave configured` 會影響命令是否
等待完成，以及 trigger/LIST configuration 是否恢復；只有在了解預期 trigger
lifecycle 時才使用。

### 輸出啟用

Ramp 與 Ramp List 不會自行啟用 output，除非明確選擇 output-enable 選項。啟用後，
workflow 會先套用必要的 setpoint，再啟用 output。

**安全注意：** 正常完成時，由 workflow 啟用的
output 會保持 ON；測試結束後請明確關閉。未啟用 output-enable 時會保留原本的
output state。

## 有限工作流程迴圈

### 通道選擇

Ramp 接受 `--channel N` 或 `--channels N,N`，但不可同時使用。多通道 Ramp 會依型號通道順序，將相同電流與電壓路徑套用到所有所選通道。

進度與完成脈衝會在所有通道完成後，以 logical voltage step 計算。既有單通道命令保持相容。

### 迴圈次數

實機執行 `sequence` 時，若開啟輸出的電壓與電流皆為正，且任一超過安全設定中的確認閾值，請先核對所有受影響的通道，再加上 `--confirm`。此選項無法略過額定值或安全上限。

Ramp、Ramp List 與 Sequence 接受 `--loop-count N`，代表完整執行的總次數。

| 值 | 行為 |
| --- | --- |
| 1 | 一般單次執行 |
| 2 | 重新執行一次 |
| 10,000 | 最大總執行次數 |

小於 1、大於 10,000 或不是嚴格整數的值都會被拒絕。Ramp List 與 Sequence 文件的取值順序如下：

1. 明確提供的 CLI 值。
2. 文件值。
3. 舊版支援文件的預設值 1。

### Ramp List 文件格式

Ramp List v5 是目前的文件格式。每個 Segment 使用 `channels`，而且可選擇不同的通道組合；所選通道共用該 Segment 的電流與電壓路徑，並以 lockstep（同步步進）前進。

使用單一 `channel` 的 v2/v3/v4 文件仍可載入與執行。

### 完成脈衝

| 工作流程 | 脈衝時機 |
| --- | --- |
| Ramp | 每個邏輯步驟、每個完整 Ramp iteration，或所有迴圈完成後一次 |
| Ramp List | 每個邏輯步驟、每個 Segment，或所有迴圈完成後一次 |
| Sequence | 既有的 per-Step `trigger-pulse` action，沒有 top-level completion pulse |

Loop-complete timing 至少需要兩次執行.

## 常用指令

下表僅列常用指令，不是完整指令集。完整指令集與各指令選項請用
`powers-tool <command> --help` 查詢。

| 指令 | 典型用途 |
| --- | --- |
| `list-resources --live-only` | 尋找目前能回應 `*IDN?` 的資源。 |
| `verify` | 確認單一明確資源可被開啟並回應。 |
| `identify` | 讀取型號身分。 |
| `measure` | 讀取單一通道的電壓/電流。 |
| `read-status` | 讀取輸出狀態。 |
| `readback` | 讀取程式設定點（測量值請用 `measure`）。 |
| `protection-status` | 讀取保護狀態。 |
| `validate-readonly` | 執行一次唯讀診斷。 |
| `log` | 將有界的唯讀 telemetry 寫入 CLI-owned CSV/JSONL files。 |
| `set` | 設定電壓/電流而不啟用輸出。 |
| `output-on` / `output-off` | 在接受的 exact LIVE scope 上啟用或停用輸出；仍可使用 dry-run 預覽及 simulator 執行。 |
| `safe-off` | 使用支援的安全路徑關閉輸出。 |
| `capabilities` | 使用 `--model` 離線檢查型號 capabilities，或檢查選定 resource。 |

各命令的專屬選項與使用方式請使用 `powers-tool <command> --help` 查詢。

## 無硬體檢查

Dry-run 與 simulator 命令不會開啟真實 VISA 硬體。Dry-run 僅規劃命令；`--simulate` 會在隔離的模擬器執行支援的命令。每次獨立 CLI 執行均從預設模擬狀態開始；若要跨命令保留狀態，請使用 simulate Worker 或 WebUI runtime。模擬輸出與量測不是實機量測，也不代表 LIVE 驗證。當命令需要 model-specific
planning 時，請以 `--model` 傳入 canonical 的 simulation/dry-run model ID，或使用
deterministic SIM resource，例如 `USB0::SIM::E36312A::INSTR`：

```powershell
.\powers-tool.exe capabilities --model keysight-e36312a --json
.\powers-tool.exe set --dry-run --model keysight-e3646a --channel 1 --voltage 1 --current 0.05
.\powers-tool.exe readback --simulate --resource USB0::SIM::E36312A::INSTR --channel all
.\powers-tool.exe trigger-step --dry-run --model keysight-e36312a --channel 1 --source bus --fire
.\powers-tool.exe set --dry-run --profile generic-scpi --channel 1 --voltage 1 --current 0.05
```

`capabilities --model <canonical-model-id>` 是 offline inspection path，不會開啟
VISA，即可回報已註冊的 model capabilities，適合在選擇實機 workflow 前先檢查。

JSON 的 `data.protection_features` 以固定欄位回報各型號的 Protection
設定支援程度：

```json
"protection_features": {
  "ovp_voltage": true,
  "ocp": true,
  "ocp_delay": true,
  "ocp_delay_triggers": ["setting-change", "cc-transition"]
}
```

上例是 E36312A；EDU36311A 的值相同。PSM-2010 的 `ovp_voltage`、`ocp` 為 `true`，
`ocp_delay` 為 `false`，`ocp_delay_triggers` 為 `[]`。
E3646A 的三個旗標皆為 `false`，trigger 清單為空。

`--profile generic-scpi` 僅限 dry-run，且只出現在既有 support matrix 允許 Generic
planning 的命令上。它不可與 `--model` 併用，在 simulator 或 live execution 中都是
無效選項。

在 no-hardware 模式下，不要用 fake 或看似真實的 resource 字串暗示 model。例如
`USB0::FAKE::E36312A::INSTR` 只是 placeholder，不是 model identity。

對 live commands，`--model` 接受 canonical ID（例如 `keysight-e36312a`）並作為
expected-model guard。CLI 仍會查詢 `*IDN?`，並以偵測到的 model 選擇 driver。若指定的
model 與連線 IDN model 不符，命令會在 setup 或 write SCPI 前失敗：

```powershell
.\powers-tool.exe set --model keysight-e36312a --resource "$env:POWERS_TOOL_RESOURCE" --channel 1 --voltage 1 --current 0.05
```

這要求連線的 model 必須是 E36312A，但不會強制使用 E36312A driver。

`--model` 不是 feature unlock。不支援的 model、command、mode、connection、backend 或
feature 組合都會 fail closed。Product LIVE support 以偵測到的 model、command、
transport、backend 與 required feature 為 exact scope；missing 或 pending scope 都會
fail closed。

Feature family 或 no-hardware plan 不代表該 family 中每個命令都是
product-open。請參閱 [exact matrix](../core/supported-models.zh-TW.md#product-live-exact-scope-matrix)。

## 常見問題

如果找不到 `powers-tool.exe`，請確認您位於包含 CLI 執行檔的資料夾中，並使用該資料夾中實際的檔名。

如果找不到實機存活的資源，請檢查儀器電源、USB/LAN 纜線、VISA 驅動程式可見度，以及是否有其他程式佔用了該儀器。

若 numeric/query response 意外包含類似 identity 的資料、不同命令之間的回應看起來錯位或不一致，或 instrument state 意外改變，請先確認是否有另一個獨立 client 正在與同一台 physical instrument 通訊。同一台儀器上的獨立 client 可能互相干擾 SCPI request/response ordering；獨立的 writer 也可能在彼此不知情下改變 instrument state。請先停止其他 client，或選擇可獨占的 validation 時段後再重試。

如果單純的 `list-resources` 顯示舊項目，請在常規操作流程改用 `--live-only`
重新執行；出現在單純清單、但不在 `--live-only` 中的項目就是過時或無回應者。

如果命令拒絕執行，請將其視為安全與 support policy 的結果；CLI 會在執行風險動作前，刻意拒絕不支援的型號、通道、不安全的設定點，以及缺少確認的操作。重試或加入 `--model` 不會啟用不支援的功能。

如果日誌或自動化需要 JSON 輸出，請加上 `--json`。來自 `--log-scpi` 的診斷 SCPI 日誌會分開寫入 (stderr)，讓 JSON stdout 保持可解析狀態。

## 更多產品文件

- [支援型號](../core/supported-models.zh-TW.md)：目前 Product support matrix 與型號特定限制。
