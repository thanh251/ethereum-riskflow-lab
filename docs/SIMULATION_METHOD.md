# Phương pháp mô phỏng và tính nhất quán

## Phạm vi

ABM là phương pháp chính để sinh giao dịch với các hành vi được kiểm soát. Temporal transaction graph hỗ trợ tổng hợp, trích xuất đặc trưng và chấm điểm theo luật. Đây là kiểm thử kịch bản tổng hợp, không phải xác nhận hành vi bất hợp pháp trên Mainnet. Điểm rủi ro không phải xác suất phạm pháp.

Ba nguồn bằng chứng có vai trò riêng:

| Nguồn | Nội dung | Giới hạn |
|---|---|---|
| ABM | Giao dịch tổng hợp và nhãn vai trò theo hành động thành công | Mẫu sinh được thiết kế gần các luật detector; chưa chứng minh tính đại diện cho Mainnet |
| Mainnet | Log Transfer USDC quan sát được trong phạm vi block | Không có nhãn phạm pháp mặc định; không tự tính precision/recall |
| Sepolia | Triển khai registry, ghi ScenarioTransfer/AlertRaised bằng event | Không replay chuyển MockUSDC thực giữa các ví tác tử; không đánh giá hiệu quả phát hiện trên Mainnet |

## Cấu hình và tác tử

[SimulationConfig](../src/riskflow/abm.py) mặc định: 300 tác tử, 24 bước, seed `20261021`, `start_timestamp = 1770000000`, mỗi bước 300 giây, `adaptive_intensity = 0.55`. Timestamp là đồng hồ tổng hợp, không phải ngày chạy. Số dư đầu lấy đều 4.000–20.000 đơn vị và được làm tròn thành số nguyên micro-unit (1 đơn vị = 1.000.000 micro-unit).

Số tác tử phải là số nguyên ít nhất 2; số bước và thời lượng bước là số nguyên dương; timestamp bắt đầu là số nguyên không âm; seed là số nguyên; cường độ phải hữu hạn trong `[0, 1]`. Cấu hình sai gây `ValueError` có tên tham số. Không chấp nhận boolean thay số.

| Loại | Trọng số lấy mẫu | Hành vi khi được chọn |
|---|---|---|
| normal | 0.68 | Xác suất 0.35 gửi 20–450; thời điểm ngẫu nhiên trong bước |
| payment | 0.12 | Bước chia hết cho 6: gửi 15–120 tới tối đa 6 địa chỉ, lệch 0–89 giây; legitimate_fanout |
| disperse | 0.06 | Bước có phần dư 1 khi chia 8: gửi 90–260 tới tối đa 9 địa chỉ, lệch 0–119 giây; risk_fanout |
| consolidate | 0.05 | Bước có phần dư 3 khi chia 8: nhận 70–220 từ tối đa 9 địa chỉ, lệch 0–119 giây; risk_fanin |
| relay | 0.05 | Xác suất 0.70 gửi 120–550, lệch 0–59 giây; risk_relay |
| adaptive | 0.04 | Xác suất 0.70 gửi theo số tiền cơ sở 120–550 và cường độ; risk_adaptive |

Các trọng số không bảo đảm đúng tỷ lệ trong một lần chạy: tối đa sáu vị trí đầu được gán lần lượt các loại để bảo đảm có kịch bản khi số tác tử cho phép. Địa chỉ tổng hợp phụ thuộc seed và chỉ số, không phải ví Mainnet.

Với cường độ `a`, adaptive gửi số tiền yêu cầu `base × max(0.15, 1 − a)` sau `int(step_seconds × a)` giây. Mặc định bằng 45% số tiền cơ sở và trễ 165 giây. Đây là luật tham số hóa, không có học máy, hàm thưởng hay tự cập nhật chính sách từ cảnh báo.

## Lập lịch, thứ tự và số dư

1. Khởi tạo tác tử và bộ sinh ngẫu nhiên theo seed.
2. Tại bước `s`, lấy mẫu không hoàn lại `max(2, int(agents × 0.08))` tác tử và lập các yêu cầu chuyển tiền tại thời điểm `start_timestamp + s × step_seconds + delay`.
3. Tại bước 4, 12, 20 (nếu có), chèn mẫu fan-out → relay → fan-in: tối đa 2 nguồn, tối đa 6 trung gian từ nhóm relay rồi adaptive, một đích consolidate. Tiền yêu cầu 150–310; yêu cầu chuyển tiếp 98.5%; độ lệch lần lượt 0–19 và 45–64 giây. Phần chèn này không giảm tiền/trễ theo cường độ adaptive. Nhóm thiếu dùng tác tử không phải payment làm dự phòng, giữ payment là mẫu âm.
4. Sau khi lập lịch, thực hiện **tất cả** yêu cầu theo `(timestamp, thứ tự lập lịch)`. Nếu timestamp bằng nhau, yêu cầu lập trước được thực hiện trước. Yêu cầu có thể vượt ranh giới bước; vẫn được xử lý theo thứ tự toàn cục.
5. Tiền yêu cầu được làm tròn thành micro-unit nguyên; số tiền thực hiện là `min(yêu cầu, số dư nguồn tại thời điểm thực hiện)`. Bỏ giao dịch không dương và tự chuyển. Trừ nguồn, cộng đích cùng số nguyên này; không phát sinh tiền hoặc số dư âm. Không mô phỏng gas và phí.

CSV chỉ chứa giao dịch thành công. `block_number = sequence // 8`, `log_index = sequence % 8` mã hóa thứ tự lập lịch tổng hợp để phân xử timestamp bằng nhau; không phải block Mainnet. Thứ tự dùng cho graph là `(timestamp, block_number, log_index, tx_hash)`. Với giao dịch ABM, thứ tự này nhất quán với lúc cập nhật số dư. Số tiền trong Transfer/CSV được biểu diễn bằng đơn vị thập phân, nhưng sổ cái nội bộ dùng số nguyên.

## Quy tắc nhãn ví

[labels_from_transfers](../src/riskflow/abm.py) là quy tắc dùng chung cho mô phỏng và phân tích lại CSV. Bắt đầu với normal cho mọi tác tử được tạo; chỉ giao dịch **thành công** mới cập nhật vai trò:

| Nhãn giao dịch | Ví được gán dương |
|---|---|
| risk_fanout | Nguồn → disperse |
| risk_fanin | Đích → consolidate |
| risk_relay / risk_adaptive | Nguồn → relay / adaptive |
| risk_fast_relay / risk_fast_adaptive | Nguồn → relay / adaptive; đích → consolidate |
| normal / legitimate_fanout | Không tạo nhãn dương |

Nếu có nhiều vai trò, hành động rủi ro thành công sau cùng quyết định nhãn vai trò; trạng thái dương được giữ. Giao dịch hợp lệ về sau không xóa một hành động kịch bản dương trước đó. Đối tác ngẫu nhiên của giao dịch không tự trở thành mẫu dương. Tác tử payment không được dùng làm vai trò rủi ro trong mẫu chèn; thanh toán fan-out hợp lệ vẫn là mẫu âm để đo cảnh báo nhầm.

Nhãn mô tả vai trò kịch bản, không phải kết luận về con người hay tính hợp pháp. Snapshot cũ trước schema 2 có thể thiếu nhãn relay/adaptive; không tự áp dụng metrics mới lên nhãn cũ rồi coi là cùng thí nghiệm.

## Graph, điểm và diễn giải

[graph.py](../src/riskflow/graph.py) bỏ giao dịch có một đầu là zero address. Đỉnh là địa chỉ; cạnh có hướng tổng hợp tiền, số giao dịch, thời điểm đầu/cuối của cùng cặp nguồn–đích. Đặc trưng tính trên toàn bộ tập quan sát, chưa phải cửa sổ trượt tự cập nhật.

- `tx_count = in_count + out_count`; fan-in/out đếm địa chỉ đối tác phân biệt.
- `active_span = max(0, last_seen − first_seen)` chỉ là thời gian quan sát, không phải tuổi ví.
- `fast_forward_ratio = fast_out / max(1, out_count)`: một lần gửi được tính nhanh nếu có ít nhất một lần nhận đã được xử lý trước đó trong vòng 900 giây, kể cả đúng 900 giây. Không ghép cặp theo tiền; một lần nhận có thể hỗ trợ nhiều lần gửi.
- `relay_ratio = min(in_amount, out_amount) / max(in_amount, out_amount, 1e-9)`.
- `seed_hops`: BFS tối đa 3 bước trên quan hệ kề **không hướng**. Không áp đặt hướng hoặc thứ tự thời gian của dòng tiền, không chứng minh quyền sở hữu/ý định. Seed address mặc định rỗng; khác seed ngẫu nhiên của ABM.

[risk.py](../src/riskflow/risk.py) giữ cách cộng điểm, chặn trên 100 và giải thích từng luật:

| Reason code | Điều kiện mặc định | Điểm |
|---|---|---|
| FAN_OUT | ≥ 5 địa chỉ nhận | 25 |
| FAN_IN | ≥ 5 địa chỉ gửi | 25 |
| FAST_FORWARD | ≥ 2 lần gửi và tỷ lệ ≥ 0.60 | 25 |
| RELAY_BALANCE | ≥ 2 lần nhận, ≥ 2 lần gửi và tỷ lệ ≥ 0.80 | 17 |
| OBSERVED_BURST | ≥ 4 giao dịch và active_span ≤ 3600 giây | 15 |
| SEED_EXPOSURE | 0 / 1 / 2 / 3 cạnh tới seed trên graph không hướng | 40 / 30 / 20 / 10 |

`OBSERVED_BURST` thay `BURST_NEW`; tham số là `burst_span`/`burst_tx_count`. Mã mới ghi `model_version = rules-v2`; người đọc artifact cũ cần biết reason code cũ không xác định tuổi ví. Severity vẫn low < 40, medium 40–69, high ≥ 70; danh sách cảnh báo mặc định lọc điểm ≥ 20. Ngưỡng phân loại demo vẫn 40. Ngưỡng chọn trong thực nghiệm chỉ dùng cho thực nghiệm đó, không tự đổi ngưỡng demo hay severity.

Graph cho dashboard mặc định rút gọn 250 đỉnh/700 cạnh **sau** chấm điểm; đánh giá dùng toàn bộ đỉnh quan sát.

## Universe và đánh giá

Gọi `U` là tập đỉnh graph, `T` là tập nhãn dương giao với `U`, `P` là tập dự đoán dương giao với `U`. Khi đó:

```text
TP = |P ∩ T|; FP = |P − T|; FN = |T − P|; TN = |U − T − P|
precision = TP / (TP + FP); recall = TP / (TP + FN)
F1 = 2 × precision × recall / (precision + recall)
FPR = FP / (FP + TN)
```

Mẫu số bằng 0 trả về 0; tỷ lệ từng lần làm tròn 4 chữ số. Tổng TP+FP+FN+TN luôn bằng |U|, kể cả U rỗng. `created_agents` đếm tác tử đã tạo, `observed_wallets` đếm ví có giao dịch còn trong graph; không tính tác tử không hoạt động là TN hoặc FN. `agent_labels` của demo đếm nhãn sau mô phỏng của toàn bộ tác tử.

Ba detector so sánh trên cùng CSV, nhãn và U: amount dùng **giao dịch lớn nhất chạm vào ví**; fan dùng `max(số người gửi phân biệt, số người nhận phân biệt)`; rules dùng toàn bộ luật trên. Tham số luật giữ mặc định; chỉ chọn ngưỡng phân loại của mỗi detector trên seed calibration. Seed evaluation phải tách biệt và không được dùng chọn ngưỡng. Cách chạy, kết quả thực nghiệm nhỏ và độ biến thiên nằm trong [EXPERIMENTS.md](EXPERIMENTS.md).

## Tái lập và giới hạn

Manifest lưu cấu hình đầy đủ, nhãn, ngưỡng, seed address, cửa sổ 900 giây, revision Git, trạng thái dirty, hash mã Python, phiên bản Python và checksum CSV. Kết quả thí nghiệm lưu riêng từng lần và tổng hợp. File metadata thời điểm chạy nằm riêng; thời điểm chạy hoặc revision tài liệu có thể khác dù CSV và metrics giống nhau. Dùng cùng mã/cấu hình/seed và môi trường tương thích để tái lập dữ liệu; dùng CSV + manifest để tái lập phân tích mà không gọi RPC. Snapshot khác checksum bị từ chối; snapshot không có nhãn schema 2 chỉ được phân tích thống kê/cảnh báo, không tự có precision/recall.

Git là metadata tùy chọn: nếu không có Git hoặc không chạy trong repository, revision là `unknown` và dirty là `null` (không xác định, không khẳng định mã sạch). Hash luôn đọc mã package đang chạy, kể cả bản cài trong `site-packages`; bản source còn hash thêm các script Python. Vì phạm vi tệp khác nhau, hash bản cài có thể khác bản source dù cùng revision.

Giới hạn còn lại: mô hình chưa mô phỏng đầy đủ DeFi/bridge/đa tài sản, mempool hay kinh tế thị trường; trọng số hành vi và ngưỡng luật chưa được hiệu chuẩn từ Mainnet. Nhiều hành vi hợp lệ có fan-in/out, burst và relay. Bộ luật có thể nhận diện tốt các mẫu do chính bộ sinh thiết kế, nên cần thêm seed, đối chiếu phân bố Mainnet và tập đánh giá độc lập trước khi suy rộng. Không có học máy hoặc tác tử tự học trong phiên bản này.
