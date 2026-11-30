# Ethereum RiskFlow Lab

Nguyên mẫu nghiên cứu cho đề tài **Mô phỏng và cảnh báo luồng tiền rủi ro trên Ethereum Mainnet bằng Agent-Based Model, temporal transaction graph và kiểm chứng trên Sepolia Testnet**.

Hệ thống không kết luận một địa chỉ là phạm pháp. Điểm rủi ro chỉ dùng để ưu tiên trường hợp cần xem xét và luôn đi kèm lý do.

## Thành viên Nhóm 2

| Mã sinh viên | Họ và tên | Vai trò chính |
|---|---|---|
| B23DCTC081 | Vũ Thị Hà Nhi | Điều phối nghiên cứu, nội dung và đánh giá |
| B23DCTC095 | Châu Tuấn Thành | Dữ liệu Mainnet và temporal graph |
| B23DCTC005 | Nguyễn Duy Anh | ABM, risk scoring, Sepolia và dashboard |

## Các mô-đun

- `riskflow.rpc`: đọc log `Transfer` USDC đã xác nhận từ Ethereum Mainnet.
- `riskflow.graph`: dựng temporal directed weighted graph và trích xuất đặc trưng.
- `riskflow.abm`: sinh kịch bản bình thường, fan-out, fan-in, relay và thích nghi.
- `riskflow.risk`: chấm điểm 0-100 kèm reason codes.
- `riskflow.pipeline`: tạo artifact dữ liệu, graph, cảnh báo và metrics.
- `riskflow.server`: dashboard local không cần thư viện web ngoài.
- `contracts`: MockUSDC, AgentRegistry, ScenarioRecorder và RiskAlertRegistry cho Sepolia.

## Chạy nhanh không cần cài thư viện ngoài

Yêu cầu Python 3.11 trở lên.

```powershell
Copy-Item .env.example .env
python scripts/run_abm_demo.py
python scripts/run_dashboard.py
```

Trên máy đang dùng Codex, có thể chạy gọn bằng:

```powershell
.\start_demo.ps1
```

Mở `http://127.0.0.1:8080`. Lệnh đầu tạo dữ liệu ABM có nhãn đã biết, temporal graph, cảnh báo và metrics.

## Lấy dữ liệu USDC thật từ Mainnet

Đặt `MAINNET_RPC_URL` trong `.env`, sau đó:

```powershell
python scripts/run_mainnet.py --blocks 120
python scripts/run_dashboard.py
```

Hoặc:

```powershell
.\start_demo.ps1 -UseMainnet -Blocks 120
```

Pipeline lấy block mới nhất, trừ số confirmation, quét log theo từng chunk và lưu:

- `data/raw/mainnet_usdc_<from>_<to>.csv`
- `data/raw/mainnet_usdc_<from>_<to>.manifest.json`
- `data/processed/graph.json`
- `data/processed/alerts.json`
- `data/processed/metrics.json`

Nếu endpoint công cộng giới hạn `eth_getLogs`, giảm `RPC_BLOCK_CHUNK` hoặc dùng RPC riêng. Dữ liệu đầu vào được khóa bằng phạm vi block và SHA-256 trong manifest.

## Chạy kiểm thử

```powershell
python -m unittest discover -s tests -v
```

## Đánh giá nhiều seed và tái lập offline

Có thể chạy trực tiếp từ dashboard local: mở **Chạy nhiều lượt, so sánh kết quả**, nhập số tác tử/bước, seed chọn ngưỡng, seed đánh giá và các mức cường độ rồi bấm **Chạy thí nghiệm**. Mặc định là 21 lượt (2 seed chọn ngưỡng + 5 seed đánh giá) × 3 cường độ. Hai tập seed phải tách biệt. Không cần RPC, ví hoặc private key.

Dashboard lưu mỗi thí nghiệm trong `data/results/experiments/<id>/` (bỏ qua trong Git), cho chọn lại lịch sử sau khi tải lại trang hoặc khởi động lại server. Biểu đồ so sánh amount, fan-in/out và bộ luật trên tập đánh giá; bảng hiển thị từng lượt, confusion matrix và metrics. Bấm **Xem graph** để xem dữ liệu đúng lượt; bấm **Xem lại demo hiện tại** để quay về dữ liệu demo. Báo cáo JSON tải về chứa cấu hình/ngưỡng và toàn bộ kết quả. Thực nghiệm không ghi đè artifact demo.

Mỗi dòng có **Đọc nhận xét lượt…** để diễn giải số phát hiện, bỏ sót, cảnh báo nhầm và ngưỡng của bộ phát hiện đang chọn. Khi mở graph, phần **Nhận xét lượt đang chọn** còn thống kê riêng phân tán, gom tiền, chuyển tiếp, adaptive và nhóm bình thường. Recall theo hành vi chỉ tính ví quan sát có vai trò nhãn cuối cùng, không phải độ chính xác phân loại đa lớp; nhóm vắng mặt ghi chưa có dữ liệu. Phần **Nhận xét riêng theo cường độ** tổng hợp trên seed evaluation, so sánh thay đổi F1 theo các seed ghép cặp; không suy luận quan hệ nhân quả hoặc ý nghĩa thống kê. Các nhận xét được sinh bằng mẫu câu từ số liệu, không gọi AI bên ngoài.

Thí nghiệm mới lưu `by_behavior` trong kết quả từng detector. Báo cáo lịch sử được giữ nguyên; khi mở lượt cũ, phân tích theo hành vi được tính lại từ CSV/manifest đã kiểm tra bằng mã hiện tại, kèm `analysis_code` trong API chi tiết. Nhận xét từng lượt vẫn dùng metrics/ngưỡng đã lưu. Tỷ lệ chưa xác định do thiếu mẫu được diễn giải rõ thay vì coi là kết quả tốt.

Trung bình/độ lệch chuẩn chỉ mô tả các lượt đã chạy; cùng seed được dùng ở nhiều cường độ nên không coi tất cả lượt là mẫu độc lập. Mức severity trên graph vẫn cố định (medium từ 40, high từ 70), khác ngưỡng phân loại chọn trong thực nghiệm. Số liệu tổng hợp chưa chứng minh hiệu quả phát hiện vi phạm trên Mainnet. Lịch sử dashboard chỉ liệt kê thí nghiệm tạo qua giao diện, không tự nhập các thư mục output CLI có sẵn.

Giao diện xử lý tối đa 20 seed mỗi tập, 5 cường độ, 100 lượt, 1.000 tác tử, 200 bước và ngân sách 2 triệu tác tử × bước × lượt; mỗi server chạy một thí nghiệm tại một thời điểm. Dùng CLI dưới đây cho nghiên cứu lớn hơn. Dashboard mặc định chỉ phục vụ tại `127.0.0.1`.

```powershell
python scripts/evaluate_simulation.py run --calibration-seeds 101 102 --evaluation-seeds 201 202 --intensities 0 0.55 1 --agents 120 --steps 24 --output data/results/consistency-small
python scripts/evaluate_simulation.py snapshot --csv data/results/consistency-small/006-evaluation-seed-201-a-0.0/transfers.csv --manifest data/results/consistency-small/006-evaluation-seed-201-a-0.0/manifest.json --output data/results/consistency-small/snapshot-check.json
```

Chọn thư mục/file output mới khi chạy lại; chương trình không ghi đè kết quả có sẵn. Ngưỡng amount, fan-in/out và bộ luật chỉ được chọn trên seed calibration; evaluation dùng cùng ngưỡng đã khóa. CSV, cấu hình, nhãn, checksum, phiên bản mã và kết quả từng lần/tổng hợp được lưu dưới output, không đưa vào Git. Lệnh snapshot chỉ đọc dữ liệu local, không gọi RPC. Xem [phương pháp](docs/SIMULATION_METHOD.md) và [thực nghiệm](docs/EXPERIMENTS.md).

Demo ABM lưu `data/raw/abm_seed_<seed>_<config_hash>.csv` và manifest tương ứng; manifest chứa toàn bộ cấu hình. Chỉ ví có giao dịch trong graph thuộc universe đánh giá, khác tổng tác tử đã tạo. Reason code `OBSERVED_BURST` mô tả hoạt động dồn dập trong tập quan sát, không phải tuổi ví; `seed_hops` là khoảng cách không hướng. Điểm 0–100 không phải xác suất phạm pháp.

## Sepolia

Phần hợp đồng dùng Hardhat 3 và Node.js 22 trở lên:

```powershell
cd contracts
npm ci
npx hardhat test
npx hardhat ignition deploy ignition/modules/RiskFlow.ts --network sepolia
```

Kiểm thử local không cần RPC hoặc khóa ví Sepolia. Khi chuyển project giữa Windows, macOS hoặc Linux, chạy lại `npm ci` trong `contracts` để cài đúng binary và quyền thực thi; không sao chép `node_modules` từ máy khác. Xem [runbook](docs/SEPOLIA_RUNBOOK.md) nếu gặp lỗi khởi động Hardhat.

Trước khi deploy, đặt `SEPOLIA_RPC_URL` và `SEPOLIA_PRIVATE_KEY` trong `.env` ở thư mục gốc. Chỉ dùng ví thử nghiệm không chứa tài sản Mainnet. Sau khi deploy, dùng `python scripts/export_sepolia_scenario.py` để tạo payload replay từ artifact ABM.

Replay hiện tại chỉ ghi nhận các cạnh kịch bản bằng event `ScenarioTransfer`, không chuyển MockUSDC thực giữa các ví tác tử. ScenarioRecorder mới phân biệt chưa bắt đầu / đang chạy / hoàn tất; chỉ admin được thao tác, scenarioId không được dùng lại. Bằng chứng Sepolia đã lưu thuộc phiên bản hợp đồng trước thay đổi này; không phải bằng chứng triển khai hợp đồng mới.

## Giới hạn

- Một địa chỉ không tương đương một cá nhân hoặc tổ chức.
- Fan-in, fan-out và relay cũng xuất hiện trong hoạt động hợp pháp.
- Endpoint RPC công cộng có thể giới hạn truy vấn.
- ABM là stress test có kiểm soát, không thay thế bằng chứng Mainnet.
- Sepolia chỉ chứng minh luồng kỹ thuật, không đại diện thanh khoản hay chi phí Mainnet.

## Tài liệu dự án

- [Quy trình đóng góp và lịch sử Git](docs/GIT_WORKFLOW.md)
- [Kiến trúc hệ thống](docs/ARCHITECTURE.md)
- [Phương pháp mô phỏng và tính nhất quán](docs/SIMULATION_METHOD.md)
- [Thiết kế thí nghiệm](docs/EXPERIMENTS.md)
- [Hướng dẫn vận hành Sepolia](docs/SEPOLIA_RUNBOOK.md)
- [Bằng chứng kiểm chứng Sepolia](docs/SEPOLIA_EVIDENCE.md)

## Nguồn kỹ thuật chính

- Google Cloud Blockchain Analytics Ethereum schema: https://docs.cloud.google.com/blockchain-analytics/docs/schema
- Ethereum network documentation: https://ethereum.org/developers/docs/networks/
- Circle USDC on Ethereum: https://www.circle.com/multi-chain-usdc/ethereum
- Hardhat 3: https://hardhat.org/docs/getting-started

