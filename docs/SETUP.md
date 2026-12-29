# Cài đặt và bật tắt môi trường

## 1. Cài Docker

Cần Docker có Compose v2, khoảng 4 GB RAM trống và 5 GB ổ đĩa.

- **Windows, macOS:** cài [Docker Desktop](https://docs.docker.com/get-started/get-docker/) rồi mở lên. Trên Windows, chọn WSL 2 khi được hỏi.
- **Ubuntu, Debian:** cài [Docker Engine](https://docs.docker.com/engine/install/). Muốn chạy không cần `sudo` thì `sudo usermod -aG docker $USER`, sau đó đăng xuất và đăng nhập lại.

Kiểm tra:

```bash
docker compose version
docker run --rm hello-world
```

Không cần cài ClickHouse hay Python trên máy.

## 2. Bật và tắt

Đứng trong thư mục dự án:

| Việc cần làm | Linux, macOS, WSL | Windows PowerShell |
|---|---|---|
| Bật | `./exam up` | `docker compose up -d --build --wait` |
| Tắt, giữ dữ liệu và điểm | `./exam down` | `docker compose down` |
| Xoá sạch, gồm cả lịch sử điểm | `./exam destroy` | `docker compose down -v` |
| Xem log | `./exam logs` | `docker compose logs --tail 100` |

Bật xong, mở http://localhost:8090. Lần đầu mất vài phút để tải image, các lần sau chỉ vài giây.

## 3. Trong môi trường có gì

| Thành phần | Địa chỉ | Dùng để |
|---|---|---|
| Website | http://localhost:8090 | làm đề, chấm điểm, xem lời giải, ôn tập |
| ClickHouse 25.8 | HTTP `localhost:18123`, native `localhost:19000` | database để làm bài |
| ClickHouse Web UI | http://localhost:18123/play | chạy query nhanh, có sẵn của ClickHouse |
| S3 giả lập | `http://s3:9000/exam/` (chỉ gọi được từ ClickHouse) | các câu load file từ cloud storage |

User ClickHouse là `default`, không có mật khẩu. Các cổng chỉ mở cho chính máy này.

Trang chính thức không nói kỳ thi dùng version ClickHouse nào. Muốn thử version khác thì đặt `CH_VERSION`, ví dụ `CH_VERSION=25.8-alpine ./exam up`. Tag phải có đuôi `-alpine`. Không nên hạ version trên dữ liệu cũ, hãy `./exam destroy` trước.

## 4. Kết nối bằng công cụ khác

**clickhouse-client trong container** (giống kỳ thi thật nhất):

```bash
./exam client
# Windows: docker compose exec -w /var/lib/clickhouse/user_files clickhouse clickhouse-client
```

**clickhouse-client đã cài trên máy:** `clickhouse-client --port 19000`. Lưu ý: `FROM INFILE` sẽ tìm file trên máy của bạn, còn file đề nằm trong container.

**DBeaver, DataGrip:** host `localhost`, port `18123`, user `default`, để trống mật khẩu.

**Xem các file dữ liệu:** `./exam shell`, rồi `ls` và `head orders.csv`.

## 5. Làm đề

Trên web: chọn đề, bấm **Thi thử** hoặc **Luyện tập**, viết SQL, bấm **Chạy**, cuối cùng bấm **Nộp bài**.

Làm hỏng dữ liệu của một câu thì bấm **Làm lại câu này**. Chỉ câu đó về ban đầu, các câu khác giữ nguyên.

Thích dòng lệnh thì có đủ chức năng tương đương:

```bash
./exam start 1               # thi thử đề 1, thêm --practice để luyện tập
./exam status                # còn bao nhiêu thời gian
./exam task 1 3              # đọc đề 1 câu 3
./exam client                # mở clickhouse-client
./exam grade 1               # nộp và chấm cả đề
./exam solution 1 3          # lời giải đề 1 câu 3
./exam redo 1 3              # làm lại đề 1 câu 3
```

## 6. Dọn dữ liệu

Môi trường này chỉ để luyện thi, nên mọi dữ liệu trong đó đều tự xoá khi không còn dùng. **Đừng lưu gì quan trọng trong ClickHouse này.**

| Dữ liệu | Tự xoá sau khi không dùng |
|---|---|
| Đề đã nộp | 30 phút |
| Ví dụ của trang ôn tập, database và bảng tự tạo thêm | 30 phút |
| Đề chưa nộp | 3 giờ, tức là không bao giờ xoá giữa giờ thi |
| Log truy vấn của ClickHouse | khoảng 1 ngày |
| Lịch sử điểm (200 lần gần nhất), SQL đã viết | không xoá |

"Không dùng" nghĩa là không có câu SQL nào chạm vào dữ liệu đó, kể cả từ terminal. Việc kiểm tra chạy mỗi phút khi môi trường đang bật.

**Dọn ngay:** bấm **Clean Data** ở trang chủ để xoá tất cả, hoặc **Xoá dữ liệu** ở từng đề. Trong terminal: `./exam clean` (giữ lại đề chưa nộp) hoặc `./exam clean 1`.

**Đổi thời gian:** đặt `KEEP_DONE_MINUTES` và `KEEP_OPEN_MINUTES` trong file `.env` (xem cuối trang). `KEEP_OPEN_MINUTES` nên từ 150 trở lên để không xoá mất bài đang thi.

SQL đã viết được lưu trong trình duyệt. Đề bị dọn rồi thì bấm làm lại từ đầu, SQL cũ vẫn còn trong editor.

## 7. Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| `port is already allocated` | Cổng bị chiếm. Đổi cổng khi bật: `WEB_PORT=8091 CH_HTTP_PORT=18124 CH_TCP_PORT=19001 ./exam up` |
| `Cannot connect to the Docker daemon` | Docker chưa chạy. Mở Docker Desktop, hoặc `sudo systemctl start docker` |
| `permission denied ... docker.sock` | Thêm user vào nhóm `docker` như ở mục 1 |
| Web báo không kết nối được | Chạy `./exam up` rồi tải lại trang |
| ClickHouse khởi động mãi không xong | Xem `./exam logs`. Thường do thiếu RAM hoặc đầy ổ đĩa |
| Muốn làm lại mọi thứ từ đầu | `./exam destroy` rồi `./exam up` |

## 8. Lưu cấu hình riêng

Tạo file `.env` cạnh `docker-compose.yml`, rồi chạy lại `./exam up`:

```
WEB_PORT=8091
CH_HTTP_PORT=18124
CH_TCP_PORT=19001
KEEP_DONE_MINUTES=30
KEEP_OPEN_MINUTES=180
```
