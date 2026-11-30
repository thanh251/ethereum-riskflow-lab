# Thiết kế thực nghiệm

## E1 Chất lượng dữ liệu Mainnet

- Đối chiếu một mẫu log với RPC receipt/explorer.
- Kiểm tra khóa duy nhất `(transaction_hash, log_index)`.
- Ghi số block, confirmation, số bản ghi và SHA-256.

## E2 Baseline

- Baseline số tiền đang triển khai: cảnh báo theo giao dịch có amount lớn nhất chạm vào ví. Ý tưởng percentile trước đây là kế hoạch, không phải kết quả đã triển khai.
- Baseline cấu trúc đang triển khai: max(số người gửi phân biệt, số người nhận phân biệt) đạt ngưỡng chọn trên calibration.
- Mô hình đề xuất: fan-in, fan-out, fast-forward, relay, burst và seed exposure.

## E3 Fidelity của ABM

So sánh Mainnet và ABM theo:

- phân phối amount;
- in/out degree;
- số đối tác;
- inter-arrival time;
- tỷ lệ relay và motif nhiều bước.

## E4 Stress test thích nghi

Chạy nhiều giá trị `adaptive_intensity` và nhiều seed. Báo cáo precision, recall, F1, false-positive rate và khoảng biến thiên. Không chọn ngưỡng trên tập dùng để báo cáo cuối.

## E5 Sepolia

Đối chiếu số giao dịch kỳ vọng, event `ScenarioTransfer`, event `AlertRaised`, transaction receipt và lượng MockUSDC mint cho operator. ScenarioTransfer hiện chỉ là event, không chuyển token giữa các tác tử. Lỗi faucet, nonce hoặc gas được phân loại là lỗi triển khai, không phải hiệu năng detector.


## E6 Bộ chạy có thể tái lập

Có thể sử dụng bộ chạy này qua dashboard: nhập hai tập seed tách biệt và các cường độ, sau đó xem biểu đồ theo cường độ, bảng metrics gộp trên tập evaluation và từng lượt có nút mở graph. Lịch sử thí nghiệm lưu riêng dưới `data/results/experiments/` và tồn tại qua lần khởi động lại. Đồ thị/alert của từng lượt được tính lại từ CSV đã kiểm checksum; metrics được đối chiếu theo ngưỡng khóa trong báo cáo. Số lần chạy calibration không được đưa vào biểu đồ hoặc thống kê evaluation. Khi chuyển bộ phát hiện trong bảng, graph vẫn dùng điểm bộ luật và severity mặc định; giao diện ghi rõ ngưỡng phân loại để tránh nhầm.

Mặc định UI dùng 5 seed evaluation × 3 cường độ, thay vì chỉ nhìn một demo. Đây là cấu hình khởi đầu, chưa phải kết quả mới được xác nhận trên Mainnet. Các bảng tham chiếu ở dưới vẫn thuộc lượt chạy đã ghi rõ phiên bản; không tự thay bằng kết quả hiện trên dashboard.

Nhận xét tự động có ba cấp: từng lượt (đọc trực tiếp TP/FP/FN/TN và ngưỡng), từng cường độ (F1 trung bình/khoảng dao động, FPR trên các lượt có mẫu âm và thay đổi F1 trên seed ghép cặp), từng loại hành vi của lượt đang chọn. Nhận xét calibration luôn ghi rõ không phải đánh giá độc lập. Không có ví dương/âm hoặc không có cảnh báo thì recall/FPR/precision tương ứng chưa xác định về mặt diễn giải, dù bộ tính metrics giữ quy ước trả 0 cho mẫu số 0.

`by_behavior` tách các vai trò nhãn cuối cùng thành disperse/consolidate/relay/adaptive và normal. Với nhóm dương lưu total/detected/missed/recall; nhóm normal lưu total/false_positives/false_positive_rate. Chỉ tính universe ví quan sát, tỷ lệ nhóm trống là null. Các nhóm dương không chồng lấn nên tổng detected/missed bằng TP/FN; cảnh báo nhầm nhóm normal bằng FP. Đây là đánh giá phát hiện nhị phân theo nhóm nhãn, không đo khả năng dự đoán loại hành vi. Một ví thực hiện nhiều vai trò vẫn chỉ thuộc vai trò nhãn cuối cùng.

Lịch sử trước tính năng này không bị ghi đè hoặc sửa số liệu. API mở từng lượt bổ sung `behavior_breakdown` từ dữ liệu CSV/manifest đã kiểm tra và `analysis_code` của phiên bản phân tích hiện tại. JSON xuất của thí nghiệm mới có `by_behavior`; JSON lịch sử cũ có thể chưa có trường này.

```powershell
python scripts/evaluate_simulation.py run --calibration-seeds 101 102 --evaluation-seeds 201 202 --intensities 0 0.55 1 --agents 120 --steps 24 --output data/results/consistency-small
python scripts/evaluate_simulation.py snapshot --csv data/results/consistency-small/006-evaluation-seed-201-a-0.0/transfers.csv --manifest data/results/consistency-small/006-evaluation-seed-201-a-0.0/manifest.json --output data/results/consistency-small/snapshot-check.json
```

Thư mục/file output phải chưa tồn tại. Có thể đổi đường dẫn để giữ nhiều lần chạy. Không cần RPC, ví hoặc .env. Với CSV Mainnet đã lưu, dùng lệnh snapshot tương tự và manifest Mainnet tương ứng; nếu bỏ manifest thì không kiểm tra được checksum tham chiếu và không phục hồi cấu hình seed address tùy chỉnh.

Cấu hình chung: start_timestamp=1770000000, step_seconds=300; không dùng seed address. Tập calibration 101/102, tập evaluation 201/202, mỗi tập chạy đủ ba cường độ; hai tập không được giao nhau. Bộ chạy chưa tự hiệu chỉnh ABM từ Mainnet. Các trọng số tác tử và luật giữ cố định.

- Lưới chọn ngưỡng amount: 100, 200, 300, 450, 600; fan: 3, 5, 7, 9; rules: 20, 40, 60, 70, 90.
- Chọn riêng mỗi detector theo macro F1 trung bình các lần calibration (gộp cường độ); hòa thì ưu tiên FPR thấp hơn, rồi ngưỡng thấp hơn. Tỷ lệ từng lần được làm tròn 4 chữ số trước tổng hợp.
- Chọn xong và khóa ngưỡng mới sinh dữ liệu evaluation. Không chỉnh ngưỡng dựa trên kết quả evaluation; các luật điểm nội bộ không được tune trong lệnh này.
- Amount là giao dịch lớn nhất chạm vào ví; fan là max số nguồn/đích phân biệt; rules là score đầy đủ. Tất cả dùng cùng giao dịch, nhãn thành công và universe ví có giao dịch, không dùng graph rút gọn của dashboard.
- configuration.json lưu cấu hình/lưới/ngưỡng đã chọn và toàn bộ quá trình chọn trên calibration. Mỗi thư mục con lưu transfers.csv, manifest.json, result.json; report.json có từng lần và thống kê precision/recall/F1/FPR theo split/cường độ/detector (mean, độ lệch chuẩn quần thể, min, max, số lần).
- Manifest lưu seed, cấu hình đầy đủ, nhãn, rule thresholds, cửa sổ graph, seed address, checksum CSV, revision, dirty, hash mã Python và phiên bản Python. metadata.json chứa thời điểm chạy riêng; thời điểm này không phải dữ liệu mô phỏng và không cần giống để metrics tái lập.
- Snapshot schema 2 kiểm tra checksum và nhãn suy ra từ giao dịch thành công trước khi tính lại cả ba detector theo ngưỡng đã lưu. Snapshot không có nhãn schema 2 chỉ có thống kê/cảnh báo; không suy đoán nhãn để báo precision/recall trên Mainnet hoặc CSV lịch sử.
- Lệnh snapshot ghi cả phiên bản tạo dữ liệu lẫn phiên bản phân tích. Muốn tái lập chính xác cần checkout mã tương ứng hoặc đối chiếu hash nguồn; khác revision chỉ vì tài liệu/metadata không nhất thiết làm thay đổi dữ liệu hay metrics.

## Kết quả nhỏ đã thực hiện

Lượt kiểm chứng ngày 29/11/2026 dùng mã `b059995d45dd751ca5f332fd82550fed6d72a755` (working tree sạch), Python 3.13.12, hash mã Python `7a1b345676838c6601845249205a866f02de406b28b7e4f2e2aa1008ef347bd4`. Chạy 120 tác tử × 24 bước, tổng 12 lần (6 calibration + 6 evaluation). Ngưỡng đã chọn: amount=200, fan=3, rules=20. Ngưỡng rules=20 này không thay ngưỡng phân loại demo mặc định 40 hoặc severity. Phân tích lại CSV evaluation seed 201, cường độ 0 cho kết quả cả ba detector trùng hoàn toàn với lần chạy gốc.

Các số dưới đây là trung bình ± độ lệch chuẩn quần thể trên **hai seed evaluation** cho mỗi cường độ; không phải khoảng tin cậy.

| Cường độ | Detector | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|
| 0.0 | amount | 0.1995 ± 0.0060 | 0.9000 ± 0.1000 | 0.3263 ± 0.0146 | 0.6577 ± 0.0167 |
| 0.0 | fan | 0.4472 ± 0.0861 | 0.7000 ± 0.1667 | 0.5215 ± 0.0117 | 0.1786 ± 0.0889 |
| 0.0 | rules | 0.6750 ± 0.0750 | 0.7000 ± 0.1000 | 0.6762 ± 0.0095 | 0.0658 ± 0.0272 |
| 0.55 | amount | 0.1946 ± 0.0113 | 0.8333 ± 0.1000 | 0.3153 ± 0.0220 | 0.6280 ± 0.0001 |
| 0.55 | fan | 0.4472 ± 0.0861 | 0.7000 ± 0.1667 | 0.5215 ± 0.0117 | 0.1786 ± 0.0889 |
| 0.55 | rules | 0.6750 ± 0.0750 | 0.7000 ± 0.1000 | 0.6762 ± 0.0095 | 0.0658 ± 0.0272 |
| 1.0 | amount | 0.1977 ± 0.0113 | 0.8333 ± 0.1000 | 0.3194 ± 0.0221 | 0.6159 ± 0.0005 |
| 1.0 | fan | 0.4472 ± 0.0861 | 0.7000 ± 0.1667 | 0.5215 ± 0.0117 | 0.1786 ± 0.0889 |
| 1.0 | rules | 0.6750 ± 0.0750 | 0.7000 ± 0.1000 | 0.6762 ± 0.0095 | 0.0658 ± 0.0272 |

Đây là đánh giá trên nhãn mô phỏng, không xác nhận khả năng phát hiện hành vi bất hợp pháp trên Mainnet. Chỉ hai seed evaluation cho mỗi cường độ chưa đủ kết luận tổng quát. Fan và rules có cùng chỉ tiêu giữa ba cường độ trong lượt nhỏ này; không suy ra detector miễn nhiễm với mọi hành vi thích nghi, nhất là mẫu chèn chưa đổi độ trễ/tiền theo cường độ. Cần mở rộng seed và kiểm tra fidelity trước khi suy rộng.

CSV và toàn bộ output sinh ra không được commit. Tái tạo bằng lệnh trên để lấy checksum từng CSV và bảng từng lần. Các receipt/score Sepolia có sẵn và mọi số liệu từ phiên bản ABM/nhãn cũ là **kết quả tham chiếu của phiên bản trước**, không thay bằng số chưa chạy hoặc gộp với lượt mới.
