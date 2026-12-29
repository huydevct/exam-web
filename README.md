# Thi thử ClickHouse Certified Developer

Bộ luyện thi chạy hoàn toàn bằng Docker: 3 đề (36 câu thực hành), chấm điểm tự động, lời giải tiếng Việt, và trang ôn tập theo đủ 21 mục tiêu của kỳ thi.

## Chạy nhanh

Chỉ cần cài Docker (xem [docs/SETUP.md](docs/SETUP.md)).

```bash
./exam up      # bật, lần đầu mất vài phút để tải image
```

Mở http://localhost:8090. Xong thì tắt:

```bash
./exam down    # tắt, dữ liệu và điểm vẫn giữ
```

## Trên web có gì

- **Ôn tập:** kiến thức từng mục tiêu, ví dụ chạy thử ngay, link tới câu luyện. Đọc bằng file: [docs/ON-TAP.md](docs/ON-TAP.md).
- **Thi thử:** tính giờ 2 tiếng, chỉ mở lời giải và chấm từng câu sau khi nộp bài.
- **Luyện tập:** chấm từng câu và xem lời giải bất cứ lúc nào.
- **Lịch sử điểm:** điểm từng lần nộp, từng câu, và lý do mất điểm.

Kỳ thi thật dùng `clickhouse-client` trong terminal, nên thỉnh thoảng hãy làm bằng `./exam client` cho quen. Hai cách dùng chung dữ liệu: gõ SQL trong terminal, chấm trên web.

## Dọn dữ liệu

Dữ liệu thực hành tự xoá khi không dùng tới: 30 phút sau khi nộp bài, 3 giờ nếu chưa nộp. Muốn dọn ngay thì bấm **Clean Data** ở trang chủ. Lịch sử điểm và SQL đã viết luôn được giữ. Chi tiết ở [docs/SETUP.md](docs/SETUP.md).

## Ba đề

| Đề | Chủ đề | Điểm nhấn |
|---|---|---|
| 1 | Cửa hàng online | Kiến thức nền, nên làm đầu tiên |
| 2 | Thiết bị IoT | JSON, partition, SummingMergeTree, CollapsingMergeTree |
| 3 | Game online | Khó hơn: window function, projection có aggregate, xoá trong ReplacingMergeTree |

Đề do Claude tự soạn theo mục tiêu công khai trên https://clickhouse.com/learn/certification, **không phải câu hỏi thi thật**. Trọng số điểm cũng là ước lượng.

## Cấu trúc thư mục

```
exam                  lệnh bật, tắt và bản dòng lệnh
docker-compose.yml    web, ClickHouse, S3 giả lập
app/                  website và bộ chấm điểm
exams/<số đề>/        EXAM.md (đề), SOLUTION.md (lời giải), setup.sql (dữ liệu), checks.py (tiêu chí chấm)
config/               cấu hình ClickHouse để ít tốn ổ đĩa
docs/                 SETUP.md (cài đặt), ON-TAP.md (ôn tập)
```

Sửa đề xong thì chạy `./exam verify <số đề>`: đề chưa làm phải được 0 điểm và lời giải phải được 100 điểm. Lệnh này xoá bài đang làm của đề đó.
