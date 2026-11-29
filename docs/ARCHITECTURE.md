# Kiến trúc hệ thống

```text
Ethereum Mainnet RPC
        |
        v
USDC Transfer ingestion --> CSV + manifest SHA-256
        |
        v
Temporal graph builder --> node/edge features
        |                         ^
        v                         |
Explainable risk score         ABM scenario engine
        |                         |
        +-----------+-------------+
                    v
          JSON artifacts + dashboard
                    |
                    v
          Sepolia replay payload
                    |
                    v
   MockUSDC + registries + event evidence
```

## Ranh giới tin cậy

- Mainnet được đọc, không ký giao dịch và không di chuyển tài sản.
- ABM sinh dữ liệu có ground truth để stress test, không được gọi là bằng chứng Mainnet.
- Sepolia chỉ ghi hành vi thử nghiệm bằng MockUSDC và event.
- Replay hiện tại ghi event mô tả cạnh, không chuyển MockUSDC giữa các tác tử. Thành công event/receipt không xác nhận độ chính xác detector.
- ABM lập lịch trước, rồi quyết toán theo timestamp và thứ tự lập lịch bằng micro-unit nguyên; nhãn chỉ suy ra từ giao dịch thành công. Xem [phương pháp](SIMULATION_METHOD.md).
- Private key chỉ được đọc từ biến môi trường, không lưu trong repository.

## Artifact

| Artifact | Mục đích |
|---|---|
| `mainnet_usdc_*.csv` | Sự kiện Transfer đã chuẩn hóa |
| `*.manifest.json` | Block range, confirmation, checksum và nguồn |
| `graph.json` | Graph rút gọn cho dashboard |
| `alerts.json` | Score, severity và reason codes |
| `metrics.json` | Thống kê dữ liệu hoặc đánh giá ABM |
| `sepolia_payload.json` | Cạnh tổng hợp đại diện để ghi event kịch bản; không phải chuỗi chuyển token thực |
| CSV + manifest ABM schema 2 | Dữ liệu, cấu hình đầy đủ, nhãn thành công, ngưỡng, phiên bản mã và checksum |
| output thực nghiệm | Từng lần chạy, chọn ngưỡng trên calibration, thống kê theo cường độ và seed; bỏ qua trong Git |

